"""Phase 4 end-to-end on a real Postgres: OTP login, market data, forecasts, me, alerts, 7 AM scheduling, delivery.
Prices are the REAL MSAMB snapshot; forecasts are inserted as SYNTHETIC (flagged) because models need the backfill."""
from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb

from app.api import auth as auth_mod
from app.api import me as me_mod
from app.core.config import Settings
from app.core.db import get_conn
from app.core.ratelimit import limiter
from app.main import app
from app.notify import alerts
from app.notify.channels import ConsoleSender
from app.notify.scheduler import dispatch_due, plan_alerts, plan_briefs
from app.pipeline import ext_load as X
from app.pipeline import flows
from app.pipeline import load as L
from app.pipeline.store import LocalRawStore
from tests.conftest import ADMIN, ROOT, fresh_db

pytestmark = pytest.mark.skipif(not ADMIN, reason="TEST_DATABASE_ADMIN_URL not set")
D = date(2026, 12, 20)
PHONE = "98220 12345"


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    with fresh_db("agrimind_test_p4") as conn:
        L.seed_reference(conn)
        X.seed_phase2(conn)
        flows.msamb_snapshot(conn, LocalRawStore(tmp_path_factory.mktemp("raw")),
                             ROOT / "data/snapshots/msamb_onion_2026-12-20_subset.tsv")
        with conn.cursor() as cur:
            cur.execute("SELECT name, id FROM ref.markets WHERE name IN ('Lasalgaon','Solapur','Vinchur')")
            ids = dict(cur.fetchall())
            cur.execute("SELECT id FROM ref.commodities WHERE code='onion'")
            cid = cur.fetchone()[0]
            cur.execute("""INSERT INTO ml.model_versions (target, algorithm, commodity_id, status, trained_until)
                           VALUES ('PRICE','ensemble',%s,'CHAMPION','2026-12-19') RETURNING id""", (cid,))
            mv = cur.fetchone()[0]
            for h, p50, d_, conf in ((7, 2050, "UP", 0.72), (14, 2100, "UP", 0.66), (28, 2200, "UP", 0.62)):
                cur.execute("""INSERT INTO ml.forecasts (issue_date, target_date, horizon_days, level, market_id, commodity_id,
                                   target, p10, p50, p90, direction, confidence, drivers, model_version_id, is_synthetic,
                                   summary, model_name)
                               VALUES ('2026-12-19', '2026-12-19'::date + %s, %s, 'MARKET', %s, %s, 'PRICE', %s, %s, %s, %s, %s,
                                       %s, %s, TRUE, %s, 'lightgbm')""",
                            (h, h, ids["Lasalgaon"], cid, p50 - 200, p50, p50 + 250, d_, conf,
                             Jsonb([{"key": "arrivals", "impact_pct": 4.0}, {"key": "weather", "impact_pct": 2.0}]), mv,
                             Jsonb({"en": f"Lasalgaon onion: {h}d test", "mr": f"लासलगाव कांदा: {h} दिवस चाचणी"})))
            # heavy-rain forecast in Lasalgaon's catchment, issued on D
            cur.execute("SELECT id FROM ext.weather_points WHERE name='Niphad'")
            pid = cur.fetchone()[0]
            cur.execute("""INSERT INTO ext.weather_daily (obs_date, point_id, source_id, issued_on, is_forecast, rain_mm, tmax_c)
                           VALUES ('2026-12-23', %s, (SELECT id FROM ref.data_sources WHERE code='openmeteo'), %s, TRUE, 300, 29)""",
                        (pid, D))
        conn.commit()

        sender = ConsoleSender()

        def _conn():
            yield conn
        app.dependency_overrides[get_conn] = _conn
        app.dependency_overrides[auth_mod.otp_sender] = lambda: sender
        app.dependency_overrides[auth_mod.phone_login_enabled] = lambda: None    # old OTP login, still supported
        me_mod.today_ist = lambda: D
        yield {"conn": conn, "ids": ids, "cid": cid, "sender": sender, "client": TestClient(app)}
        app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def _reset_limits():
    limiter.reset()


