"""Read-only market data: commodities, markets, price/arrival history, forecasts. No login needed."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.db import get_conn
from app.core.lang import fill
from app.core.timeutil import today_ist
from app.varieties import TYPES, grouped, note_of, type_of

router = APIRouter(prefix="/v1", tags=["market data"])
DISCLAIMER = {"en": "Forecasts are probabilistic estimates, not guaranteed prices. Not financial advice.",
              "hi": "अनुमान संभावना पर आधारित हैं, गारंटीड भाव नहीं। यह वित्तीय सलाह नहीं है।",
              "mr": "अंदाज शक्यतेवर आधारित आहेत, हमीभाव नाही. हा आर्थिक सल्ला नाही."}
fill(DISCLAIMER, "public.DISCLAIMER")
RANGES = {"1M": (31, "day"), "1Y": (366, "week"), "10Y": (3653, "month")}


def _commodity_id(cur, code: str) -> int:
    cur.execute("SELECT id FROM ref.commodities WHERE code=%s AND is_active", (code,))
    r = cur.fetchone()
    if not r:
        raise HTTPException(404, f"Unknown or inactive commodity '{code}'")
    return r[0]


@router.get("/commodities")
def commodities(conn=Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("""SELECT code, name, names_i18n, category, storage_loss_pct_week, max_hold_days
                       FROM ref.commodities WHERE is_active ORDER BY sort_order""")
        return [{"code": c, "name": n, "names": i or {}, "category": k, "storage_loss_pct_week": float(sl),
                 "max_hold_days": mh} for c, n, i, k, sl, mh in cur.fetchall()]


@router.get("/markets")
def markets(q: str | None = None, state: str | None = None, tier: int | None = Query(None, ge=1, le=3),
            with_data: bool = False, limit: int = Query(50, le=3000), conn=Depends(get_conn)):
    """Main APMCs only (sub-yards roll up into their parent). Search matches English or Marathi names."""
    sql = """SELECT m.id, m.name, m.names_i18n, m.priority_tier, d.name, s.code,
                    (SELECT count(*) FROM ref.markets c WHERE c.parent_market_id = m.id), m.latitude, m.longitude
             FROM ref.markets m JOIN ref.districts d ON d.id = m.district_id JOIN ref.states s ON s.id = d.state_id
             WHERE m.is_active AND m.parent_market_id IS NULL"""
    args: list = []
    if q:
        sql += " AND (m.name ILIKE %s OR m.names_i18n->>'mr' ILIKE %s)"
        args += [f"%{q}%", f"%{q}%"]
    if state:
        sql += " AND s.code = %s"
        args.append(state.upper())
    if tier:
        sql += " AND m.priority_tier <= %s"
        args.append(tier)
    if with_data:      # only yards (or their sub-yards) that reported a price in the last ~13 months
        sql += """ AND EXISTS (SELECT 1 FROM mkt.market_prices p JOIN ref.markets y ON y.id = p.market_id
                               WHERE (y.id = m.id OR y.parent_market_id = m.id) AND p.price_date >= current_date - 400)"""
    sql += " ORDER BY m.priority_tier, m.name LIMIT %s"
    args.append(limit)
    with conn.cursor() as cur:
        cur.execute(sql, args)
        return [{"id": i, "name": n, "names": nm or {}, "tier": t, "district": d, "state": s, "sub_yards": k,
                 "lat": float(la) if la is not None else None, "lon": float(lo) if lo is not None else None}
                for i, n, nm, t, d, s, k, la, lo in cur.fetchall()]


@router.get("/markets/{market_id}/prices")
def prices(market_id: int, commodity: str = "onion", range: str = Query("1M", pattern="^(1M|1Y|10Y)$"),
           end: date | None = None, conn=Depends(get_conn)):
    days, bucket = RANGES[range]
    end = end or today_ist()
    with conn.cursor() as cur:
        cid = _commodity_id(cur, commodity)
        cur.execute("SELECT name, names_i18n FROM ref.markets WHERE id=%s AND parent_market_id IS NULL", (market_id,))
        m = cur.fetchone()
        if not m:
            raise HTTPException(404, "Market not found (use the main APMC id)")
        cur.execute(f"""
            WITH daily AS (
              SELECT p.price_date,
                     sum(p.arrival_tonnes) AS arr_t,           -- arrivals: main yard + sub-yards
                     -- price: MAIN YARD only, as in the forecasts (features.build.group_daily). A sub-yard-only day
                     -- has no price (shown as a gap), not the sub-yard's price under the market's name.
                     coalesce(sum(p.modal_price*p.arrival_tonnes) FILTER (WHERE p.market_id = %(gid)s)
                                / nullif(sum(p.arrival_tonnes) FILTER (WHERE p.market_id = %(gid)s), 0),
                              avg(p.modal_price) FILTER (WHERE p.market_id = %(gid)s)) AS modal,
                     min(p.min_price) FILTER (WHERE p.market_id = %(gid)s) AS mn,
                     max(p.max_price) FILTER (WHERE p.market_id = %(gid)s) AS mx,
                     bool_or(p.market_id = %(gid)s) AS main, bool_or(p.is_synthetic) AS syn
              FROM mkt.v_prices_canonical p
              WHERE p.market_id IN (SELECT id FROM ref.markets WHERE id=%(gid)s OR parent_market_id=%(gid)s)
                AND p.commodity_id=%(cid)s AND p.price_date BETWEEN %(end)s - %(days)s AND %(end)s
              GROUP BY p.price_date)
            SELECT date_trunc('{bucket}', price_date)::date, avg(modal)::float, min(mn)::float, max(mx)::float,
                   (sum(arr_t)*10)::float, bool_and(main), bool_or(syn), count(*)
            FROM daily GROUP BY 1 ORDER BY 1""", {"gid": market_id, "cid": cid, "end": end, "days": days})
        rows = cur.fetchall()
    return {"market": {"id": market_id, "name": m[0], "names": m[1] or {}}, "commodity": commodity,
            "range": range, "bucket": bucket, "unit": {"price": "Rs/qtl", "arrival": "qtl"},
            "is_synthetic": any(r[6] for r in rows),
            "points": [{"date": r[0].isoformat(), "modal": round(r[1]) if r[1] else None,
                        "min": r[2], "max": r[3], "arrival_qtl": round(r[4]) if r[4] is not None else None,
                        "main_yard_reported": r[5], "days": r[7]} for r in rows]}


VARIETY_DAYS = 30


@router.get("/markets/{market_id}/varieties")
def varieties(market_id: int, commodity: str = "onion", end: date | None = None, conn=Depends(get_conn)):
    """Price by type and variety at one market (main yard), as the market reported it: for each variety and grade,
    its latest day in the last 30 days. For onion, each variety is put in a type (red, white, small onion, organic,
    not stated: app/varieties.py), and each type gets one price for its latest day (weighted by arrivals where given).
    The market's headline price elsewhere in the app is all types except small onion together."""
    end = end or today_ist()
    with conn.cursor() as cur:
        cid = _commodity_id(cur, commodity)
        cur.execute("SELECT name, names_i18n FROM ref.markets WHERE id=%s AND parent_market_id IS NULL", (market_id,))
        m = cur.fetchone()
        if not m:
            raise HTTPException(404, "Market not found (use the main APMC id)")
        cur.execute("""
            SELECT DISTINCT ON (coalesce(v.name, ''), coalesce(p.grade, ''))
                   v.name, p.grade, p.price_date, p.min_price::float, p.modal_price::float, p.max_price::float,
                   p.arrival_tonnes::float, s.code, p.is_synthetic
            FROM mkt.v_prices_canonical p LEFT JOIN ref.varieties v ON v.id = p.variety_id
            JOIN ref.data_sources s ON s.id = p.source_id
            WHERE p.market_id=%s AND p.commodity_id=%s AND p.price_date BETWEEN %s - %s AND %s AND p.modal_price > 0
            ORDER BY coalesce(v.name, ''), coalesce(p.grade, ''), p.price_date DESC""",
                    (market_id, cid, end, VARIETY_DAYS, end))
        rows = cur.fetchall()
    if not rows:
        raise HTTPException(404, "No prices in the last 30 days")
    items = [{"variety": v or "", "grade": g or "", "type": type_of(commodity, v), "note": note_of(commodity, v),
              "date": d.isoformat(), "min": mn, "modal": round(md), "max": mx,
              "arrival_qtl": round(a * 10) if a is not None else None, "source": src, "is_synthetic": syn}
             for v, g, d, mn, md, mx, a, src, syn in rows]
    types = []
    if grouped(commodity):
        for t in TYPES:
            its = [i for i in items if i["type"] == t]
            if not its:
                continue
            last = max(i["date"] for i in its)
            day = [i for i in its if i["date"] == last]
            w = sum(i["arrival_qtl"] or 0 for i in day)
            price = (sum(i["modal"] * (i["arrival_qtl"] or 0) for i in day) / w) if w else sum(i["modal"] for i in day) / len(day)
            types.append({"type": t, "date": last, "modal": round(price), "rows": len(its),
                          "min": min((i["min"] for i in day if i["min"] is not None), default=None),
                          "max": max((i["max"] for i in day if i["max"] is not None), default=None)})
    items.sort(key=lambda i: (TYPES.index(i["type"]) if i["type"] in TYPES else 9, -i["modal"]))
    return {"market": {"id": market_id, "name": m[0], "names": m[1] or {}}, "commodity": commodity,
            "unit": {"price": "Rs/qtl", "arrival": "qtl"}, "days": VARIETY_DAYS, "grouped": grouped(commodity),
            "types": types, "varieties": items, "is_synthetic": any(i["is_synthetic"] for i in items)}


