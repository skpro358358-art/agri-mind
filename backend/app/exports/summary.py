"""Export-country module: where India's produce goes, how much, at what price, and what's expected next.

Data: UN Comtrade monthly exports reported by India (ext.trade_flows), one or more HS codes per commodity
(ref.commodities.hs_codes). Comtrade publishes with a lag of ~2-4 months, so the latest month shown is
always older than today; the response says which month it is.

"Top 25 importers" is computed from the data (last 12 months by value), not fixed in a list.

Monthly destination forecast (next 3 months) is deliberately simple and labelled as such:
  p50 = same month last year × median growth of the latest 3 months vs a year earlier
  p10 / p90 = same, using the 10th / 90th percentile of the last 24 monthly year-on-year ratios
Needs at least 15 months of history for that destination; otherwise no forecast is given.
"""
from __future__ import annotations

from datetime import date

import numpy as np
import psycopg

from app.core.timeutil import today_ist

METHOD = "seasonal_x_recent_growth"
MIN_MONTHS = 15


def _add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    return date(d.year + y, m + 1, 1)


# ------------------------------------------------------------------ pure functions (unit-tested)
def forecast_monthly(series: dict[date, float], horizon: int = 3) -> list[dict]:
    """series: {first-of-month: tonnes}, missing months = no trade reported. Returns [] if too short."""
    if not series:
        return []
    last = max(series)
    months = [_add_months(last, -i) for i in range(35, -1, -1)]
    q = {m: float(series.get(m, 0.0)) for m in months}
    if sum(1 for m in months if series.get(m)) < MIN_MONTHS:
        return []
    ratios = []
    for m in months[-24:]:
        prev = q.get(_add_months(m, -12), 0.0)
        if prev > 0 and q[m] > 0:
            ratios.append(q[m] / prev)
    if len(ratios) < 6:
        return []
    recent = [q[m] / q[_add_months(m, -12)] for m in months[-3:] if q[m] > 0 and q.get(_add_months(m, -12), 0) > 0]
    growth = float(np.median(recent)) if recent else float(np.median(ratios))
    lo, hi = (float(x) for x in np.percentile(ratios, [10, 90]))
    lo, hi = min(lo, growth), max(hi, growth)
    out = []
    for k in range(1, horizon + 1):
        m = _add_months(last, k)
        base = q.get(_add_months(m, -12), 0.0)
        out.append({"month": m.isoformat(), "p10_t": round(base * lo, 1), "p50_t": round(base * growth, 1),
                    "p90_t": round(base * hi, 1), "method": METHOD})
    return out


def rank_destinations(rows: list[tuple], prev: dict[str, float], top: int = 25) -> list[dict]:
    """rows: (iso3, name, qty_t, value_usd, months_with_trade, last_month). prev: iso3 -> qty_t a year earlier."""
    total_v = sum(r[3] or 0 for r in rows) or 1.0
    total_q = sum(r[2] or 0 for r in rows) or 1.0
    out = []
    for iso3, name, qty, val, n, last in sorted(rows, key=lambda r: -(r[3] or 0))[:top]:
        p = prev.get(iso3)
        out.append({
            "iso3": iso3, "name": name, "qty_t": round(qty or 0, 1), "value_usd": round(val or 0),
            "unit_value_usd_t": round(val / qty, 1) if qty else None,
            "share_value_pct": round(100 * (val or 0) / total_v, 1), "share_qty_pct": round(100 * (qty or 0) / total_q, 1),
            "change_qty_pct": round(100 * (qty / p - 1), 1) if p else None,
            "months_with_trade": n, "last_month": last.isoformat() if last else None,
        })
    return out


# ------------------------------------------------------------------ database
def _commodity(cur, code: str) -> tuple[int, list[str], dict]:
    cur.execute("SELECT id, hs_codes, names_i18n, name FROM ref.commodities WHERE code=%s AND is_active", (code,))
    r = cur.fetchone()
    if not r:
        raise LookupError(code)
    return r[0], list(r[1]), {**(r[2] or {}), "en": r[3]}


def rebuild(conn: psycopg.Connection, code: str) -> int:
    """Refresh ext.export_markets_monthly for one commodity from ext.trade_flows."""
    with conn.cursor() as cur:
        cid, hs, _ = _commodity(cur, code)
        cur.execute("DELETE FROM ext.export_markets_monthly WHERE commodity_id=%s", (cid,))
        cur.execute("""
            WITH f AS (
              SELECT period_month, partner_iso3, sum(qty_kg)/1000.0 AS qty_t, sum(value_usd) AS value_usd
              FROM ext.trade_flows WHERE reporter_iso3='IND' AND flow='EXPORT' AND hs_code = ANY(%(hs)s)
              GROUP BY 1, 2),
            w AS (  -- India's total: the 'World' row if reported, else the sum of partners
              SELECT period_month, coalesce(max(qty_t) FILTER (WHERE partner_iso3='WLD'),
                                            sum(qty_t) FILTER (WHERE partner_iso3<>'WLD')) AS world_t
              FROM f GROUP BY 1)
            INSERT INTO ext.export_markets_monthly (commodity_id, partner_iso3, period_month, qty_t, value_usd,
                                                    unit_value_usd_t, share_pct)
            SELECT %(cid)s, f.partner_iso3, f.period_month, f.qty_t, f.value_usd,
                   f.value_usd / nullif(f.qty_t, 0), 100 * f.qty_t / nullif(w.world_t, 0)
            FROM f JOIN w USING (period_month) WHERE f.partner_iso3 <> 'WLD'""", {"hs": hs, "cid": cid})
        n = cur.rowcount
    conn.commit()
    return n