def login(env, phone=PHONE, consent=True):
    c, sender = env["client"], env["sender"]
    assert c.post("/v1/auth/otp/request", json={"phone": phone}).status_code == 202
    code = sender.sent[-1][1].body.split(": ")[1][:6]
    body = {"phone": phone, "code": code, "language": "mr"}
    if consent:
        body["consent_version"] = Settings().consent_version
    return c.post("/v1/auth/otp/verify", json=body)


def H(tok):
    return {"Authorization": f"Bearer {tok}"}


def test_public_market_data(env):
    c, ids = env["client"], env["ids"]
    assert c.get("/health").json()["status"] == "ok"
    assert c.get("/v1/commodities").json()[0]["names"]["mr"] == "कांदा"
    m = c.get("/v1/markets", params={"q": "lasal"}).json()
    assert m[0]["name"] == "Lasalgaon" and m[0]["sub_yards"] == 2 and m[0]["tier"] == 1
    assert c.get("/v1/markets", params={"q": "लासलगाव"}).json()[0]["id"] == ids["Lasalgaon"]
    assert all(x["name"] != "Vinchur" for x in c.get("/v1/markets", params={"state": "MH", "limit": 500}).json())


def test_prices_real_data_and_etag(env):
    c, gid = env["client"], env["ids"]["Lasalgaon"]
    r = c.get(f"/v1/markets/{gid}/prices", params={"range": "1M", "end": "2026-12-20"})
    j = r.json()
    p19 = next(p for p in j["points"] if p["date"] == "2026-12-19")
    assert p19["modal"] == 1950 and p19["arrival_qtl"] == 24712 and j["is_synthetic"] is False   # main yard; arrivals all yards
    with env["conn"].cursor() as cur:
        cur.execute("SELECT id FROM ref.markets WHERE name='Pune' AND parent_market_id IS NULL")
        pune_id = cur.fetchone()[0]
    pune = c.get(f"/v1/markets/{pune_id}/prices", params={"range": "1M", "end": "2026-12-20"}).json()
    p18 = next(p for p in pune["points"] if p["date"] == "2026-12-18")
    assert p18["main_yard_reported"] is False and p18["modal"] is None and p18["arrival_qtl"]   # sub-yards only: no price
    r2 = c.get(f"/v1/markets/{gid}/prices", params={"range": "1M", "end": "2026-12-20"},
               headers={"If-None-Match": r.headers["etag"]})
    assert r2.status_code == 304
    assert c.get(f"/v1/markets/{env['ids']['Vinchur']}/prices").status_code == 404   # sub-yards roll up into parent


def test_forecast_endpoint_language_and_flags(env, monkeypatch):
    import app.api.public as P
    monkeypatch.setattr(P, "today_ist", lambda: D)
    j = env["client"].get(f"/v1/markets/{env['ids']['Lasalgaon']}/forecast", params={"lang": "mr"}).json()
    assert j["is_synthetic"] is True and "हमीभाव नाही" in j["disclaimer"]
    assert [p["horizon_days"] for p in j["price"]] == [7, 14, 28]
    assert j["price"][0]["summary"].startswith("लासलगाव कांदा")


def test_stale_forecast_is_not_served(env, monkeypatch):
    import app.api.public as P
    monkeypatch.setattr(P, "today_ist", lambda: date(2026, 12, 23))     # issued 19 Dec: 4 days old
    r = env["client"].get(f"/v1/markets/{env['ids']['Lasalgaon']}/forecast")
    assert r.status_code == 404 and "current" in r.json()["detail"]


def test_otp_flow_consent_and_limits(env):
    c, conn = env["client"], env["conn"]
    assert c.post("/v1/auth/otp/request", json={"phone": "12345"}).status_code == 422
    r = login(env, consent=False)
    assert r.status_code == 400 and r.json()["detail"]["error"] == "consent_required"
    c.post("/v1/auth/otp/request", json={"phone": PHONE})
    assert c.post("/v1/auth/otp/verify", json={"phone": PHONE, "code": "000000"}).status_code == 400
    with conn.cursor() as cur:   # codes are only stored hashed
        cur.execute("SELECT code_hash FROM app.otp_codes")
        assert all(len(h) == 64 for (h,) in cur.fetchall())
    assert c.post("/v1/auth/otp/request", json={"phone": PHONE}).status_code == 202   # 3rd code in 15 min: allowed
    assert c.post("/v1/auth/otp/request", json={"phone": PHONE}).status_code == 429   # 4th: blocked


