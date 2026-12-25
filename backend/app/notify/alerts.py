"""Alert rules, evaluated once a day (after the evening price load and the morning forecast build).

User rules (app.alert_rules): PRICE_ABOVE, PRICE_BELOW, PCT_CHANGE (threshold in %).
System rules for every subscriber of the market/commodity:
  ARRIVAL_SURGE  latest arrivals >= 1.5 × the 28-day daily average
  WEATHER        forecast issued today: heavy rain (>= 64.5 mm in a day, IMD "heavy") or heat (>= 40 °C)
                 in the market's catchment within 7 days
  POLICY         a REVIEWED policy event that took effect (or was added) yesterday or today
Each (user, market, crop, rule, day) fires at most once (unique index in app.alert_events); weather alerts have no crop.
"""
from __future__ import annotations

from datetime import date, timedelta

import psycopg
from psycopg.types.json import Jsonb

from app.core.lang import fill, pick

SURGE_X = 1.5
HEAVY_RAIN_MM = 64.5
HEAT_C = 40.0

TEXT = {
    "PRICE_ABOVE": {"en": "Price ₹{p:,.0f} crossed your alert ₹{t:,.0f}", "hi": "भाव ₹{p:,.0f} आपकी सीमा ₹{t:,.0f} से ऊपर",
                    "mr": "दर ₹{p:,.0f} तुमच्या मर्यादा ₹{t:,.0f} च्या वर"},
    "PRICE_BELOW": {"en": "Price ₹{p:,.0f} fell below your alert ₹{t:,.0f}", "hi": "भाव ₹{p:,.0f} आपकी सीमा ₹{t:,.0f} से नीचे",
                    "mr": "दर ₹{p:,.0f} तुमच्या मर्यादा ₹{t:,.0f} च्या खाली"},
    "PCT_CHANGE": {"en": "Price moved {c:+.0f}% since the last report", "hi": "पिछली रिपोर्ट से भाव {c:+.0f}% बदला",
                   "mr": "मागील अहवालापासून दर {c:+.0f}% बदलला"},
    "ARRIVAL_SURGE": {"en": "Arrivals {x:.1f}× the 4-week average", "hi": "आवक 4 हफ्ते के औसत की {x:.1f} गुना",
                      "mr": "आवक 4 आठवड्यांच्या सरासरीच्या {x:.1f} पट"},
    "HEAVY_RAIN": {"en": "Heavy rain forecast in growing areas ({mm:.0f} mm, next 7 days)",
                   "hi": "उत्पादन क्षेत्र में भारी बारिश का अनुमान ({mm:.0f} मिमी, अगले 7 दिन)",
                   "mr": "उत्पादन भागात मुसळधार पावसाचा अंदाज ({mm:.0f} मिमी, पुढील 7 दिवस)"},
    "HEAT": {"en": "Heatwave forecast in growing areas (up to {t:.0f}°C)", "hi": "उत्पादन क्षेत्र में लू का अनुमान ({t:.0f}°C तक)",
             "mr": "उत्पादन भागात उष्णतेच्या लाटेचा अंदाज ({t:.0f}°C पर्यंत)"},
}
POLICY_TEXT = {
    "EXPORT_DUTY": {"en": "{crop} export duty now {v:.0f}%", "hi": "{crop} निर्यात शुल्क अब {v:.0f}%", "mr": "{crop} निर्यात शुल्क आता {v:.0f}%"},
    "EXPORT_BAN": {"en": "{crop} export ban announced", "hi": "{crop} निर्यात पर प्रतिबंध", "mr": "{crop} निर्यात बंदी जाहीर"},
    "EXPORT_BAN_LIFTED": {"en": "{crop} export ban lifted", "hi": "{crop} निर्यात प्रतिबंध हटा", "mr": "{crop} निर्यात बंदी उठवली"},
    "MEP": {"en": "{crop} minimum export price: ${v:.0f}/t", "hi": "{crop} न्यूनतम निर्यात मूल्य: ${v:.0f}/टन",
            "mr": "{crop} किमान निर्यात मूल्य: ${v:.0f}/टन"},
    "BUFFER_RELEASE": {"en": "Govt releasing {crop_l} from buffer stock", "hi": "सरकार बफर स्टॉक से {crop} जारी कर रही है",
                       "mr": "सरकार बफर साठ्यातील {crop} बाजारात आणत आहे"},
    "BUFFER_PROCUREMENT": {"en": "Govt buying {crop_l} for buffer stock", "hi": "सरकार बफर स्टॉक के लिए {crop} खरीद रही है",
                           "mr": "सरकार बफर साठ्यासाठी {crop} खरेदी करत आहे"},
}
fill(TEXT, "alerts.TEXT")
fill(POLICY_TEXT, "alerts.POLICY_TEXT")
SEVERITY = {"PRICE_ABOVE": "WARN", "PRICE_BELOW": "WARN", "PCT_CHANGE": "WARN", "ARRIVAL_SURGE": "INFO",
            "HEAVY_RAIN": "WARN", "HEAT": "WARN", "POLICY": "CRITICAL"}


def _text(kind: str, **kw) -> dict:
    return {lang: t.format(**kw) for lang, t in TEXT[kind].items()}


