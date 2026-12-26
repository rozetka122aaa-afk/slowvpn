import os, hashlib, hmac, secrets, logging
from datetime import datetime, timedelta, timezone
from sqlalchemy import create_engine, ForeignKey, select, Boolean
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column as col, sessionmaker

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("slowvpn")
def normalize_database_url(url):
    # Railway provides postgres:// or postgresql:// URLs; this project uses psycopg 3.
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    return url

engine = create_engine(normalize_database_url(os.getenv("DATABASE_URL", "sqlite:///slowvpn.db")))
DB = sessionmaker(engine, expire_on_commit=False)
now = lambda: datetime.now(timezone.utc).replace(tzinfo=None)
PLANS = {"free": dict(price=0, mb=100, delay=6), "pro": dict(price=4.99, mb=10240, delay=3),
         "ultra": dict(price=12.99, mb=102400, delay=1)}

class Base(DeclarativeBase): pass
class Row:
    id: Mapped[int] = col(primary_key=True)
    created: Mapped[datetime] = col(default=now)
class User(Row, Base):
    __tablename__ = "users"
    email: Mapped[str | None] = col(unique=True)
    password: Mapped[str | None]
    tg_id: Mapped[str | None] = col(unique=True)
    name: Mapped[str]
    role: Mapped[str] = col(default="user")
    is_verified: Mapped[bool] = col(Boolean, default=False)
class EmailVerification(Row, Base):
    __tablename__ = "email_verifications"
    user_id: Mapped[int] = col(ForeignKey("users.id"))
    code_hash: Mapped[str]
    expires: Mapped[datetime]
    attempts: Mapped[int] = col(default=0)
    used: Mapped[bool] = col(Boolean, default=False)

class Subscription(Row, Base):
    __tablename__ = "subscriptions"
    user_id: Mapped[int] = col(ForeignKey("users.id"), unique=True)
    plan: Mapped[str] = col(default="free")
    expires: Mapped[datetime | None]
class Server(Row, Base):
    __tablename__ = "servers"
    code: Mapped[str] = col(unique=True)
    name: Mapped[str]
    flag: Mapped[str]
    ping: Mapped[int] = col(default=0)
    load: Mapped[int] = col(default=0)
    online: Mapped[bool] = col(default=False)
class Session(Row, Base):
    __tablename__ = "sessions"
    user_id: Mapped[int] = col(ForeignKey("users.id"))
    server_id: Mapped[int] = col(ForeignKey("servers.id"))
    ready_at: Mapped[datetime]
    ended: Mapped[datetime | None]
    slow: Mapped[bool] = col(default=False)
    boost: Mapped[bool] = col(default=False)
    mb: Mapped[float] = col(default=0)
class Transaction(Row, Base):
    __tablename__ = "transactions"
    user_id: Mapped[int] = col(ForeignKey("users.id"))
    plan: Mapped[str]
    amount: Mapped[float]
class Referral(Row, Base):
    __tablename__ = "referrals"
    referrer_id: Mapped[int] = col(ForeignKey("users.id"))
    user_id: Mapped[int] = col(ForeignKey("users.id"), unique=True)
class Notification(Row, Base):
    __tablename__ = "notifications"
    user_id: Mapped[int] = col(ForeignKey("users.id"))
    text: Mapped[str]
class AdminLog(Row, Base):
    __tablename__ = "admin_logs"
    admin_id: Mapped[int] = col(ForeignKey("users.id"))
    action: Mapped[str]

class Err(Exception): pass

def hash_pw(p, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + "$" + hashlib.pbkdf2_hmac("sha256", p.encode(), salt.encode(), 200_000).hex()
def check_pw(p, h): return bool(h) and hmac.compare_digest(hash_pw(p, h.split("$")[0]), h)

def init():
    Base.metadata.create_all(engine)
    from sqlalchemy import inspect, text
    if "is_verified" not in {c["name"] for c in inspect(engine).get_columns("users")}:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE users ADD COLUMN is_verified BOOLEAN NOT NULL DEFAULT TRUE"))
    with DB.begin() as db:
        if not db.scalar(select(Server)):
            for c, n, f in [("de","Германия","🇩🇪"),("nl","Нидерланды","🇳🇱"),("us","США","🇺🇸"),
                            ("pl","Польша","🇵🇱"),("fi","Финляндия","🇫🇮"),("ua","Украина","🇺🇦")]:
                db.add(Server(code=c, name=n, flag=f, ping=0, load=0, online=False))
        for server in db.scalars(select(Server)).all():
            server.online = False
            server.ping = 0
            server.load = 0
        email, pw = os.getenv("ADMIN_EMAIL"), os.getenv("ADMIN_PASSWORD")
        if email and pw and not db.scalar(select(User).where(User.email == email)):
            new_user(db, "Admin", email=email, password=hash_pw(pw), role="admin", is_verified=True)

def apply_owner_role(db, u):
    """Grant admin rights only to the explicitly configured Telegram owner."""
    owner_id = os.getenv("OWNER_ID", "").strip()
    if owner_id and u.tg_id and hmac.compare_digest(str(u.tg_id), owner_id):
        u.role = "admin"
    return u

def new_user(db, name, ref=None, **kw):
    u = User(name=name, **kw); db.add(u); db.flush()
    db.add(Subscription(user_id=u.id))
    if ref and ref != u.id and db.get(User, ref):
        db.add(Referral(referrer_id=ref, user_id=u.id))
        db.add(Notification(user_id=ref, text=f"Новый пользователь по вашей ссылке: {name}"))
    return u

def plan_of(db, u):
    s = db.scalar(select(Subscription).where(Subscription.user_id == u.id))
    return (s.plan, s.expires) if s.expires and s.expires > now() else ("free", None)

def set_plan(db, u, plan):
    if plan not in PLANS: raise Err("Неизвестный тариф")
    s = db.scalar(select(Subscription).where(Subscription.user_id == u.id))
    s.plan, s.expires = plan, None if plan == "free" else now() + timedelta(days=30)

def buy(db, u, plan):
    set_plan(db, u, plan)
    db.add(Transaction(user_id=u.id, plan=plan, amount=PLANS[plan]["price"]))

def sessions(db, u):
    return db.scalars(select(Session).where(Session.user_id == u.id).order_by(Session.id.desc())).all()
def active(db, u): return next((s for s in sessions(db, u) if not s.ended), None)
def seconds(s): return max(0, int(((s.ended or now()) - s.ready_at).total_seconds()))
def traffic(s): return s.mb if s.ended else round(seconds(s) * (0.005 if s.slow else 0.05), 2)
def used(db, u): return round(sum(traffic(s) for s in sessions(db, u)), 2)

def connect(db, u, code, slow=False, boost=False, ad=False):
    raise Err("VPN-узел ещё не настроен. Реальное подключение пока недоступно.")

def disconnect(db, u):
    raise Err("VPN-узел ещё не подключён.")


def profile(db, u):
    plan, exp = plan_of(db, u)
    mine = lambda M, f: db.scalars(select(M).where(f == u.id).order_by(M.id.desc())).all()
    return dict(
        name=u.name, email=u.email, role=u.role, verified=u.is_verified,
        plan=plan, expires=exp and exp.date().isoformat(), ref=u.id,
        referrals=len(mine(Referral, Referral.referrer_id)),
        operations=[], notifications=[n.text for n in mine(Notification, Notification.user_id)[:5]],
        active=None, count=0, time=0, used=0, limit=0, history=[]
    )

def servers(db):
    return [dict(code=s.code, name=s.name, flag=s.flag, online=s.online)
            for s in db.scalars(select(Server).order_by(Server.id))]
