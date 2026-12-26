"""The 7 AM brief: gather the numbers for one user's market, then render it in any of the 7 languages.

Format (from the product brief):
  Agri Mind | Onion – Lasalgaon | 20 Dec
  Today: Rs X/qtl (Y%) | Arrival: Z qtl
  Forecast: 7d Rs A | 14d Rs B | 28d Rs C (Trend: Up, confidence 72%)
  Key drivers: [driver1], [driver2]
  Alert: [policy/weather alert]
Mandis report in the evening, so "Today" is the latest report. If that isn't today's date, the line
says "Latest (19 Dec)". Synthetic data and low confidence are always labelled.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import psycopg

from app.core.lang import fill
from app.ml.explain import DIRECTION_WORDS, LABELS, LOW_CONF

MONTHS = {
    "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
    "hi": ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"],
    "mr": ["जानेवारी", "फेब्रुवारी", "मार्च", "एप्रिल", "मे", "जून", "जुलै", "ऑगस्ट", "सप्टेंबर", "ऑक्टोबर", "नोव्हेंबर", "डिसेंबर"],
}
T = {
    "brand": {"en": "Agri Mind", "hi": "एग्री माइंड", "mr": "ॲग्री माइंड"},
    "today": {"en": "Today", "hi": "आज", "mr": "आज"},
    "latest": {"en": "Latest", "hi": "ताज़ा", "mr": "ताजा"},
    "qtl": {"en": "qtl", "hi": "क्विंटल", "mr": "क्विंटल"},
    "arrival": {"en": "Arrival", "hi": "आवक", "mr": "आवक"},
    "forecast": {"en": "Forecast", "hi": "अनुमान", "mr": "अंदाज"},
    "d": {"en": "d", "hi": " दिन", "mr": " दिवस"},
    "trend": {"en": "Trend", "hi": "रुझान", "mr": "कल"},
    "confidence": {"en": "confidence", "hi": "भरोसा", "mr": "खात्री"},
    "drivers": {"en": "Key drivers", "hi": "मुख्य कारण", "mr": "मुख्य कारणे"},
    "alert": {"en": "Alert", "hi": "चेतावनी", "mr": "सूचना"},
    "no_price": {"en": "No recent report from this market", "hi": "इस मंडी से हाल की रिपोर्ट नहीं",
                 "mr": "या बाजार समितीकडून अलीकडील अहवाल नाही"},
    "no_fc": {"en": "Forecast: not available yet", "hi": "अनुमान: अभी उपलब्ध नहीं", "mr": "अंदाज: अद्याप उपलब्ध नाही"},
    "sample": {"en": "⚠ Sample data, not real prices", "hi": "⚠ नमूना डेटा, असली भाव नहीं",
               "mr": "⚠ नमुना माहिती, खरे दर नाहीत"},
    "info": {"en": "(info only, not advice)", "hi": "(केवल जानकारी, सलाह नहीं)", "mr": "(फक्त माहिती, सल्ला नाही)"},
}
DIRECTION = DIRECTION_WORDS
SIGNAL = {
    "HOLD": {"en": "Signal: holding may pay (prices seen rising)", "hi": "संकेत: रुकना फायदेमंद हो सकता है (भाव बढ़ने का अनुमान)",
             "mr": "संकेत: थांबणे फायद्याचे ठरू शकते (दर वाढण्याचा अंदाज)"},
    "SELL": {"en": "Signal: consider selling soon (prices seen falling)", "hi": "संकेत: जल्द बेचने पर विचार करें (भाव घटने का अनुमान)",
             "mr": "संकेत: लवकर विक्रीचा विचार करा (दर घटण्याचा अंदाज)"},
    "NONE": {"en": "Signal: no strong signal", "hi": "संकेत: कोई स्पष्ट संकेत नहीं", "mr": "संकेत: स्पष्ट संकेत नाही"},
}
for _n, _t in (("MONTHS", MONTHS), ("T", T), ("SIGNAL", SIGNAL)):
    fill(_t, "brief." + _n)
SIGNAL_MOVE, SIGNAL_CONF = 0.05, 0.6


@dataclass
class BriefData:
    issue_date: date
    commodity: dict              # names_i18n
    market: dict                 # names_i18n (+ 'en')
    market_id: int
    price_date: date | None = None
    modal: float | None = None
    change_pct: float | None = None
    arrival_qtl: float | None = None
    forecasts: dict = field(default_factory=dict)    # horizon -> {p10,p50,p90,direction,confidence,low_confidence,drivers}
    alert: dict | None = None                       # {"text": {lang: ...}, "severity": ...}
    synthetic: bool = False


def _name(d: dict, lang: str) -> str:
    return d.get(lang) or d.get("mr" if lang == "hi" else "en") or d.get("en", "")


def _day(d: date, lang: str) -> str:
    return f"{d.day} {MONTHS[lang][d.month - 1]}"


def _rs(x: float) -> str:
    return f"₹{x:,.0f}"


def signal(b: BriefData) -> str:
    if b.modal is None:
        return "NONE"
    for h in (15, 30):
        f = b.forecasts.get(h)
        if not f or f["confidence"] < SIGNAL_CONF or f.get("low_confidence"):
            continue
        chg = f["p50"] / b.modal - 1
        if chg >= SIGNAL_MOVE and f["direction"] == "UP":
            return "HOLD"
        if chg <= -SIGNAL_MOVE and f["direction"] == "DOWN":
            return "SELL"
    return "NONE"


def render(b: BriefData, lang: str = "en") -> dict:
    """Returns {'title', 'body', 'sms'} in the requested language."""
    lang = lang if lang in MONTHS else "en"
    title = f"{T['brand'][lang]} | {_name(b.commodity, lang)} – {_name(b.market, lang)} | {_day(b.issue_date, lang)}"
    lines = []
    if b.modal is not None and b.price_date:
        label = T["today"][lang] if b.price_date == b.issue_date else f"{T['latest'][lang]} ({_day(b.price_date, lang)})"
        chg = f" ({b.change_pct:+.1f}%)" if b.change_pct is not None else ""
        arr = f" | {T['arrival'][lang]}: {b.arrival_qtl:,.0f} {T['qtl'][lang]}" if b.arrival_qtl is not None else ""
        lines.append(f"{label}: {_rs(b.modal)}/{T['qtl'][lang]}{chg}{arr}")
    else:
        lines.append(T["no_price"][lang])
    if b.forecasts:
        parts = " | ".join(f"{h}{T['d'][lang]} {_rs(b.forecasts[h]['p50'])}" for h in sorted(b.forecasts) if h in (7, 15, 30))
        lead = b.forecasts.get(7) or b.forecasts[min(b.forecasts)]
        trend = (f" ({T['trend'][lang]}: {DIRECTION[lead['direction']][lang]}, "
                 f"{T['confidence'][lang]} {round(lead['confidence'] * 100)}%)")
        lines.append(f"{T['forecast'][lang]}: {parts}{trend}")
        if lead.get("low_confidence"):
            lines.append(LOW_CONF[lang])
        drv = lead.get("drivers") or next((f["drivers"] for f in b.forecasts.values() if f.get("drivers")), [])
        if drv:
            lines.append(f"{T['drivers'][lang]}: " + ", ".join(
                f"{LABELS[d['key']][lang]} ({d['impact_pct']:+.0f}%)" for d in drv[:2] if d.get("key") in LABELS))
    else:
        lines.append(T["no_fc"][lang])
    if b.alert:
        lines.append(f"{T['alert'][lang]}: {b.alert['text'].get(lang) or b.alert['text']['en']}")
    lines.append(f"{SIGNAL[signal(b)][lang]} {T['info'][lang]}")
    if b.synthetic:
        lines.append(T["sample"][lang])
    sms = title.split(" | ", 1)[1] + ": " + " · ".join(lines[:2])
    if b.synthetic:
        sms += " " + T["sample"][lang]
    return {"title": title, "body": "\n".join(lines), "sms": f"{T['brand'][lang]}: {sms}"[:480]}


# ------------------------------------------------------------------ data from the database
LATEST_PRICE = """
SELECT p.price_date,
       sum(p.arrival_tonnes)::float AS arr_t,
       (sum(p.modal_price * p.arrival_tonnes) / nullif(sum(p.arrival_tonnes), 0))::float AS modal_w,
       avg(p.modal_price)::float AS modal_avg,
       bool_or(p.is_synthetic) AS syn
