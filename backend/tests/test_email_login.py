"""Email + password sign-up and sign-in. Needs TEST_DATABASE_ADMIN_URL."""
import os

import pytest
from fastapi.testclient import TestClient

ADMIN = os.getenv("TEST_DATABASE_ADMIN_URL")
pytestmark = pytest.mark.skipif(not ADMIN, reason="TEST_DATABASE_ADMIN_URL not set")
PW = "kanda-2026!"


@pytest.fixture()
def e():
    from app.core.config import get_settings
    from app.core.db import get_conn
    from app.core.ratelimit import limiter
    from app.main import app
    from app.pipeline import load as L
    from tests.conftest import fresh_db
    limiter.reset()
    with fresh_db("agrimind_test_email") as conn:
        L.seed_reference(conn)

        def _conn():
            yield conn
        app.dependency_overrides[get_conn] = _conn
        yield {"conn": conn, "c": TestClient(app), "s": get_settings()}
        app.dependency_overrides.clear()


def reg(c, s, email="Ramesh.Patil@example.com", pw=PW, consent=True):
    body = {"email": email, "password": pw, "language": "mr"}
    if consent:
        body["consent_version"] = s.consent_version
    return c.post("/v1/auth/register", json=body)


def test_register_then_login(e):
    c, s, conn = e["c"], e["s"], e["conn"]
    r = reg(c, s)
    assert r.status_code == 201 and r.json()["new_user"] is True
    me = c.get("/v1/me", headers={"Authorization": f"Bearer {r.json()['token']}"}).json()
    assert me["email"] == "ramesh.patil@example.com" and me["profile_complete"] is False
    with conn.cursor() as cur:   # never stored in plain text
        cur.execute("SELECT email_enc::text, password_hash, phone_hash FROM app.users")
        enc, ph, phone = cur.fetchone()
        assert "ramesh" not in enc and PW not in ph and ph.startswith("scrypt$") and phone is None
    r2 = c.post("/v1/auth/login", json={"email": " RAMESH.patil@example.com ", "password": PW})
    assert r2.status_code == 200 and r2.json()["new_user"] is False and r2.json()["user_id"] == r.json()["user_id"]


def test_register_rules(e):
    c, s = e["c"], e["s"]
    assert reg(c, s, consent=False).json()["detail"]["error"] == "consent_required"
    assert reg(c, s, email="not-an-email").status_code == 422
    assert reg(c, s, pw="short").json()["detail"]["error"] == "weak_password"
    assert reg(c, s, pw="11111111").json()["detail"]["error"] == "weak_password"
    assert reg(c, s).status_code == 201
    dup = reg(c, s, email="ramesh.patil@example.com")
    assert dup.status_code == 409 and dup.json()["detail"]["error"] == "email_taken"
    r = c.post("/v1/auth/register", json={"email": "x@y.in", "password": PW, "consent_version": s.consent_version, "role": "ADMIN"})
    assert r.json()["role"] == "FARMER"


def test_wrong_password_unknown_email_and_lockout(e):
    c, s = e["c"], e["s"]
    reg(c, s)
    bad = c.post("/v1/auth/login", json={"email": "ramesh.patil@example.com", "password": "wrong-pass"})
    nobody = c.post("/v1/auth/login", json={"email": "nobody@example.com", "password": PW})
    assert bad.status_code == nobody.status_code == 401 and bad.json() == nobody.json()   # doesn't reveal who has an account
    codes = [c.post("/v1/auth/login", json={"email": "ramesh.patil@example.com", "password": f"guess{i}"}).status_code
             for i in range(12)]
    assert codes[-1] == 429


def test_change_password_and_admin_reset(e):
    from app.users import make_admin, reset_password, rows
    c, s, conn = e["c"], e["s"], e["conn"]
    tok = reg(c, s).json()["token"]
    H = {"Authorization": f"Bearer {tok}"}
    assert c.post("/v1/auth/password", headers=H, json={"old_password": "nope", "new_password": "newpass-123"}).status_code == 400
    assert c.post("/v1/auth/password", headers=H, json={"old_password": PW, "new_password": "newpass-123"}).json() == {"changed": True}
    assert c.post("/v1/auth/login", json={"email": "ramesh.patil@example.com", "password": "newpass-123"}).status_code == 200
    temp = reset_password(conn, "Ramesh.Patil@example.com", s)
    assert temp and c.post("/v1/auth/login", json={"email": "ramesh.patil@example.com", "password": temp}).status_code == 200
    assert reset_password(conn, "nobody@x.in", s) is None
    assert make_admin(conn, "ramesh.patil@example.com", s)
    r = rows(conn, s.phone_enc_key)[0]
    assert r["email"] == "ramesh.patil@example.com" and r["phone"] is None and r["role"] == "ADMIN"


def test_phone_login_off_by_default(e):
    assert e["c"].post("/v1/auth/otp/request", json={"phone": "9822011111"}).status_code == 404