@router.get("/districts")
def districts(state: str = "MH", conn=Depends(get_conn)):
    """For the sign-up profile: districts of a state (names as stored in ref.districts)."""
    with conn.cursor() as cur:
        cur.execute("""SELECT d.name FROM ref.districts d JOIN ref.states s ON s.id=d.state_id
                       WHERE s.code=%s ORDER BY d.name""", (state.upper(),))
        names = [r[0] for r in cur.fetchall()]
    if not names:
        raise HTTPException(404, "Unknown state")
    return {"state": state.upper(), "districts": names}


@router.get("/states")
def states(conn=Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("""SELECT s.code, s.name,
                         (SELECT count(DISTINCT COALESCE(m.parent_market_id, m.id)) FROM mkt.market_prices p
                            JOIN ref.markets m ON m.id = p.market_id JOIN ref.districts d ON d.id = m.district_id
                           WHERE d.state_id = s.id AND p.price_date >= current_date - 400)
                       FROM ref.states s WHERE EXISTS (SELECT 1 FROM ref.districts d WHERE d.state_id=s.id)
                       ORDER BY s.name""")
        return [{"code": c, "name": n, "markets": k} for c, n, k in cur.fetchall()]


MAX_FORECAST_AGE_DAYS = 3      # same window the morning brief uses
BIG_MOVE = 0.20                # same threshold as the accuracy page (app.ml.accuracy_detail)
REPORTS = Path(__file__).resolve().parents[3] / "reports"


def trust(commodity: str, market_id: int, horizon: int, p50: float, base: float | None,
          reports: Path | None = None) -> dict | None:
    """How far a price forecast can be trusted, from the weekly backtest of this market and horizon: average error of
    what is served here, the same for "no change", and how often the range held the actual price."""
    d = _detail(commodity, reports or REPORTS)
    r = (d or {}).get("by_market", {}).get(str(market_id), {}).get(str(horizon))
    big = bool(base and base > 0 and abs(p50 / base - 1) >= BIG_MOVE)
    if not r:
        return {"measured": False, "big_move": big}
    w, wn = r.get("WAPE_served", r.get("WAPE")), r.get("WAPE_no_change")
    served = r.get("served", "model")
    hz = next((x for x in d.get("by_horizon", []) if x.get("horizon") == horizon), {})
    # the range figure is out-of-time and for all markets together; a per-market figure on the dates the range
    # margin was fitted to would overstate it
    held = (hz.get("range_held_latest") or {}).get(served)
    return {"measured": True, "served": served, "error_pct": w, "error_no_change_pct": wn,
            "range_held_pct": held, "backtest_rows": r.get("n"),
            "weak": bool(w is not None and wn is not None and r.get("served", "model") == "model" and w > wn),
            "big_move": big}


_DETAIL: dict = {}


def _detail(commodity: str, reports: Path) -> dict | None:
    import json
    p = reports / f"accuracy_detail_real_{commodity}.json"
    if not p.exists():
        return None
    key = (str(p), p.stat().st_mtime)
    if key not in _DETAIL:
        _DETAIL.clear()
        _DETAIL[key] = json.loads(p.read_text())
    return _DETAIL[key]


@router.get("/markets/{market_id}/forecast")
def forecast(market_id: int, commodity: str = "onion", lang: str = "en", conn=Depends(get_conn)):
    lang = lang if lang in DISCLAIMER else "en"
    with conn.cursor() as cur:
        cid = _commodity_id(cur, commodity)
        cur.execute("""SELECT issue_date, target_date, horizon_days, target, p10::float, p50::float, p90::float,
                              direction, confidence, low_confidence, drivers, summary, model_name, is_synthetic,
                              prob_up, prob_down, base_value::float
                       FROM ml.forecasts WHERE market_id=%s AND commodity_id=%s AND level='MARKET'
                         AND issue_date = (SELECT max(issue_date) FROM ml.forecasts WHERE market_id=%s AND commodity_id=%s)
                         AND issue_date > %s - %s
                       ORDER BY target, horizon_days""", (market_id, cid, market_id, cid, today_ist(), MAX_FORECAST_AGE_DAYS))
        rows = cur.fetchall()
    if not rows:     # none, or the newest is stale (market stopped reporting / forecasting job down)
        raise HTTPException(404, "No current forecast for this market")
    out = {"issue_date": rows[0][0].isoformat(), "market_id": market_id, "commodity": commodity,
           "is_synthetic": any(r[13] for r in rows), "disclaimer": DISCLAIMER[lang], "price": [], "arrival": []}
    for r in rows:
        item = {"horizon_days": r[2], "target_date": r[1].isoformat(), "p10": round(r[4]), "p50": round(r[5]),
                "p90": round(r[6]), "direction": r[7], "confidence": round(float(r[8]), 2), "low_confidence": r[9],
                "drivers": r[10] or [], "model": r[12],
                "prob_up": round(float(r[14]), 2) if r[14] is not None else None,
                "prob_down": round(float(r[15]), 2) if r[15] is not None else None}
        if r[3] == "PRICE":
            item["summary"] = (r[11] or {}).get(lang)
            item["trust"] = trust(commodity, market_id, r[2], r[5], r[16])
        out[r[3].lower()].append(item)
    return out