def _india_policy(cur, cid: int, on: date) -> list[dict]:
    cur.execute("""SELECT event_type, effective_from, effective_to, value::float, unit FROM ext.policy_events
                   WHERE commodity_id=%s AND country_iso3='IND' AND is_reviewed AND effective_from <= %s
                     AND (effective_to IS NULL OR effective_to >= %s)
                     AND event_type IN ('EXPORT_BAN','EXPORT_DUTY','MEP')
                   ORDER BY effective_from DESC""", (cid, on, on))
    seen, out = set(), []
    for t, f, to, v, u in cur.fetchall():      # latest of each type only
        if t not in seen:
            seen.add(t)
            out.append({"type": t, "from": f.isoformat(), "to": to.isoformat() if to else None, "value": v, "unit": u})
    return out


def _rules(cur, cid: int, iso3: str | None, on: date) -> list[dict]:
    cur.execute("""SELECT partner_iso3, rule_type, effective_from, effective_to, value, description, source_url
                   FROM ext.importer_rules WHERE commodity_id=%s AND is_reviewed AND (%s::text IS NULL OR partner_iso3=%s)
                     AND effective_from <= %s AND (effective_to IS NULL OR effective_to >= %s)""",
                (cid, iso3, iso3, on, on))
    return [{"iso3": p, "type": t, "from": f.isoformat(), "to": to.isoformat() if to else None, "value": v,
             "description": d, "source_url": s} for p, t, f, to, v, d, s in cur.fetchall()]


def _domestic(cur, cid: int, on: date) -> dict | None:
    cur.execute("""SELECT (sum(modal_price*arrival_tonnes)/nullif(sum(arrival_tonnes),0))::float, max(price_date),
                          count(DISTINCT market_id), bool_or(is_synthetic)
                   FROM mkt.v_prices_canonical WHERE commodity_id=%s AND price_date BETWEEN %s - 7 AND %s""",
                (cid, on, on))
    p, d, n, syn = cur.fetchone()
    return {"modal_rs_qtl": round(p), "to": d.isoformat(), "markets": n, "is_synthetic": bool(syn)} if p else None


def destinations(conn: psycopg.Connection, code: str, months: int = 12, top: int = 25, today: date | None = None,
                 fx: tuple[float, str] | None = None) -> dict:
    today = today or today_ist()
    with conn.cursor() as cur:
        cid, hs, names = _commodity(cur, code)
        cur.execute("SELECT max(period_month) FROM ext.export_markets_monthly WHERE commodity_id=%s", (cid,))
        last = cur.fetchone()[0]
        base = {"commodity": code, "names": names, "hs_codes": hs, "source": "UN Comtrade (India's reported exports)",
                "india_policy": _india_policy(cur, cid, today), "domestic_7d": _domestic(cur, cid, today)}
        if not last:
            return {**base, "period": None, "destinations": [], "note": "No trade data loaded yet"}
        start = _add_months(last, -(months - 1))
        q = """SELECT e.partner_iso3, c.name, sum(e.qty_t), sum(e.value_usd), count(*), max(e.period_month)
               FROM ext.export_markets_monthly e JOIN ref.countries c ON c.iso3=e.partner_iso3
               WHERE e.commodity_id=%s AND e.period_month BETWEEN %s AND %s AND coalesce(e.qty_t,0) > 0
               GROUP BY 1, 2"""
        cur.execute(q, (cid, start, last))
        rows = cur.fetchall()
        cur.execute(q, (cid, _add_months(start, -12), _add_months(last, -12)))
        prev = {r[0]: float(r[2] or 0) for r in cur.fetchall()}
        ranked = rank_destinations([(a, b, float(c or 0), float(d or 0), e, f) for a, b, c, d, e, f in rows], prev, top)
        rules = _rules(cur, cid, None, today)
    for r in ranked:
        r["rules"] = [x for x in rules if x["iso3"] == r["iso3"]]
        if fx and r["unit_value_usd_t"]:
            r["unit_value_rs_qtl"] = round(r["unit_value_usd_t"] * fx[0] / 10)
    return {**base, "period": {"from": start.isoformat(), "to": last.isoformat(), "months": months},
            "fx": {"usd_inr": fx[0], "date": fx[1]} if fx else None,
            "totals": {"qty_t": round(sum(float(r[2] or 0) for r in rows), 1),
                       "value_usd": round(sum(float(r[3] or 0) for r in rows)), "n_countries": len(rows)},
            "destinations": ranked}


def country(conn: psycopg.Connection, code: str, iso3: str, today: date | None = None) -> dict:
    today = today or today_ist()
    with conn.cursor() as cur:
        cid, _, names = _commodity(cur, code)
        cur.execute("SELECT name FROM ref.countries WHERE iso3=%s", (iso3,))
        c = cur.fetchone()
        if not c:
            raise LookupError(iso3)
        cur.execute("""SELECT period_month, qty_t, value_usd, unit_value_usd_t, share_pct FROM ext.export_markets_monthly
                       WHERE commodity_id=%s AND partner_iso3=%s ORDER BY period_month DESC LIMIT 60""", (cid, iso3))
        rows = sorted(cur.fetchall())
        rules = _rules(cur, cid, iso3, today)
    series = {m: float(q or 0) for m, q, *_ in rows}
    return {"commodity": code, "names": names, "iso3": iso3, "country": c[0],
            "monthly": [{"month": m.isoformat(), "qty_t": round(float(q or 0), 1), "value_usd": round(float(v or 0)),
                         "unit_value_usd_t": round(float(u), 1) if u else None, "share_pct": round(float(s), 1) if s else None}
                        for m, q, v, u, s in rows],
            "forecast": forecast_monthly(series), "forecast_method": METHOD, "rules": rules}
