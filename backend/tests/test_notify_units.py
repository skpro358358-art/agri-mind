"""Pure unit tests: brief rendering, signals, quiet hours, channel adapters, phone/OTP helpers."""
from datetime import UTC, date, datetime, time

import httpx
import pytest

from app.core.config import Settings
from app.core.security import (
    InvalidPhone,
    decode_token,
    issue_token,
    normalize_phone,
    otp_hash,
    otp_matches,
    phone_hash,
)
from app.notify.brief import BriefData, render, signal
from app.notify.channels import FCMSender, Message, TwilioSender
from app.notify.scheduler import defer_out_of_quiet, in_quiet_hours, local_to_utc

S = Settings()


def brief(**kw):
    b = BriefData(date(2026, 12, 20), {"en": "Onion", "mr": "कांदा", "hi": "प्याज"},
                  {"en": "Lasalgaon", "mr": "लासलगाव"}, 1, price_date=date(2026, 12, 20), modal=1928,
                  change_pct=-4.4, arrival_qtl=24712,
                  forecasts={7: {"p10": 1800, "p50": 2050, "p90": 2300, "direction": "UP", "confidence": 0.72,
                                 "low_confidence": False, "drivers": [{"key": "arrivals", "impact_pct": 4.2},
                                                                      {"key": "weather", "impact_pct": 3.1}]},
                             15: {"p10": 1800, "p50": 2100, "p90": 2400, "direction": "UP", "confidence": 0.65, "low_confidence": False, "drivers": []},
                             30: {"p10": 1700, "p50": 2200, "p90": 2600, "direction": "UP", "confidence": 0.61, "low_confidence": False, "drivers": []}},
                  alert={"text": {"en": "Heavy rain forecast in growing areas (80 mm, next 7 days)"}})
    for k, v in kw.items():
        setattr(b, k, v)
    return b


def test_brief_matches_spec_format_en():
    r = render(brief(), "en")
    assert r["title"] == "Agri Mind | Onion – Lasalgaon | 20 Dec"
    lines = r["body"].split("\n")
    assert lines[0] == "Today: ₹1,928/qtl (-4.4%) | Arrival: 24,712 qtl"
    assert lines[1] == "Forecast: 7d ₹2,050 | 15d ₹2,100 | 30d ₹2,200 (Trend: Up, confidence 72%)"
    assert lines[2] == "Key drivers: Arrivals (+4%), Rain & weather in growing areas (+3%)"
    assert lines[3].startswith("Alert: Heavy rain")
    assert "Signal: holding may pay" in lines[4] and "(info only, not advice)" in lines[4]


def test_brief_marathi_hindi_and_latest_label():
    b = brief(price_date=date(2026, 12, 19))
    mr = render(b, "mr")
    assert mr["title"] == "ॲग्री माइंड | कांदा – लासलगाव | 20 डिसेंबर"
    assert mr["body"].startswith("ताजा (19 डिसेंबर): ₹1,928/क्विंटल")
    assert "अंदाज: 7 दिवस ₹2,050" in mr["body"] and "कल: वाढ, खात्री 72%" in mr["body"]
    hi = render(b, "hi")
    assert "लासलगाव" in hi["title"] and "प्याज" in hi["title"]      # Hindi falls back to the Devanagari (Marathi) name
    assert "रुझान: तेजी" in hi["body"]
    assert len(mr["sms"]) <= 480


def test_brief_labels_synthetic_low_confidence_and_missing():
    b = brief(synthetic=True)
    b.forecasts[7]["low_confidence"] = True
    r = render(b, "en")
    assert "Sample data, not real prices" in r["body"] and "Sample data" in r["sms"]
    assert "Low confidence" in r["body"]
    empty = render(BriefData(date(2026, 12, 20), {"en": "Onion"}, {"en": "Satana"}, 2), "en")
    assert "No recent report" in empty["body"] and "not available yet" in empty["body"]


def test_signal_rules():
    assert signal(brief()) == "HOLD"
    b = brief()
    for h in (15, 30):
        b.forecasts[h].update(p50=1700, direction="DOWN", confidence=0.7)
    assert signal(b) == "SELL"
    b.forecasts[15]["confidence"] = b.forecasts[30]["confidence"] = 0.4
    assert signal(b) == "NONE"                                      # not confident enough to say anything


