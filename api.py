import os, hmac, hashlib, time, secrets, json, smtplib
from email.message import EmailMessage
from datetime import datetime, timedelta
import urllib.parse, urllib.request
from collections import Counter
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from core import *
from sqlalchemy import func, or_, text
from starlette.concurrency import run_in_threadpool
from stars import create_invoice

SECRET = os.getenv("SECRET_KEY", "")
if not SECRET and os.getenv("ENVIRONMENT", "development").lower() == "production":
    raise RuntimeError("SECRET_KEY must be configured in production")
if not SECRET:
    SECRET = secrets.token_urlsafe(48)
    import logging
    logging.getLogger("slowvpn").warning("Using an ephemeral development SECRET_KEY; sessions reset on restart")
KEY = SECRET.encode()
sign = lambda m: hmac.new(KEY, m.encode(), hashlib.sha256).hexdigest()
def token(uid, ver=0):
    m = f"{uid}.{ver}.{int(time.time()) + 86400}"; return f"{m}.{sign(m)}"

@asynccontextmanager
async def life(_): init(); yield
app = FastAPI(title="SlowVPN", lifespan=life)

def limit(key, max_hits, window=900):
    # один атомарный UPSERT: параллельные запросы не обходят лимит
    bucket = int(time.time()) // window
    with DB.begin() as db:
        db.execute(text("DELETE FROM rate_counters WHERE key = :k AND bucket < :b"), {"k": key, "b": bucket})
        hits = db.execute(text("INSERT INTO rate_counters (key, bucket, hits) VALUES (:k, :b, 1) "
            "ON CONFLICT (key, bucket) DO UPDATE SET hits = rate_counters.hits + 1 RETURNING hits"), {"k": key, "b": bucket}).scalar_one()
    if hits > max_hits:
        raise HTTPException(429, "Слишком много попыток. Подождите 15 минут.")

def client_ip(request):
    # заголовку верим только за своим прокси (Railway): TRUSTED_PROXY=1
    forwarded = request.headers.get("x-forwarded-for")
    if os.getenv("TRUSTED_PROXY") == "1" and forwarded:
        return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "?"

@app.middleware("http")
async def security_headers(request, call_next):
    path = request.url.path
    if path in ("/api/login", "/api/register", "/api/verify-email", "/api/telegram/auth", "/api/telegram/login", "/api/telegram/callback"):
        try: await run_in_threadpool(limit, f"ip:{path}:{client_ip(request)}", 30)
        except HTTPException as e: return JSONResponse({"detail": e.detail}, e.status_code)
    r = await call_next(request)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    r.headers["Content-Security-Policy"] = "frame-ancestors 'self' https://web.telegram.org"
    if request.url.path.startswith("/api/"): r.headers["Cache-Control"] = "no-store"
    return r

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
        uid, ver, exp, sig = value.split(".")
        if not hmac.compare_digest(sig, sign(f"{uid}.{ver}.{exp}")) or int(exp) <= time.time():
            raise ValueError("invalid or expired token")
        user = db.get(User, int(uid))
        if user is None or user.blocked or user.session_ver != int(ver): raise HTTPException(401, "Войдите в аккаунт")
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
class VerifyEmail(BaseModel):
    email: str = Field(max_length=100)
    code: str = Field(pattern=r"^\d{6}$")
class TelegramAuth(BaseModel):
    init_data: str = Field(min_length=1, max_length=8192)
class Conn(BaseModel):
    code: str
    slow: bool = False
    boost: bool = False
    ad: bool = False
class Patch(BaseModel):
    online: bool

@app.get("/healthz")
def healthz():
    return {"status": "ok", "mode": "portal", "vpn_node_configured": bool(os.getenv("VPN_NODE_ENDPOINT"))}

@app.get("/")
@app.get("/pricing")
@app.get("/servers")
@app.get("/about")
@app.get("/support")
@app.get("/account")
@app.get("/admin")
def index(): return FileResponse("web/index.html")


def telegram_oidc_config():
    client_id = os.getenv("TELEGRAM_CLIENT_ID", "").strip()
    client_secret = os.getenv("TELEGRAM_CLIENT_SECRET", "").strip()
    base_url = os.getenv("WEBAPP_URL", "").strip().rstrip("/")
    if not client_id or not client_secret or not base_url.startswith("https://"):
        raise HTTPException(503, "Telegram Login не настроен: задайте TELEGRAM_CLIENT_ID, TELEGRAM_CLIENT_SECRET и HTTPS WEBAPP_URL")
    return client_id, client_secret, base_url