def _group_daily(cur, gid: int, cid: int, d: date) -> list[tuple]:
    cur.execute("""SELECT p.price_date, sum(p.arrival_tonnes)::float,
                          coalesce(sum(p.modal_price*p.arrival_tonnes)/nullif(sum(p.arrival_tonnes),0), avg(p.modal_price))::float
                   FROM mkt.v_prices_canonical p
                   WHERE p.market_id IN (SELECT id FROM ref.markets WHERE id=%s OR parent_market_id=%s)
                     AND p.commodity_id=%s AND p.price_date <= %s AND p.price_date > %s - 29
                   GROUP BY 1 ORDER BY 1 DESC""", (gid, gid, cid, d, d))
    return cur.fetchall()


def evaluate(conn: psycopg.Connection, d: date) -> int:
    """Compute today's alerts and store new ones. Returns the number of new alert_events."""
    new = 0
    with conn.cursor() as cur:
        cur.execute("""SELECT DISTINCT s.user_id, s.market_id, s.commodity_id FROM app.subscriptions s""")
        subs = cur.fetchall()
        markets = {(m, c) for _, m, c in subs}
        stats, weather = {}, {}
        for m, c in markets:
            rows = _group_daily(cur, m, c, d)
            if rows and rows[0][0] >= d - timedelta(days=2):          # only fresh reports trigger price alerts
                latest = rows[0]
                prev = rows[1] if len(rows) > 1 else None
                arrs = [r[1] for r in rows[1:] if r[1] is not None]
                stats[(m, c)] = {"modal": latest[2], "prev": prev[2] if prev else None, "arr": latest[1],
                                 "arr_avg": sum(arrs) / len(arrs) if len(arrs) >= 10 else None}
            cur.execute("""SELECT w.obs_date, sum(w.rain_mm*mc.weight)/sum(mc.weight), max(w.tmax_c)
                           FROM ext.weather_daily w JOIN ext.market_catchments mc ON mc.point_id=w.point_id
                           WHERE mc.market_id=%s AND w.is_forecast AND w.issued_on=%s
                             AND w.obs_date > %s AND w.obs_date <= %s + 7 GROUP BY 1""", (m, d, d, d))
            wx = cur.fetchall()
            if wx:
                weather[m] = {"rain_max": max(r[1] or 0 for r in wx), "tmax": max(r[2] or 0 for r in wx)}
        cur.execute("SELECT id, name, names_i18n FROM ref.commodities")
        crops = {i: {**(n18 or {}), "en": n} for i, n, n18 in cur.fetchall()}
        cur.execute("""SELECT id, event_type, value::float, commodity_id FROM ext.policy_events
                       WHERE is_reviewed AND country_iso3='IND'
                         AND (effective_from BETWEEN %s - 1 AND %s OR created_at::date BETWEEN %s - 1 AND %s)""", (d, d, d, d))
        policies = cur.fetchall()
        cur.execute("SELECT id, user_id, market_id, commodity_id, rule_type, threshold::float FROM app.alert_rules WHERE is_active")
        rules = cur.fetchall()

        events: list[tuple] = []
        for rid, uid, m, c, rtype, thr in rules:
            s = stats.get((m, c))
            if not s or s["modal"] is None or thr is None:
                continue
            if rtype == "PRICE_ABOVE" and s["modal"] >= thr:
                events.append((uid, m, c, f"PRICE_ABOVE:{rid}", "PRICE_ABOVE", _text("PRICE_ABOVE", p=s["modal"], t=thr)))
            elif rtype == "PRICE_BELOW" and s["modal"] <= thr:
                events.append((uid, m, c, f"PRICE_BELOW:{rid}", "PRICE_BELOW", _text("PRICE_BELOW", p=s["modal"], t=thr)))
            elif rtype == "PCT_CHANGE" and s["prev"]:
                chg = (s["modal"] / s["prev"] - 1) * 100
                if abs(chg) >= thr:
                    events.append((uid, m, c, f"PCT_CHANGE:{rid}", "PCT_CHANGE", _text("PCT_CHANGE", c=chg)))
        for uid, m, c in subs:
            s = stats.get((m, c))
            if s and s["arr"] and s["arr_avg"] and s["arr"] >= SURGE_X * s["arr_avg"]:
                events.append((uid, m, c, "ARRIVAL_SURGE", "ARRIVAL_SURGE", _text("ARRIVAL_SURGE", x=s["arr"] / s["arr_avg"])))
            w = weather.get(m)
            if w and w["rain_max"] >= HEAVY_RAIN_MM:
                events.append((uid, m, None, "WEATHER:HEAVY_RAIN", "HEAVY_RAIN", _text("HEAVY_RAIN", mm=w["rain_max"])))
            if w and w["tmax"] >= HEAT_C:
                events.append((uid, m, None, "WEATHER:HEAT", "HEAT", _text("HEAT", t=w["tmax"])))
            for pid, etype, val, pc in policies:
                if pc == c and etype in POLICY_TEXT:
                    cn = crops.get(pc, {"en": "Onion"})
                    txt = {lang: t.format(v=val or 0, crop=pick(cn, lang), crop_l=pick(cn, "en").lower())
                           for lang, t in POLICY_TEXT[etype].items()}
                    events.append((uid, m, c, f"POLICY:{pid}", "POLICY", txt))
        for uid, m, cid, key, kind, txt in events:
            cur.execute("""INSERT INTO app.alert_events (user_id, market_id, commodity_id, rule_key, event_date, severity, payload)
                           VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id""",
                        (uid, m, cid, key, d, SEVERITY[kind], Jsonb({"kind": kind, "text": txt, "severity": SEVERITY[kind]})))
            new += cur.fetchone() is not None
    conn.commit()
    return new
