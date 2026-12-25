"""Sign-up profile, activity tracking, update opt-in and the owner's user list. Needs TEST_DATABASE_ADMIN_URL."""
import os

import pytest
from fastapi.testclient import TestClient

ADMIN = os.getenv("TEST_DATABASE_ADMIN_URL")
pytestmark = pytest.mark.skipif(not ADMIN, reason="TEST_DATABASE_ADMIN_URL not set")


@pytest.fixture()
def env():
    from app.core.config import get_settings
    from app.core.db import get_conn
    from app.core.security import issue_token, normalize_phone, phone_hash
    from app.main import app
    from app.pipeline import load as L
    from tests.conftest import fresh_db
    s = get_settings()
    with fresh_db("agrimind_test_users") as conn:
        L.seed_reference(conn)
        users = {}
        with conn.cursor() as cur:
            for phone, role in (("9822011111", "FARMER"), ("9822022222", "ADMIN")):
                e164 = normalize_phone(phone)
                cur.execute("""INSERT INTO app.users (phone_hash, phone_enc, role, language, consent_at, consent_version)
                               VALUES (%s, pgp_sym_encrypt(%s, %s), %s, 'mr', now(), 'v1') RETURNING id""",
                            (phone_hash(e164, s), e164, s.phone_enc_key, role))
                uid = str(cur.fetchone()[0])
                users[role] = {"id": uid, "tok": issue_token(uid, role, s), "e164": e164}
        conn.commit()

        def _conn():
            yield conn
        app.dependency_overrides[get_conn] = _conn
        yield {"conn": conn, "c": TestClient(app), "u": users, "s": s}
        app.dependency_overrides.clear()


def H(tok, **extra):
    return {"Authorization": f"Bearer {tok}", **extra}


def test_profile_fields_and_completeness(env):
    c, tok = env["c"], env["u"]["FARMER"]["tok"]
    assert c.get("/v1/me", headers=H(tok)).json()["profile_complete"] is False
    r = c.patch("/v1/me", headers=H(tok), json={"display_name": "Ramesh Patil", "state_code": "MH", "district": "Nashik",
                                                "taluka": " Niphad ", "village": "Vinchur"})
    j = r.json()
    assert r.status_code == 200 and j["profile_complete"] is True
    assert (j["district"], j["taluka"], j["village"], j["updates_opt_in"]) == ("Nashik", "Niphad", "Vinchur", False)
    assert c.patch("/v1/me", headers=H(tok), json={"state_code": "MH", "district": "Atlantis"}).status_code == 422


def test_update_opt_in_records_time_and_can_be_withdrawn(env):
    c, tok, conn = env["c"], env["u"]["FARMER"]["tok"], env["conn"]
    c.patch("/v1/me", headers=H(tok), json={"updates_opt_in": True})
    with conn.cursor() as cur:
        cur.execute("SELECT updates_opt_in, updates_opt_in_at IS NOT NULL FROM app.users WHERE id=%s", (env["u"]["FARMER"]["id"],))
        assert cur.fetchone() == (True, True)
    c.patch("/v1/me", headers=H(tok), json={"updates_opt_in": False})
    with conn.cursor() as cur:
        cur.execute("SELECT updates_opt_in, updates_opt_in_at FROM app.users WHERE id=%s", (env["u"]["FARMER"]["id"],))
        assert cur.fetchone() == (False, None)


def test_last_seen_and_app_version_are_recorded(env):
    c, tok, conn = env["c"], env["u"]["FARMER"]["tok"], env["conn"]
    c.get("/v1/me", headers=H(tok, **{"X-App-Version": "0.7.0", "X-App-Platform": "android"}))
    with conn.cursor() as cur:
        cur.execute("SELECT last_seen_at IS NOT NULL, app_version, app_platform FROM app.users WHERE id=%s",
                    (env["u"]["FARMER"]["id"],))
        assert cur.fetchone() == (True, "0.7.0", "android")
    c.get("/v1/me", headers=H(tok, **{"X-App-Platform": "toaster"}))           # unknown platform ignored
    with conn.cursor() as cur:
        cur.execute("SELECT app_platform FROM app.users WHERE id=%s", (env["u"]["FARMER"]["id"],))
        assert cur.fetchone()[0] == "android"


def test_user_list_is_admin_only_and_has_phone(env):
    c, u = env["c"], env["u"]
    c.patch("/v1/me", headers=H(u["FARMER"]["tok"]), json={"display_name": "रमेश पाटील", "state_code": "MH",
                                                          "district": "Nashik", "taluka": "Niphad", "village": "Vinchur"})
    assert c.get("/v1/admin/users", headers=H(u["FARMER"]["tok"])).status_code == 403
    assert c.get("/v1/admin/users").status_code == 401
    j = c.get("/v1/admin/users", headers=H(u["ADMIN"]["tok"])).json()
    farmer = next(x for x in j["users"] if x["user_id"] == u["FARMER"]["id"])
    assert farmer["phone"] == u["FARMER"]["e164"] and farmer["village"] == "Vinchur" and farmer["name"] == "रमेश पाटील"
    r = c.get("/v1/admin/users", params={"format": "csv"}, headers=H(u["ADMIN"]["tok"]))
    assert r.headers["content-type"].startswith("text/csv") and r.text.startswith("\ufeffuser_id,email,phone,name")
    assert "रमेश पाटील" in r.text and r.headers["cache-control"] == "no-store"
    sm = c.get("/v1/admin/users/summary", headers=H(u["ADMIN"]["tok"])).json()
    assert sm["users"] == 2 and sm["profile_complete"] == 1 and sm["by_district"]["Nashik"] == 1


def test_make_admin_and_districts(env):
    from app.users import make_admin
    assert make_admin(env["conn"], "9822011111", env["s"]) is True
    assert make_admin(env["conn"], "9000000000", env["s"]) is False
    d = env["c"].get("/v1/districts", params={"state": "mh"}).json()
    assert d["state"] == "MH" and "Nashik" in d["districts"] and "Solapur" in d["districts"]
    assert env["c"].get("/v1/districts", params={"state": "ZZ"}).status_code == 404
    assert any(s["code"] == "MH" for s in env["c"].get("/v1/states").json())