@app.get("/api/telegram/login")
def telegram_login(request: Request):
    client_id, client_secret, base_url = telegram_oidc_config()
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = __import__("base64").urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    redirect_uri = base_url + "/api/telegram/callback"
    params = urllib.parse.urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid profile",
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    })
    response = RedirectResponse("https://oauth.telegram.org/auth?" + params, status_code=302)
    secure = os.getenv("ENVIRONMENT", "development").lower() == "production"
    for name, value in (("tg_oauth_state", state), ("tg_oauth_nonce", nonce), ("tg_oauth_verifier", verifier)):
        response.set_cookie(name, value, max_age=600, httponly=True, secure=secure, samesite="lax", path="/api/telegram")
    return response

@app.get("/api/telegram/callback")
def telegram_callback(request: Request, code: str = "", state: str = "", error: str = "", db=Db):
    client_id, client_secret, base_url = telegram_oidc_config()
    def fail():
        response = RedirectResponse("/account?auth_error=telegram", status_code=303)
        for name in ("tg_oauth_state", "tg_oauth_nonce", "tg_oauth_verifier"):
            response.delete_cookie(name, path="/api/telegram")
        return response
    expected_state = request.cookies.get("tg_oauth_state", "")
    nonce = request.cookies.get("tg_oauth_nonce", "")
    verifier = request.cookies.get("tg_oauth_verifier", "")
    if error or not code or not state or not expected_state or not hmac.compare_digest(state, expected_state) or not nonce or not verifier:
        return fail()
    try:
        import base64
        import jwt
        redirect_uri = base_url + "/api/telegram/callback"
        body = urllib.parse.urlencode({
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "client_id": client_id,
            "code_verifier": verifier,
        }).encode()
        basic = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
        req = urllib.request.Request(
            "https://oauth.telegram.org/token",
            data=body,
            headers={"Authorization": "Basic " + basic, "Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=12) as result:
            tokens = json.loads(result.read().decode())
        id_token = tokens.get("id_token")
        if not id_token:
            raise ValueError("Missing Telegram ID token")
        jwks = jwt.PyJWKClient("https://oauth.telegram.org/.well-known/jwks.json", cache_keys=True)
        signing_key = jwks.get_signing_key_from_jwt(id_token)
        claims = jwt.decode(
            id_token, signing_key.key, algorithms=["RS256"], audience=client_id,
            issuer="https://oauth.telegram.org", options={"require": ["exp", "iat", "iss", "aud", "sub"]},
        )
        if not hmac.compare_digest(str(claims.get("nonce", "")), nonce):
            raise ValueError("Invalid Telegram nonce")
        tg_id = str(claims.get("id") or claims["sub"])
        if not tg_id.isdigit():
            raise ValueError("Invalid Telegram user id")
        full_name = (claims.get("name") or " ".join(x for x in [claims.get("given_name"), claims.get("family_name")] if x)).strip() or "Telegram user"
        u = db.scalar(select(User).where(User.tg_id == tg_id))
        if u is None:
            u = new_user(db, full_name, tg_id=tg_id, email=None, password=None, is_verified=True)
        u.name = full_name
        u.is_verified = True
        apply_owner_role(db, u)
        if u.blocked:
            raise HTTPException(403, "Аккаунт заблокирован")
        session = token(u.id, u.session_ver)
        response = RedirectResponse(base_url + "/account#telegram_token=" + urllib.parse.quote(session), status_code=303)
        for name in ("tg_oauth_state", "tg_oauth_nonce", "tg_oauth_verifier"):
            response.delete_cookie(name, path="/api/telegram")
        return response
    except HTTPException:
        raise
    except Exception:
        log.exception("Telegram OIDC login failed")
        return fail()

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
        u = new_user(db, full_name, tg_id=tg_id, email=None, password=None, is_verified=True)
    u.is_verified = True
    apply_owner_role(db, u)
    if u.blocked: raise HTTPException(403, "Аккаунт заблокирован")
    return {"token": token(u.id, u.session_ver), "user": {"id": u.id, "name": u.name, "role": u.role}}

def send_verification(email, code):
    host = os.getenv("SMTP_HOST", "").strip()
    user = os.getenv("SMTP_USER", "").strip()
    password = os.getenv("SMTP_PASSWORD", "")
    sender = os.getenv("SMTP_FROM", user).strip()
    if not all([host, user, password, sender]):
        raise HTTPException(503, "Email-подтверждение пока не настроено. Используйте вход через Telegram.")
    msg = EmailMessage()
    msg["Subject"] = "Код подтверждения SlowVPN"
    msg["From"] = sender
    msg["To"] = email
    msg.set_content(f"Ваш код подтверждения SlowVPN: {code}. Он действует 15 минут.")
    with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=15) as smtp:
        smtp.starttls()
        smtp.login(user, password)
        smtp.send_message(msg)

def verification_digest(uid, code):
    return hashlib.sha256(f"{uid}:{code}:{SECRET}".encode()).hexdigest()

@app.post("/api/register")
def register(c: Creds, db=Db):
    email = c.email.lower()
    limit("reg:" + email, 3)
    u = db.scalar(select(User).where(User.email == email))
    if u and u.is_verified: raise Err("Email уже занят")
    if not all(os.getenv(k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD")):
        raise HTTPException(503, "Email-подтверждение не настроено. Войдите через Telegram.")
    if u: u.password = hash_pw(c.password)
    else: u = new_user(db, email.split("@")[0], c.ref, email=email, password=hash_pw(c.password), is_verified=False)
    code = f"{secrets.randbelow(1000000):06d}"
    db.add(EmailVerification(user_id=u.id, code_hash=verification_digest(u.id, code), expires=datetime.utcnow()+timedelta(minutes=15)))
    try: send_verification(email, code)
    except (OSError, smtplib.SMTPException):
        log.exception("SMTP error")
        raise HTTPException(503, "Не удалось отправить письмо. Попробуйте позже.")
    return {"verification_required": True, "message": "Код отправлен на email."}

@app.post("/api/verify-email")
def verify_email(c: VerifyEmail, db=Db):
    email = c.email.lower()
    limit("verify:" + email, 10)
    u = db.scalar(select(User).where(User.email == email))
    if not u: raise HTTPException(400, "Неверный email или код")
    v = db.scalar(select(EmailVerification).where(EmailVerification.user_id == u.id, EmailVerification.used == False).order_by(EmailVerification.id.desc()))
    if not v or v.expires < datetime.utcnow() or v.attempts >= 5:
        raise HTTPException(400, "Код истёк. Запросите новый.")
    v.attempts += 1
    if not hmac.compare_digest(v.code_hash, verification_digest(u.id, c.code)):
        return JSONResponse({"detail": "Неверный код"}, 400)  # без raise, чтобы счётчик сохранился
    v.used = True
    u.is_verified = True
    return {"token": token(u.id, u.session_ver), "user": {"id": u.id, "name": u.name}}

@app.post("/api/login")
def login(c: Creds, db=Db):
    limit("login:" + c.email.lower(), 10)
    u = db.scalar(select(User).where(User.email == c.email.lower()))
    if not u or not check_pw(c.password, u.password): raise Err("Неверный email или пароль")
    if not u.is_verified: raise HTTPException(403, "Подтвердите email перед входом.")
    if u.blocked: raise HTTPException(403, "Аккаунт заблокирован")
    return {"token": token(u.id, u.session_ver)}

@app.get("/api/me")
def me(u=Depends(auth), db=Db): return profile(db, u)
@app.get("/api/servers")
def get_servers(db=Db): return servers(db)
@app.post("/api/connect")
def api_connect(c: Conn, u=Depends(auth), db=Db):
    raise HTTPException(503, "Реальный VPN-узел ещё не подключён.")
@app.post("/api/disconnect")
def api_disconnect(u=Depends(auth), db=Db):
    raise HTTPException(503, "VPN-узел ещё не подключён.")
@app.post("/api/buy/{plan}")
def api_buy(plan: str, u=Depends(auth), db=Db):
    raise HTTPException(503, "Оплата ещё не подключена. Тарифы пока нельзя приобрести.")
@app.post("/api/stars/invoice")
async def stars_invoice(u=Depends(auth)):
    if not u.tg_id: raise Err("Оплата доступна только при входе через Telegram")
    limit(f"stars:{u.id}", 10)
    return {"link": await create_invoice(u.id)}
def staff(u=Depends(auth)):
    if u.role not in ("admin", "support"): raise HTTPException(403, "Только для команды")
    return u
def pay_row(p):
    return dict(date=p.created.date().isoformat(), amount=p.amount, status=p.status, user=p.user_id, charge=p.charge_id)
def payments_of(db, *where):
    return [pay_row(p) for p in db.scalars(select(StarPayment).where(*where).order_by(StarPayment.id.desc()).limit(20))]
def target(db, uid):
    u = db.get(User, uid)
    if not u: raise HTTPException(404, "Нет такого пользователя")
    return u

@app.get("/api/me/payments")
def my_payments(u=Depends(auth), db=Db):
    return [{k: v for k, v in p.items() if k in ("date", "amount", "status")} for p in payments_of(db, StarPayment.user_id == u.id)]
@app.post("/api/logout-all")
def logout_all(u=Depends(auth)):
    u.session_ver += 1
    return {"ok": True}

@app.get("/api/admin/overview")
def overview(q: str = "", a=Depends(staff), db=Db):
    count = lambda M, *w: db.scalar(select(func.count(M.id)).where(*w))
    query = select(User).order_by(User.id.desc()).limit(30)
    q = q.strip()[:100]
    if a.role == "support":
        found = []
        if q:
            match = [User.email == q.lower(), User.tg_id == q]
            if q.isdecimal() and len(q) < 10: match.append(User.id == int(q))
            found = db.scalars(select(User).where(or_(*match)).limit(5)).all()
        return dict(me=a.role, users=[dict(id=u.id, name=u.name, role=u.role, blocked=u.blocked, plan=plan_of(db, u)[0]) for u in found])
    if q:
        match = [User.email.icontains(q, autoescape=True), User.name.icontains(q, autoescape=True), User.tg_id == q]
        if q.isdecimal() and len(q) < 10: match.append(User.id == int(q))
        query = query.where(or_(*match))
    return dict(
        me=a.role,
        stats=dict(users=count(User), pro=count(Subscription, Subscription.plan != "free", Subscription.expires > now()),
                   stars=db.scalar(select(func.sum(StarPayment.amount)).where(StarPayment.status == "paid")) or 0,
                   rejected=count(StarPayment, StarPayment.status == "rejected")),
        users=[dict(id=u.id, name=u.name, email=u.email, tg=u.tg_id, role=u.role, blocked=u.blocked, plan=plan_of(db, u)[0]) for u in db.scalars(query)],
        payments=payments_of(db),
        logs=[f"{l.created:%d.%m %H:%M} #{l.admin_id}: {l.action}" for l in db.scalars(select(AdminLog).order_by(AdminLog.id.desc()).limit(20))])
@app.get("/api/admin/users/{uid}")
def user_card(uid: int, a=Depends(staff), db=Db):
    u = target(db, uid)
    if a.role == "support":
        plan, exp = plan_of(db, u)
        return dict(ref=u.id, name=u.name, blocked=u.blocked, plan=plan, expires=exp and exp.date().isoformat(),
                    payments=[{k: p[k] for k in ("date", "amount", "status")} for p in payments_of(db, StarPayment.user_id == uid)])
    return {**profile(db, u), "blocked": u.blocked, "tg": u.tg_id, "payments": payments_of(db, StarPayment.user_id == uid)}
@app.post("/api/admin/users/{uid}/plan/{plan}")
def admin_plan(uid: int, plan: str, a=Depends(admin), db=Db):
    set_plan(db, target(db, uid), plan); db.add(AdminLog(admin_id=a.id, action=f"user {uid} → {plan}")); return {"ok": True}
@app.post("/api/admin/users/{uid}/block/{state}")
def admin_block(uid: int, state: bool, a=Depends(admin), db=Db):
    u = target(db, uid)
    if u.id == a.id or u.role == "admin": raise HTTPException(409, "Админа заблокировать нельзя")
    u.blocked = state; u.session_ver += 1
    db.add(AdminLog(admin_id=a.id, action=f"user {uid} {'blocked' if state else 'unblocked'}")); return {"ok": True}
@app.post("/api/admin/users/{uid}/role/{role}")
def admin_role(uid: int, role: str, a=Depends(admin), db=Db):
    if not a.tg_id or a.tg_id != os.getenv("OWNER_ID", "").strip(): raise HTTPException(403, "Только владелец")
    u = target(db, uid)
    if role not in ("user", "support", "admin") or u.id == a.id: raise HTTPException(400, "Нельзя назначить эту роль")
    u.role = role; db.add(AdminLog(admin_id=a.id, action=f"user {uid} role {role}")); return {"ok": True}
@app.patch("/api/admin/servers/{code}")
def admin_server(code: str, p: Patch, a=Depends(admin), db=Db):
    s = db.scalar(select(Server).where(Server.code == code))
    if not s: raise HTTPException(404, "Нет такого сервера")
    if p.online:
        raise HTTPException(409, "Нельзя вручную объявить VPN-узел работающим. Нужна проверка реального узла.")
    s.online = False
    db.add(AdminLog(admin_id=a.id, action=f"server {code}: marked offline")); return {"ok": True}
