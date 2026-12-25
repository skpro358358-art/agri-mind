import json
from datetime import date
from pathlib import Path

import pytest

from app.connectors import comtrade, openmeteo
from app.connectors.policy_news import classify

FIX = Path(__file__).parent / "fixtures"
PTS = [openmeteo.Point("Lasalgaon", 20.1427, 74.23946), openmeteo.Point("Niphad", 20.07935, 74.10926)]


def test_openmeteo_archive_maps_by_position():
    recs = openmeteo.parse(json.loads((FIX / "openmeteo_archive_lasalgaon_niphad.json").read_text()), PTS, False)
    assert len(recs) == 70
    las19 = next(r for r in recs if r.point == "Lasalgaon" and r.obs_date == date(2026, 12, 19))
    assert las19.values == {"tmax_c": 28.6, "tmin_c": 14.6, "rain_mm": 0, "rh_mean": 50}
    assert las19.issued_on == las19.obs_date and not las19.is_forecast
    nip19 = next(r for r in recs if r.point == "Niphad" and r.obs_date == date(2026, 12, 19))
    assert nip19.values["tmax_c"] == 28.9


def test_openmeteo_forecast_and_guards():
    payload = json.loads((FIX / "openmeteo_forecast_lasalgaon.json").read_text())
    recs = openmeteo.parse(payload, PTS[:1], True, issued_on=date(2026, 12, 20))
    assert len(recs) == 16 and all(r.is_forecast and r.issued_on == date(2026, 12, 20) for r in recs)
    assert recs[4].values["precip_prob"] == 2
    with pytest.raises(ValueError):
        openmeteo.parse(payload, PTS, True, issued_on=date(2026, 12, 20))
    payload["daily"]["temperature_2m_max"][0] = None
    payload["daily"]["temperature_2m_min"][0] = None
    payload["daily"]["precipitation_sum"][0] = None
    payload["daily"]["precipitation_probability_max"][0] = None
    assert len(openmeteo.parse(payload, PTS[:1], True, issued_on=date(2026, 12, 20))) == 15   # nulls skipped, not filled


def test_comtrade_parse():
    recs = comtrade.parse(json.loads((FIX / "comtrade_india_onion_exports_202506.json").read_text()))
    assert len(recs) == 13
    world = next(r for r in recs if r.partner_code == 0)
    assert world.period_month == date(2025, 6, 1) and world.flow == "EXPORT"
    assert world.value_usd / (world.qty_kg / 1000) == pytest.approx(273.2, abs=0.1)   # USD per tonne
    assert next(r for r in recs if r.partner_code == 144).qty_kg == 21677950        # Sri Lanka


@pytest.mark.parametrize("headline,etype,value", [
    ("Centre withdraws 20% duty on onion export effective from April 1", "EXPORT_DUTY", 0.0),
    ("Govt imposes 40 per cent export duty on onions", "EXPORT_DUTY", 40.0),
    ("Government bans onion exports till March 31 to check prices", "EXPORT_BAN", None),
    ("Govt lifts ban on onion exports; imposes MEP of $550 per tonne", "EXPORT_BAN_LIFTED", None),
    ("Onion MEP fixed at USD 800 per tonne", "MEP", 800.0),
    ("Centre begins targeted release of onions from buffer stocks", "BUFFER_RELEASE", None),
    ("केंद्र सरकार ने प्याज निर्यात पर 20% शुल्क वापस लिया", None, None),   # Hindi: onion matched, no English rule
])
def test_headline_classifier(headline, etype, value):
    c = classify(headline)
    if etype is None:
        assert c is None
    else:
        assert c.event_type == etype and c.value == value


def test_classifier_ignores_other_commodities():
    assert classify("Govt bans wheat exports") is None