FROM mkt.v_prices_canonical p
WHERE p.market_id IN (SELECT id FROM ref.markets WHERE id = %(gid)s OR parent_market_id = %(gid)s)
  AND p.commodity_id = %(cid)s AND p.price_date <= %(d)s AND p.price_date > %(d)s - 10
GROUP BY p.price_date ORDER BY p.price_date DESC LIMIT 2
"""
LATEST_FC = """
SELECT horizon_days, p10::float, p50::float, p90::float, direction, confidence, low_confidence, drivers, is_synthetic
FROM ml.forecasts
WHERE market_id = %(gid)s AND commodity_id = %(cid)s AND target = 'PRICE' AND level = 'MARKET'
  AND issue_date = (SELECT max(issue_date) FROM ml.forecasts WHERE market_id = %(gid)s AND commodity_id = %(cid)s
                    AND target = 'PRICE' AND issue_date <= %(d)s AND issue_date > %(d)s - 3)
"""


def gather(conn: psycopg.Connection, market_id: int, commodity_id: int, issue_date: date,
           user_id: str | None = None) -> BriefData:
    with conn.cursor() as cur:
        cur.execute("SELECT name, names_i18n FROM ref.markets WHERE id=%s", (market_id,))
        mname, mi18n = cur.fetchone()
        cur.execute("SELECT name, names_i18n FROM ref.commodities WHERE id=%s", (commodity_id,))
        cname, ci18n = cur.fetchone()
        b = BriefData(issue_date, {"en": cname, **(ci18n or {})}, {"en": mname, **(mi18n or {})}, market_id)
        cur.execute(LATEST_PRICE, {"gid": market_id, "cid": commodity_id, "d": issue_date})
        rows = cur.fetchall()
        if rows:
            d0, arr, mw, ma, syn = rows[0]
            b.price_date, b.modal = d0, (mw if mw is not None else ma)
            b.arrival_qtl = arr * 10 if arr is not None else None
            b.synthetic |= bool(syn)
            if len(rows) > 1:
                prev = rows[1][2] if rows[1][2] is not None else rows[1][3]
                b.change_pct = (b.modal / prev - 1) * 100 if prev else None
        cur.execute(LATEST_FC, {"gid": market_id, "cid": commodity_id, "d": issue_date})
        for h, p10, p50, p90, direc, conf, low, drv, syn in cur.fetchall():
            b.forecasts[int(h)] = {"p10": p10, "p50": p50, "p90": p90, "direction": direc, "confidence": float(conf),
                                   "low_confidence": bool(low), "drivers": drv or []}
            b.synthetic |= bool(syn)
        if user_id:
            cur.execute("""SELECT payload FROM app.alert_events WHERE user_id=%s AND market_id=%s AND event_date=%s
                             AND (commodity_id IS NULL OR commodity_id=%s)
                           ORDER BY CASE severity WHEN 'CRITICAL' THEN 0 WHEN 'WARN' THEN 1 ELSE 2 END, id LIMIT 1""",
                        (user_id, market_id, issue_date, commodity_id))
            a = cur.fetchone()
            if a:
                b.alert = a[0]
    return b
