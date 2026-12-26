"""Market comparison: every main market's latest price for a crop, its change over the week, arrivals,
and the gap to the state median, so traders see where prices are high or low today. Public, no login."""
from __future__ import annotations

from datetime import timedelta
from statistics import median

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.db import get_conn
from app.core.timeutil import today_ist

router = APIRouter(prefix="/v1/compare", tags=["compare"])
FRESH_DAYS = 7          # a market whose newest price is older than this is left out (closed, stopped reporting)
LOW_VOLUME_T = 5        # under 5 tonnes in a week: one trader's lot can set the price; flagged, not hidden


@router.get("/{commodity}")
def compare(commodity: str, state: str = Query("MH", max_length=3), conn=Depends(get_conn)):
    today = today_ist()
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM ref.commodities WHERE code=%s", (commodity,))
        r = cur.fetchone()
        if not r:
            raise HTTPException(404, f"Unknown commodity '{commodity}'")
        cid = r[0]
        # main yard rows only (prices follow the main yard; arrivals of sub-yards are added to their main market)
        cur.execute("""
            WITH p AS (
              SELECT COALESCE(m.parent_market_id, m.id) AS gid, p.price_date, p.modal_price, p.arrival_tonnes,
                     m.parent_market_id IS NULL AS main, s.code AS src
              FROM mkt.v_prices_canonical p JOIN ref.markets m ON m.id = p.market_id
              JOIN ref.districts md ON md.id = m.district_id JOIN ref.states st ON st.id = md.state_id JOIN ref.data_sources s ON s.id = p.source_id
              WHERE p.commodity_id = %s AND st.code = %s AND p.price_date > %s AND p.modal_price > 0)
            SELECT g.id, g.name, g.names_i18n, d.name,
                   (SELECT max(price_date) FROM p WHERE p.gid = g.id AND main) AS last_date,
                   (SELECT modal_price FROM p WHERE p.gid = g.id AND main ORDER BY price_date DESC LIMIT 1) AS last_price,
                   (SELECT modal_price FROM p WHERE p.gid = g.id AND main AND price_date <= (
                        SELECT max(price_date) FROM p q WHERE q.gid = g.id AND q.main) - 6
                    ORDER BY price_date DESC LIMIT 1) AS week_ago,
                   (SELECT sum(arrival_tonnes) FROM p WHERE p.gid = g.id AND price_date > %s) AS arrivals_7d,
                   (SELECT src FROM p WHERE p.gid = g.id AND main ORDER BY price_date DESC LIMIT 1) AS source
            FROM ref.markets g LEFT JOIN ref.districts d ON d.id = g.district_id
            WHERE g.parent_market_id IS NULL AND g.id IN (SELECT gid FROM p)""",
                    (cid, state.upper(), today - timedelta(days=40), today - timedelta(days=7)))
        rows = cur.fetchall()
    fresh = [r for r in rows if r[4] and r[5] and (today - r[4]).days <= FRESH_DAYS]
    if not fresh:
        raise HTTPException(404, "No recent prices to compare")
    med = median(float(r[5]) for r in fresh)
    out = []
    for gid, name, n18, district, d, price, wk, arr, src in fresh:
        price = float(price)
        out.append({"market_id": gid, "market": name, "names": n18 or {}, "district": district,
                    "price_date": d.isoformat(), "modal_rs_qtl": round(price),
                    "change_7d_pct": round(100 * (price / float(wk) - 1), 1) if wk else None,
                    "arrivals_7d_t": round(float(arr)) if arr is not None else None,
                    "vs_median_pct": round(100 * (price / med - 1), 1), "source": src,
                    # data.gov.in reports no tonnage: unknown arrivals are not "small"
                    "low_volume": arr is not None and float(arr) < LOW_VOLUME_T})
    out.sort(key=lambda x: -x["modal_rs_qtl"])
    return {"commodity": commodity, "state": state.upper(), "as_of": today.isoformat(), "median_rs_qtl": round(med),
            "fresh_days": FRESH_DAYS, "markets": out}
