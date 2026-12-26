import os, random, hashlib, hmac, secrets, logging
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
    ping: Mapped[int]
    load: Mapped[int]
    online: Mapped[bool] = col(default=True)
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
            for c, n, f, p in [("de","Германия","🇩🇪",38),("nl","Нидерланды","🇳🇱",45),("us","США","🇺🇸",142),
                               ("pl","Польша","🇵🇱",31),("fi","Финляндия","🇫🇮",52),("ua","Украина","🇺🇦",18)]:
                db.add(Server(code=c, name=n, flag=f, ping=p, load=random.randint(15, 85)))
        email, pw = os.getenv("ADMIN_EMAIL"), os.getenv("ADMIN_PASSWORD")
        if email and pw and not db.scalar(select(User).where(User.email == email)):
            new_user(db, "Admin", email=email, password=hash_pw(pw), role="admin")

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
    """code='roulette' picks a random server. Nothing touches the network."""
    raise Err("VPN-узел ещё не настроен. Реальное подключение пока недоступно.")
    plan = plan_of(db, u)[0]
    if active(db, u): raise Err("Сначала отключитесь")
    if used(db, u) >= PLANS[plan]["mb"]: raise Err("Лимит демо-трафика исчерпан")
    q = select(Server).where(Server.online)
    if plan == "free": q = q.where(Server.code == "de")
    if code != "roulette": q = q.where(Server.code == code)
    options = db.scalars(q).all()
    if not options: raise Err("Сервер недоступен на вашем тарифе")
    if boost and plan == "free": raise Err("Ping Boost доступен с Pro")
    delay = PLANS[plan]["delay"] + (5 if ad else 0) + (4 if slow else 0)
    s = Session(user_id=u.id, server_id=random.choice(options).id, slow=slow, boost=boost,
                ready_at=now() + timedelta(seconds=delay))
    db.add(s); db.flush(); return s

def disconnect(db, u):
    s = active(db, u)
    if not s: raise Err("Нет активного подключения")
    left = PLANS[plan_of(db, u)[0]]["mb"] - (used(db, u) - traffic(s))
    s.mb, s.ended = max(0, min(traffic(s), left)), now()

def view(db, s):
    v = db.get(Server, s.server_id)
    state = "Disconnected" if s.ended else "Connecting" if now() < s.ready_at else "Connected"
    return dict(status=state, server=f"{v.flag} {v.name}", ping=v.ping + (500 if s.boost else 0),
                seconds=seconds(s), wait=max(0, (s.ready_at - now()).total_seconds()),
                mb=traffic(s), date=s.created.isoformat()[:16])

def profile(db, u):
    plan, exp = plan_of(db, u); ss = sessions(db, u); a = active(db, u)
    mine = lambda M, f: db.scalars(select(M).where(f == u.id).order_by(M.id.desc())).all()
    return dict(name=u.name, email=u.email, role=u.role, plan=plan, expires=exp and exp.date().isoformat(),
        limit=PLANS[plan]["mb"], used=used(db, u), active=a and view(db, a), count=len(ss),
        time=sum(map(seconds, ss)), history=[view(db, s) for s in ss[:10]], ref=u.id,
        referrals=len(mine(Referral, Referral.referrer_id)),
        operations=[dict(plan=t.plan, amount=t.amount, date=t.created.date().isoformat()) for t in mine(Transaction, Transaction.user_id)],
        notifications=[n.text for n in mine(Notification, Notification.user_id)[:5]])

def servers(db):
    return [dict(code=s.code, name=s.name, flag=s.flag, ping=s.ping, load=s.load, online=s.online)
            for s in db.scalars(select(Server).order_by(Server.id))]
