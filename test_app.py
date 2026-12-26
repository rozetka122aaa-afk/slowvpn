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