def test_signup_profile_subscriptions_and_brief(env):
    c, ids, conn = env["client"], env["ids"], env["conn"]
    with conn.cursor() as cur:
        cur.execute("DELETE FROM app.otp_codes")
    conn.commit()
    r = login(env, phone="9890011223")
    assert r.status_code == 200 and r.json()["new_user"] is True and r.json()["role"] == "FARMER"
    tok = r.json()["token"]
    env["token"] = tok
    with conn.cursor() as cur:   # phone stored encrypted, not in plain text
        cur.execute("SELECT phone_enc::text FROM app.users")
        assert all("9890011223" not in v for (v,) in cur.fetchall())
    assert c.get("/v1/me").status_code == 401
    assert c.patch("/v1/me", json={"language": "mr", "state_code": "MH", "district": "Nashik"}, headers=H(tok)).json()["district"] == "Nashik"
    assert c.put("/v1/me/subscriptions", json=[{"market_id": ids["Vinchur"]}], headers=H(tok)).status_code == 422
    subs = c.put("/v1/me/subscriptions", json=[{"market_id": ids["Lasalgaon"]}, {"market_id": ids["Solapur"]}], headers=H(tok)).json()
    assert {s["market"] for s in subs} == {"Lasalgaon", "Solapur"}
    assert c.put("/v1/me/notification-prefs", json={"channels": ["push", "sms"]}, headers=H(tok)).status_code == 200
    assert c.post("/v1/me/alert-rules", json={"market_id": ids["Lasalgaon"], "rule_type": "PRICE_ABOVE", "threshold": 1900},
                  headers=H(tok)).status_code == 201

    assert alerts.evaluate(conn, D) >= 2
    # the endpoint shows the last 7 days by the database clock; the fixture's alerts are dated D, so widen the window
    kinds = {a["kind"] for a in c.get("/v1/me/alerts", params={"days": (datetime.now(UTC).date() - D).days + 7}, headers=H(tok)).json()}
    assert {"PRICE_ABOVE", "HEAVY_RAIN"} <= kinds
    assert alerts.evaluate(conn, D) == 0                                # same day: no duplicates

    briefs = c.get("/v1/me/brief", headers=H(tok)).json()
    las = next(b for b in briefs if b["market_id"] == ids["Lasalgaon"])
    assert las["title"] == "ॲग्री माइंड | कांदा – लासलगाव | 20 डिसेंबर"
    assert "ताजा (19 डिसेंबर): ₹1,928/क्विंटल" in las["body"] and "आवक: 24,712 क्विंटल" in las["body"]
    assert "अंदाज: 7 दिवस ₹2,050" in las["body"] and "सूचना:" in las["body"] and "नमुना माहिती" in las["body"]
    sol = next(b for b in briefs if b["market_id"] == ids["Solapur"])
    assert "अद्याप उपलब्ध नाही" in sol["body"]                       # no forecast for Solapur -> says so


def test_7am_planning_and_delivery(env):
    c, conn = env["client"], env["conn"]
    tok = env["token"]
    assert plan_briefs(conn, D) == 4                                   # 2 markets × (push, sms)
    assert plan_briefs(conn, D) == 0                                   # idempotent
    with conn.cursor() as cur:
        cur.execute("SELECT DISTINCT scheduled_for FROM app.notifications WHERE kind='DAILY_BRIEF'")
        assert cur.fetchall() == [(datetime(2026, 12, 20, 1, 30, tzinfo=UTC),)]   # 07:00 IST
    push, sms = ConsoleSender(), ConsoleSender()
    senders = {"push": push, "sms": sms, "whatsapp": ConsoleSender()}
    s = Settings()
    early = dispatch_due(conn, senders, s, datetime(2026, 12, 20, 1, 29, tzinfo=UTC))
    assert early == {"sent": 0, "failed": 0, "retry": 0, "skipped": 0}
    assert c.post("/v1/me/devices", json={"fcm_token": "f" * 40, "platform": "android"}, headers=H(tok)).status_code == 201
    out = dispatch_due(conn, senders, s, datetime(2026, 12, 20, 1, 31, tzinfo=UTC))
    assert out["sent"] == 4
    assert {to for to, _ in sms.sent} == {"+919890011223"}             # decrypted only to send
    assert push.sent[0][1].title.startswith("ॲग्री माइंड")