def test_timezones_and_quiet_hours():
    assert local_to_utc(date(2026, 12, 20), time(7), "Asia/Kolkata") == datetime(2026, 12, 20, 1, 30, tzinfo=UTC)
    assert local_to_utc(date(2026, 12, 20), time(7), "Asia/Dubai") == datetime(2026, 12, 20, 3, 0, tzinfo=UTC)
    assert in_quiet_hours(time(23), time(21), time(6, 30)) and in_quiet_hours(time(5), time(21), time(6, 30))
    assert not in_quiet_hours(time(12), time(21), time(6, 30))
    # 23:00 IST alert waits until 06:30 IST next day
    now = datetime(2026, 12, 20, 17, 30, tzinfo=UTC)
    assert defer_out_of_quiet(now, "Asia/Kolkata", time(21), time(6, 30)) == datetime(2026, 12, 21, 1, 0, tzinfo=UTC)
    noon = datetime(2026, 12, 20, 6, 30, tzinfo=UTC)
    assert defer_out_of_quiet(noon, "Asia/Kolkata", time(21), time(6, 30)) == noon


def test_phone_and_otp_helpers():
    for raw in ("98220 12345", "+91 9822012345", "09822012345", "919822012345"):
        assert normalize_phone(raw) == "+919822012345"
    for bad in ("12345", "5822012345", "+1 4155550100"):
        with pytest.raises(InvalidPhone):
            normalize_phone(bad)
    ph = phone_hash("+919822012345", S)
    assert len(ph) == 64 and "9822012345" not in ph
    h = otp_hash(ph, "123456", S)
    assert otp_matches(ph, "123456", h, S) and not otp_matches(ph, "123457", h, S)
    t = issue_token("u1", "FARMER", S)
    assert decode_token(t, S)["sub"] == "u1"


def test_fcm_and_twilio_payloads():
    seen = {}

    def handler(req: httpx.Request):
        seen[req.url.host] = req
        if req.url.host == "fcm.googleapis.com":
            return httpx.Response(200, json={"name": "projects/p/messages/1"})
        return httpx.Response(201, json={"sid": "SM1"})

    t = httpx.Client(transport=httpx.MockTransport(handler))
    r = FCMSender("agrimind", lambda: "tok", t).send("device-token", Message("T", "B", {"market_id": 5}))
    assert r.ok and seen["fcm.googleapis.com"].headers["authorization"] == "Bearer tok"
    body = seen["fcm.googleapis.com"].read().decode()
    assert '"token":"device-token"' in body.replace(" ", "") and '"market_id":"5"' in body.replace(" ", "")
    w = TwilioSender("AC1", "secret", "+14155550100", whatsapp=True, client=t).send("+919822012345", Message("T", "Hi"))
    assert w.ok
    form = seen["api.twilio.com"].read().decode()
    assert "To=whatsapp%3A%2B919822012345" in form and "From=whatsapp%3A%2B14155550100" in form

    dead = FCMSender("agrimind", lambda: "tok", httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(404, json={"error": {"status": "NOT_FOUND"}})))).send("x", Message("T", "B"))
    assert not dead.ok and not dead.retryable


def test_prod_config_guard():
    p = Settings(env="prod", allow_synthetic_data=False, s3_secret_key="x").validate_for_prod()
    assert any("JWT_SECRET" in x for x in p) and any("console" in x for x in p)


def test_console_otp_hint_only_in_dev(capsys):
    from app.api.auth import console_otp_hint
    from app.core.config import Settings
    from app.notify.channels import ConsoleSender
    console_otp_hint(ConsoleSender(), Settings(env="dev"), "+919822012345", "482913")
    out = capsys.readouterr().out
    assert "482913" in out and "9822012345" not in out          # code shown, phone masked
    console_otp_hint(ConsoleSender(), Settings(env="prod"), "+919822012345", "482913")
    console_otp_hint(object(), Settings(env="dev"), "+919822012345", "482913")   # real SMS sender: nothing printed
    assert capsys.readouterr().out == ""
