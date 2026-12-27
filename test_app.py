import os
os.environ.update(
    DATABASE_URL="sqlite:///test.db",
    ADMIN_EMAIL="admin@demo.io",
    ADMIN_PASSWORD="admin-pass-1",
    ENVIRONMENT="test",
)
for path in ("test.db",):
    if os.path.exists(path):
        os.remove(path)

from fastapi.testclient import TestClient
from api import app

def test_portal_and_admin():
    with TestClient(app) as c:
        health = c.get("/healthz")
        assert health.status_code == 200
        assert health.json()["mode"] == "portal"
        assert health.json()["vpn_node_configured"] is False
        for path in ("/", "/servers", "/pricing", "/about", "/support", "/account", "/admin"):
            assert c.get(path).status_code == 200

        admin_login = c.post("/api/login", json={"email":"admin@demo.io","password":"admin-pass-1"})
        assert admin_login.status_code == 200
        admin = {"Authorization":"Bearer "+admin_login.json()["token"]}
        assert c.get("/api/admin/overview", headers=admin).status_code == 200

        assert c.post("/api/connect", json={"code":"de"}, headers=admin).status_code == 503
        assert c.post("/api/buy/pro", headers=admin).status_code == 503

def test_email_signup_requires_smtp_configuration():
    with TestClient(app) as c:
        r = c.post("/api/register", json={"email":"new@example.com","password":"password123"})
        assert r.status_code == 503
        assert "Telegram" in r.json()["detail"]

def test_postgres_url_uses_psycopg3():
    from core import normalize_database_url
    assert normalize_database_url("postgres://user:pass@host:5432/db") == "postgresql+psycopg://user:pass@host:5432/db"
    assert normalize_database_url("postgresql://user:pass@host:5432/db") == "postgresql+psycopg://user:pass@host:5432/db"
    assert normalize_database_url("sqlite:///test.db") == "sqlite:///test.db"

def test_wrong_code_attempts_are_saved():
    from core import DB, User, EmailVerification, new_user, now
    from datetime import timedelta
    with TestClient(app) as c:
        with DB.begin() as db:
            u = new_user(db, "x", email="x@example.com")
            db.add(EmailVerification(user_id=u.id, code_hash="no", expires=now() + timedelta(minutes=5)))
        for _ in range(2):
            assert c.post("/api/verify-email", json={"email": "x@example.com", "code": "000000"}).status_code == 400
        with DB() as db:
            assert db.query(EmailVerification).one().attempts == 2

def test_stars_payment_is_one_time_and_adds_seven_days():
    import asyncio
    from datetime import timedelta
    from types import SimpleNamespace as NS
    from unittest.mock import AsyncMock, patch
    import stars
    from core import DB, StarPayment, Subscription, new_user, now, select

    with TestClient(app) as c:
        with DB.begin() as db:
            u = new_user(db, "payer", tg_id="777")
            db.flush()
            db.delete(db.scalar(select(Subscription).where(Subscription.user_id == u.id)))
        payload = f"sub:{u.id}"

        def ask(payer, amount=stars.PRICE, currency="XTR"):
            q = NS(invoice_payload=payload, from_user=NS(id=payer), currency=currency,
                   total_amount=amount, answer=AsyncMock())
            asyncio.run(stars.check(q))
            return q.answer.call_args.kwargs["ok"]

        assert ask(777) and not ask(888) and not ask(777, 1) and not ask(777, currency="USD")

        p = NS(invoice_payload=payload, telegram_payment_charge_id="ch1", total_amount=stars.PRICE,
               currency="XTR", subscription_expiration_date=None)
        assert stars.activate(888, NS(**{**vars(p), "telegram_payment_charge_id": "bad"}))[0] == "rejected"
        status, until, fresh = stars.activate(777, p)
        assert status == "paid" and fresh
        assert now() + timedelta(days=6, hours=23) < until < now() + timedelta(days=7, hours=1)
        assert stars.activate(777, p)[2] is False

        with DB() as db:
            sub = db.scalar(select(Subscription).where(Subscription.user_id == u.id))
            assert sub.plan == "pro" and sub.expires == until
            assert db.query(StarPayment).filter_by(status="paid").count() == 1

        later = NS(**{**vars(p), "telegram_payment_charge_id": "ch2"})
        status2, until2, fresh2 = stars.activate(777, later)
        assert status2 == "paid" and fresh2 and until2 > until
        assert until2 - until == timedelta(days=7)

        with patch("stars.Bot") as bot_cls:
            instance = bot_cls.return_value.__aenter__.return_value
            instance.create_invoice_link = AsyncMock(return_value="https://t.me/$x")
            with patch.dict(os.environ, {"BOT_TOKEN": "test-token"}):
                assert asyncio.run(stars.create_invoice(u.id)) == "https://t.me/$x"
            kwargs = instance.create_invoice_link.call_args.kwargs
            assert "subscription_period" not in kwargs
            assert kwargs["prices"][0].label == "7 дней"

        from api import token
        auth = {"Authorization": "Bearer " + token(u.id)}
        with patch("api.create_invoice", AsyncMock(return_value="https://t.me/$x")):
            assert c.post("/api/stars/invoice", headers=auth).json() == {"link": "https://t.me/$x"}


def test_no_subscription_reminder_scheduler_and_block_guard():
    import asyncio
    from types import SimpleNamespace as NS
    from unittest.mock import AsyncMock
    import bot
    from api import token
    from core import DB, new_user
    with TestClient(app):
        assert not hasattr(bot, "send_reminders")
        assert not hasattr(bot, "reminders")
        with DB.begin() as db:
            u = new_user(db, "blocked", tg_id="999")
            u.blocked = True
        event = NS(from_user=NS(id=999), answer=AsyncMock())
        handler = AsyncMock()
        asyncio.run(bot.block_guard(handler, event, {}))
        assert handler.await_count == 0

def test_admin_block_and_logout():
    from api import token
    from core import DB, new_user
    with TestClient(app) as c:
        r = c.post("/api/login", json={"email": "admin@demo.io", "password": "admin-pass-1"})
        admin = {"Authorization": "Bearer " + r.json()["token"]}
        with DB.begin() as db:
            u = new_user(db, "victim", tg_id="555")
        user = {"Authorization": "Bearer " + token(u.id)}
        assert c.get("/api/admin/overview", headers=user).status_code == 403
        assert c.get("/api/admin/overview?q=victim", headers=admin).json()["users"][0]["id"] == u.id
        assert c.get(f"/api/admin/users/{u.id}", headers=admin).status_code == 200
        assert c.post(f"/api/admin/users/{u.id}/role/admin", headers=admin).status_code == 403
        assert c.post("/api/logout-all", headers=user).status_code == 200
        assert c.get("/api/me", headers=user).status_code == 401
        assert c.post(f"/api/admin/users/{u.id}/block/true", headers=admin).status_code == 200
        assert c.get("/api/me", headers={"Authorization": "Bearer " + token(u.id, 2)}).status_code == 401