def test_retry_then_fail(env):
    conn = env["conn"]
    n = plan_alerts(conn, D, datetime(2026, 12, 20, 6, 0, tzinfo=UTC))   # 11:30 IST, not quiet hours
    assert n >= 2
    bad = ConsoleSender(fail_for={"f" * 40, "+919890011223"})
    senders = {"push": bad, "sms": bad, "whatsapp": bad}
    t = datetime(2026, 12, 20, 6, 1, tzinfo=UTC)
    r1 = dispatch_due(conn, senders, Settings(), t)
    assert r1["retry"] == n and r1["sent"] == 0
    with conn.cursor() as cur:
        cur.execute("SELECT min(scheduled_for) FROM app.notifications WHERE kind='ALERT' AND status='QUEUED'")
        assert cur.fetchone()[0] == datetime(2026, 12, 20, 6, 6, tzinfo=UTC)   # +5 min backoff
    dispatch_due(conn, senders, Settings(), datetime(2026, 12, 20, 6, 7, tzinfo=UTC))
    r3 = dispatch_due(conn, senders, Settings(), datetime(2026, 12, 20, 6, 30, tzinfo=UTC))
    assert r3["failed"] == n


def test_admin_requires_role(env):
    c, conn, tok = env["client"], env["conn"], env["token"]
    assert c.get("/v1/admin/source-health", headers=H(tok)).status_code == 403
    with conn.cursor() as cur:
        cur.execute("UPDATE app.users SET role='ADMIN'")
    conn.commit()
    health = {h["source"]: h for h in c.get("/v1/admin/source-health", headers=H(tok)).json()}
    assert health["msamb"]["last_status"] == "PARTIAL" and health["datagovin"]["health"] == "never_run"
    assert c.get("/v1/admin/alias-queue", headers=H(tok)).json() == []
    with conn.cursor() as cur:
        cur.execute("UPDATE app.users SET role='FARMER'")
    conn.commit()


def test_advisor_best_mandi_and_day(env):
    c, tok, ids = env["client"], env["token"], env["ids"]
    from app.api import advisor as adv
    adv.today_ist = lambda: D
    body = {"quantity_qtl": 10, "storage_loss_pct_per_week": 1.0,
            "options": [{"market_id": ids["Lasalgaon"], "transport_rs_per_qtl": 50},
                        {"market_id": ids["Solapur"], "transport_rs_per_qtl": 150}], "lang": "en"}
    j = c.post("/v1/advisor", json=body, headers=H(tok)).json()
    assert j["best_today"]["market"] == "Lasalgaon" and j["best_today"]["p50"] == 1950 - 50     # real 19 Dec price
    sol = next(o for o in j["options"] if o["market"] == "Solapur" and o["horizon_days"] == 0)
    assert sol["p50"] == 1650 - 150
    assert j["best"]["horizon_days"] == 28 and j["best"]["p50"] == round(2200 * (1 - 0.04) - 50)   # 4 weeks of 1%/wk loss
    assert j["extra_vs_selling_today_rs"] == (round(2200 * 0.96 - 50) - 1900) * 10
    assert j["is_synthetic"] is True and "Decision support" in j["note"]
    anon = c.post("/v1/advisor", json=body)          # public website: no login needed
    assert anon.status_code == 200 and anon.json()["best"] == j["best"]
    assert c.post("/v1/advisor", json={"quantity_qtl": 10}).status_code == 422      # no markets sent, no account
    assert c.post("/v1/advisor", json=body, headers={"Authorization": "Bearer junk"}).status_code == 401


