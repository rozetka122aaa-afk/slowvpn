import os
os.environ.update(DATABASE_URL="sqlite:///test.db", ADMIN_EMAIL="admin@demo.io", ADMIN_PASSWORD="admin-pass-1")
if os.path.exists("test.db"): os.remove("test.db")
from fastapi.testclient import TestClient
from api import app

def test_flow():
    with TestClient(app) as c:
        h = lambda url, e, p: {"Authorization": "Bearer " + c.post(url, json={"email": e, "password": p}).json()["token"]}
        u = h("/api/register", "a@b.io", "password123")
        assert c.post("/api/connect", json={"code": "us"}, headers=u).status_code == 400
        assert c.post("/api/buy/pro", headers=u).status_code == 200
        assert c.post("/api/connect", json={"code": "us", "boost": True}, headers=u).json()["ping"] > 500
        assert c.post("/api/disconnect", headers=u).status_code == 200
        assert c.get("/api/me", headers=u).json()["count"] == 1
        assert c.get("/api/admin/overview", headers=u).status_code == 403
        a = h("/api/login", "admin@demo.io", "admin-pass-1")
        assert c.post("/api/admin/users/2/plan/ultra", headers=a).status_code == 200
        assert c.get("/api/admin/overview", headers=a).json()["logs"]

def test_postgres_url_uses_psycopg3():
    from core import normalize_database_url
    assert normalize_database_url("postgres://user:pass@host:5432/db") == "postgresql+psycopg://user:pass@host:5432/db"
    assert normalize_database_url("postgresql://user:pass@host:5432/db") == "postgresql+psycopg://user:pass@host:5432/db"
    assert normalize_database_url("sqlite:///test.db") == "sqlite:///test.db"
