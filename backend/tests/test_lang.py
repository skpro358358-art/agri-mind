"""Every server-side text table has all 7 languages, with the same {placeholders} as English."""
import re

import pytest

from app.api import advisor, auth, public
from app.core.lang import LANGS, pick
from app.ml import explain
from app.notify import alerts, brief

PH = re.compile(r"\{(\w+)")
FLAT = [explain.LOW_CONF, explain.DISCLAIMER, explain.SUMMARY, advisor.NOTE, public.DISCLAIMER, auth.OTP_TEXT]
NESTED = [explain.LABELS, explain.DIRECTION_WORDS, brief.T, brief.SIGNAL, alerts.TEXT, alerts.POLICY_TEXT]


def _check(d: dict):
    assert set(d) == set(LANGS), sorted(set(LANGS) - set(d))
    want = set(PH.findall(d["en"])) - {"crop_l"}
    for lang, text in d.items():
        assert text.strip(), lang
        got = set(PH.findall(text)) - {"crop_l"}
        assert got == want or got | {"crop"} == want | {"crop"}, (lang, text)


@pytest.mark.parametrize("table", FLAT)
def test_flat_tables_complete(table):
    _check(table)


@pytest.mark.parametrize("table", NESTED)
def test_nested_tables_complete(table):
    for v in table.values():
        _check(v)


def test_months_and_pick():
    assert all(len(brief.MONTHS[x]) == 12 for x in LANGS)
    assert pick({"en": "Onion", "ta": "வெங்காயம்"}, "ta") == "வெங்காயம்"
    assert pick({"en": "Onion"}, "kn") == "Onion"


def test_brief_and_summary_render_in_new_languages():
    from datetime import date
    b = brief.BriefData(issue_date=date(2026, 12, 20), commodity={"en": "Tomato", "ta": "தக்காளி"},
                        market={"en": "Pune", "ta": "புனே"}, market_id=1, price_date=date(2026, 12, 20),
                        modal=1400, change_pct=-3.0, arrival_qtl=3151)
    out = brief.render(b, "ta")
    assert "தக்காளி" in out["title"] and "இன்று" in out["body"] and "டிச" in out["title"]
    s = explain.summary({"en": "Pune", "gu": "પુણે"}, 7, 1200, 1400, 1700, {"direction": "DOWN", "confidence": 0.7},
                        [{"key": "arrivals", "impact_pct": -5}], "gu", {"en": "Tomato", "gu": "ટામેટા"})
    assert s.startswith("પુણે ટામેટા: 7 દિવસમાં") and "મંદી" in s and "આવક (-5%)" in s
    en = explain.summary({"en": "Pune"}, 7, 1200, 1400, 1700, {"direction": "UP", "confidence": 0.7}, [], "en",
                         {"en": "Tomato"})
    assert en.startswith("Pune tomato: modal price expected around ₹1,400/qtl in 7 days")