def test_admin_review_tools(env):
    c, tok, conn = env["client"], env["token"], env["conn"]
    from app.connectors.policy_news import classify
    with conn.cursor() as cur:
        cur.execute("UPDATE app.users SET role='ADMIN'")
        cur.execute("""INSERT INTO ref.market_aliases (source_id, raw_state, raw_district, raw_name, market_id, match_score)
                       VALUES ((SELECT id FROM ref.data_sources WHERE code='datagovin'), 'MH', 'Nashik', 'lasalgaon(vinchur)', NULL, 0.8)
                       RETURNING id""")
        alias_id = cur.fetchone()[0]
    conn.commit()
    X.store_candidates(conn, [("Govt imposes 25% export duty on onions", "https://example.org/a", "2026-12-20",
                               classify("Govt imposes 25% export duty on onions")),
                              ("Onion export ban rumours", "https://example.org/b", "2026-12-20",
                               classify("Govt bans onion exports"))])
    acc = c.get("/v1/admin/forecast-accuracy", params={"days": 30}, headers=H(tok))
    assert acc.status_code == 200 and acc.json()["days"] == 30          # no scores yet: empty, not an error
    q = c.get("/v1/admin/alias-queue", headers=H(tok)).json()
    assert q[0]["raw_name"] == "lasalgaon(vinchur)"
    assert c.post(f"/v1/admin/alias-queue/{alias_id}", json={"market_id": env["ids"]["Vinchur"]}, headers=H(tok)).json()["ok"]
    assert c.get("/v1/admin/alias-queue", headers=H(tok)).json() == []
    cands = c.get("/v1/admin/policy-events", params={"reviewed": False}, headers=H(tok)).json()
    duty = next(e for e in cands if e["event_type"] == "EXPORT_DUTY")
    ban = next(e for e in cands if e["event_type"] == "EXPORT_BAN")
    assert duty["value"] == 25 and duty["extracted_by"] == "RULE"
    assert c.post(f"/v1/admin/policy-events/{duty['id']}/review", json={"approve": True, "effective_from": "2026-12-21"},
                  headers=H(tok)).json()["ok"]
    assert c.post(f"/v1/admin/policy-events/{ban['id']}/review", json={"approve": False}, headers=H(tok)).json()["ok"]
    left = c.get("/v1/admin/policy-events", params={"reviewed": False}, headers=H(tok)).json()
    assert all(e["id"] not in (duty["id"], ban["id"]) for e in left)
    seeded = c.get("/v1/admin/policy-events", params={"reviewed": True}, headers=H(tok)).json()
    assert c.post(f"/v1/admin/policy-events/{seeded[-1]['id']}/review", json={"approve": False},
                  headers=H(tok)).status_code == 404                     # curated seed events are protected
    assert c.patch("/v1/admin/commodities/onion", json={"sort_order": 2}, headers=H(tok)).json()["ok"]
    assert c.get("/v1/admin/commodities", headers=H(tok)).json()[0]["sort_order"] == 2
    with conn.cursor() as cur:
        cur.execute("UPDATE app.users SET role='FARMER'")
    conn.commit()


def test_export_and_delete(env):
    c, tok, conn = env["client"], env["token"], env["conn"]
    ex = c.get("/v1/me/export", headers=H(tok)).json()
    assert ex["phone"] == "+919890011223" and len(ex["subscriptions"]) == 2 and ex["notifications"]
    assert c.delete("/v1/me", headers=H(tok)).status_code == 204
    assert c.get("/v1/me", headers=H(tok)).status_code == 401
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM app.notifications")
        assert cur.fetchone()[0] == 0                                    # personal data gone


def test_price_by_onion_type_and_variety(env):
    c, gid = env["client"], env["ids"]["Lasalgaon"]
    j = c.get(f"/v1/markets/{gid}/varieties", params={"end": "2026-12-20"}).json()
    assert j["grouped"] is True and j["unit"]["price"] == "Rs/qtl"
    red = next(t for t in j["types"] if t["type"] == "red")         # MSAMB "लाल" -> Red
    assert red["date"] == "2026-12-19" and red["modal"] == 1950     # main yard only, latest day
    assert all(v["type"] == "red" for v in j["varieties"]) and j["varieties"][0]["variety"] == "Red"
    assert c.get(f"/v1/markets/{env['ids']['Vinchur']}/varieties").status_code == 404     # sub-yard
    assert c.get(f"/v1/markets/{gid}/varieties", params={"end": "2025-01-01"}).status_code == 404   # nothing in 30 days
