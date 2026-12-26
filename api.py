import os, hmac, hashlib, time, secrets, json
import urllib.parse
from collections import Counter
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, Header, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from core import *

SECRET = os.getenv("SECRET_KEY", "")
if not SECRET and os.getenv("ENVIRONMENT", "development").lower() == "production":
    raise RuntimeError("SECRET_KEY must be configured in production")
if not SECRET:
    SECRET = secrets.token_urlsafe(48)
    import logging
    logging.getLogger("slowvpn").warning("Using an ephemeral development SECRET_KEY; sessions reset on restart")
KEY = SECRET.encode()
sign = lambda m: hmac.new(KEY, m.encode(), hashlib.sha256).hexdigest()
def token(uid):
    m = f"{uid}.{int(time.time()) + 86400}"; return f"{m}.{sign(m)}"

@asynccontextmanager
async def life(_): init(); yield
app = FastAPI(title="SlowVPN DEMO", lifespan=life)

@app.exception_handler(Err)
def on_err(_, e): return JSONResponse({"detail": str(e)}, 400)

def get_db():
    with DB.begin() as db: yield db
Db = Depends(get_db, scope="function")
def auth(authorization: str = Header(""), db=Db):
    try:
        scheme, value = authorization.split(" ", 1)
        if scheme.lower() != "bearer":
            raise ValueError("invalid authorization scheme")
        uid, exp, sig = value.split(".")
        if not hmac.compare_digest(sig, sign(f"{uid}.{exp}")) or int(exp) <= time.time():
            raise ValueError("invalid or expired token")
        user = db.get(User, int(uid))
        if user is None: raise HTTPException(401, "Войдите в аккаунт")
        return user
    except HTTPException: raise
    except Exception: raise HTTPException(401, "Войдите в аккаунт")
def admin(u=Depends(auth)):
    if u.role != "admin": raise HTTPException(403, "Только для администратора")
    return u

class Creds(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=100)
    password: str = Field(min_length=8, max_length=100)
    ref: int | None = None
class TelegramAuth(BaseModel):
    init_data: str = Field(min_length=1, max_length=8192)
class Conn(BaseModel):
    code: str
    slow: bool = False
    boost: bool = False
    ad: bool = False
class Patch(BaseModel):
    ping: int = Field(ge=1, le=9999)
    load: int = Field(ge=0, le=100)
    online: bool

@app.get("/healthz")
def healthz():
    return {"status": "ok", "mode": "demo"}

@app.get("/")
def index(): return FileResponse("web/index.html")

def verify_telegram_init_data(init_data: str):
    bot_token = os.getenv("BOT_TOKEN", "")
    if not bot_token:
        raise HTTPException(503, "Telegram Mini App не настроен: отсутствует BOT_TOKEN")
    try:
        parsed = urllib.parse.parse_qsl(init_data, keep_blank_values=True, strict_parsing=True)
        if len(parsed) != len({key for key, _ in parsed}):
            raise ValueError("duplicate initData field")
        pairs = dict(parsed)
        received_hash = pairs.pop("hash")
        auth_date = int(pairs["auth_date"])
        age = time.time() - auth_date
        if age < -60 or age > 3600:
            raise ValueError("expired or future initData")
        check_string = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
        secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
        expected = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, received_hash): raise ValueError("bad signature")
        tg_user = json.loads(pairs["user"])
        if not tg_user.get("id"): raise ValueError("missing user")
        return tg_user
    except Exception:
        raise HTTPException(401, "Не удалось проверить данные Telegram. Откройте Mini App заново.")

@app.post("/api/telegram/auth")
def telegram_auth(payload: TelegramAuth, db=Db):
    tg = verify_telegram_init_data(payload.init_data)
    tg_id = str(tg["id"])
    u = db.scalar(select(User).where(User.tg_id == tg_id))
    if u is None:
        full_name = " ".join(x for x in [tg.get("first_name"), tg.get("last_name")] if x).strip() or "Telegram user"
        u = new_user(db, full_name, tg_id=tg_id, email=None, password=None)
    apply_owner_role(db, u)
    return {"token": token(u.id), "user": {"id": u.id, "name": u.name, "role": u.role}}

@app.post("/api/register")
def register(c: Creds, db=Db):
    email = c.email.lower()
    if db.scalar(select(User).where(User.email == email)): raise Err("Email уже занят")
    u = new_user(db, email.split("@")[0], c.ref, email=email, password=hash_pw(c.password))
    return {"token": token(u.id)}
@app.post("/api/login")
def login(c: Creds, db=Db):
    u = db.scalar(select(User).where(User.email == c.email.lower()))
    if not u or not check_pw(c.password, u.password): raise Err("Неверный email или пароль")
    return {"token": token(u.id)}

@app.get("/api/me")
def me(u=Depends(auth), db=Db): return profile(db, u)
@app.get("/api/servers")
def get_servers(db=Db): return servers(db)
@app.post("/api/connect")
def api_connect(c: Conn, u=Depends(auth), db=Db): return view(db, connect(db, u, **c.model_dump()))
@app.post("/api/disconnect")
def api_disconnect(u=Depends(auth), db=Db): disconnect(db, u); return {"ok": True}
@app.post("/api/buy/{plan}")
def api_buy(plan: str, u=Depends(auth), db=Db):
    u = db.get(User, u.id); buy(db, u, plan); return {"demo": True}
@app.get("/api/admin/overview")
def overview(a=Depends(admin), db=Db):
    users = db.scalars(select(User)).all()
    return dict(users=[dict(id=u.id, name=u.name, email=u.email, plan=plan_of(db, u)[0]) for u in users],
        signups=Counter(u.created.date().isoformat() for u in users),
        sessions=len(db.scalars(select(Session)).all()),
        revenue=round(sum(t.amount for t in db.scalars(select(Transaction))), 2),
        logs=[f"{l.created:%d.%m %H:%M} {l.action}" for l in db.scalars(select(AdminLog).order_by(AdminLog.id.desc()).limit(20))])
@app.get("/api/admin/users/{uid}")
def user_card(uid: int, a=Depends(admin), db=Db):
    u = db.get(User, uid)
    if not u: raise HTTPException(404, "Нет такого пользователя")
    return profile(db, u)
@app.post("/api/admin/users/{uid}/plan/{plan}")
def admin_plan(uid: int, plan: str, a=Depends(admin), db=Db):
    u = db.get(User, uid)
    if not u: raise HTTPException(404, "Нет такого пользователя")
    set_plan(db, u, plan); db.add(AdminLog(admin_id=a.id, action=f"user {uid} → {plan}")); return {"ok": True}
@app.patch("/api/admin/servers/{code}")
def admin_server(code: str, p: Patch, a=Depends(admin), db=Db):
    s = db.scalar(select(Server).where(Server.code == code))
    if not s: raise HTTPException(404, "Нет такого сервера")
    for k, v in p.model_dump().items(): setattr(s, k, v)
    db.add(AdminLog(admin_id=a.id, action=f"server {code}: {p.model_dump()}")); return {"ok": True}
