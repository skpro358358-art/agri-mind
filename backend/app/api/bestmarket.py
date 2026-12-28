"""Best market to sell in: one snapshot per crop that the app turns into a ranking for any starting market.

GET /v1/bestmarket/{commodity}
  markets: every active market with coordinates and a main-yard price in the last 7 days, with
    today: latest modal price (arrival-weighted when yards report tonnes) and its date;
    forecast: for markets with forecasts issued in the last 3 days, P10/P50/P90 for day 7, 14 and 28.
      Day 7 is the 7-day forecast. Days 14 and 28 are read between the 7- and 15-day and the 15- and 30-day
      forecasts (straight line on the log scale): the models are trained for 1, 3, 7, 15, 30, 60 and 90 days, and
      14 and 28 lie one and two days from a trained horizon. Each carries the model used ("persistence" = no change).
  costs: freight rates per tonne-km (NCAER/DPIIT 2025), road factor, the crop's storage loss and longest hold.

Left out, because a farmer cannot sell a load at those prices:
  * Tamil Nadu Uzhavar Sandhai (farmers' retail markets open only to registered local farmers);
  * small onion / shallot records (grade or variety "small", "rose onion"), a different product sold at several
    times the price of big onion.
Each market carries its average daily arrivals (tonnes) over the last 30 days, or null when it reported none.
The app uses this to keep to yards big enough to take the farmer's load.

The app adds transport from the chosen market (straight-line distance x road factor x rate) and storage loss for
the days held, and ranks markets by net Rs per quintal. Market fees, commission and loading are not included.
"""
from __future__ import annotations

import math

from fastapi import APIRouter, Depends, HTTPException

from app.api.world import FREIGHT, ROAD_FACTOR
from app.core.db import get_conn
from app.core.timeutil import today_ist
from app.varieties import grouped, type_of

router = APIRouter(prefix="/v1/bestmarket", tags=["bestmarket"])
DAYS = (7, 14, 28)
TRAINED = {7: (7, 7), 14: (7, 15), 28: (15, 30)}   # day -> the two trained horizons it is read from
PRICE_DAYS = 7
FORECAST_DAYS = 3
RETAIL_MARKET = r"uzhavar|sandhai"                       # market names left out (retail)
SMALL_ONION = r"small|samall|rose onion|shallot|sambar"  # grade / variety names left out
OUTLIER = 3.0


def between(day: int, lo: tuple[int, float], hi: tuple[int, float]) -> float:
    """Log-linear interpolation between (horizon, price) points."""
    (h0, v0), (h1, v1) = lo, hi
    if h0 == h1 or v0 <= 0 or v1 <= 0:
        return v0
    w = (day - h0) / (h1 - h0)
    return math.exp(math.log(v0) + w * (math.log(v1) - math.log(v0)))


def read_days(fc: dict[int, dict]) -> dict:
    """fc: {horizon: {p10, p50, p90, model}} -> {"7": {...}, "14": {...}, "28": {...}} where the inputs exist."""
    out = {}
    for day in DAYS:
        a, b = TRAINED[day]
        if a not in fc or b not in fc:
            continue
        row = {k: round(between(day, (a, fc[a][k]), (b, fc[b][k]))) for k in ("p10", "p50", "p90")}
        models = {fc[a]["model"], fc[b]["model"]}
        row["model"] = fc[a]["model"] if len(models) == 1 else "+".join(sorted(models))
        row["from_horizons"] = [a] if a == b else [a, b]
        out[str(day)] = row
    return out


@router.get("/{commodity}")
def snapshot(commodity: str, conn=Depends(get_conn)):
    d = today_ist()
    with conn.cursor() as cur:
        cur.execute("SELECT id, storage_loss_pct_week, max_hold_days FROM ref.commodities WHERE code=%s AND is_active",
                    (commodity,))
        r = cur.fetchone()
        if not r:
            raise HTTPException(404, "Unknown commodity")
        cid, loss, max_hold = r[0], float(r[1]), int(r[2])
        cur.execute("""
            WITH day AS (
              SELECT p.market_id, p.price_date,
                     coalesce(sum(p.modal_price*p.arrival_tonnes)/nullif(sum(p.arrival_tonnes),0), avg(p.modal_price))::float AS price,
                     bool_or(p.is_synthetic) AS syn
              FROM mkt.v_prices_canonical p LEFT JOIN ref.varieties v ON v.id = p.variety_id
              WHERE p.commodity_id=%s AND p.price_date BETWEEN %s - %s AND %s
                AND coalesce(p.grade, '') !~* %s AND coalesce(v.name, '') !~* %s
              GROUP BY 1, 2),
            arr AS (SELECT market_id, avg(t)::float AS tonnes FROM (
                      SELECT market_id, price_date, sum(arrival_tonnes) AS t FROM mkt.v_prices_canonical
                      WHERE commodity_id=%s AND price_date >= %s - 30 AND arrival_tonnes > 0 GROUP BY 1, 2) x
                    GROUP BY 1)
            SELECT DISTINCT ON (m.id) m.id, m.name, m.names_i18n, ds.name, st.code, m.latitude::float, m.longitude::float,
                   day.price, day.price_date, day.syn, arr.tonnes, st.name
            FROM day JOIN ref.markets m ON m.id = day.market_id LEFT JOIN arr ON arr.market_id = m.id
            JOIN ref.districts ds ON ds.id = m.district_id JOIN ref.states st ON st.id = ds.state_id
            WHERE m.parent_market_id IS NULL AND m.is_active AND m.latitude IS NOT NULL AND day.price > 0
              AND m.name !~* %s
            ORDER BY m.id, day.price_date DESC""", (cid, d, PRICE_DAYS, d, SMALL_ONION, SMALL_ONION, cid, d, RETAIL_MARKET))
        rows = cur.fetchall()
        cur.execute("""
            SELECT f.market_id, f.horizon_days, f.p10::float, f.p50::float, f.p90::float, f.model_name
            FROM ml.forecasts f
            JOIN (SELECT market_id, max(issue_date) AS issue FROM ml.forecasts
                  WHERE commodity_id=%s AND target='PRICE' AND level='MARKET' AND issue_date BETWEEN %s - %s AND %s
                  GROUP BY 1) last ON last.market_id = f.market_id AND last.issue = f.issue_date
            WHERE f.commodity_id=%s AND f.target='PRICE' AND f.level='MARKET' AND f.horizon_days IN (7, 15, 30)""",
                    (cid, d, FORECAST_DAYS, d, cid))
        fc: dict[int, dict[int, dict]] = {}
        for mid, h, p10, p50, p90, model in cur.fetchall():
            fc.setdefault(mid, {})[int(h)] = {"p10": p10, "p50": p50, "p90": p90, "model": model}
        cur.execute("SELECT max(issue_date) FROM ml.forecasts WHERE commodity_id=%s AND target='PRICE'", (cid,))
        issue = cur.fetchone()[0]
        by_type: dict[int, dict[str, dict]] = {}
        if grouped(commodity):      # each type's price on its latest day this week (arrival-weighted where given)
            cur.execute("""SELECT p.market_id, p.price_date, v.name, p.modal_price::float, p.arrival_tonnes::float
                           FROM mkt.v_prices_canonical p LEFT JOIN ref.varieties v ON v.id = p.variety_id
                           WHERE p.commodity_id=%s AND p.price_date BETWEEN %s - %s AND %s AND p.modal_price > 0
                           ORDER BY p.market_id, p.price_date""", (cid, d, PRICE_DAYS, d))
            acc: dict[tuple[int, str], list] = {}
            for mid, pdate, vname, modal, arr in cur.fetchall():
                key = (mid, type_of(commodity, vname))
                a = acc.get(key)
                if a is None or pdate > a[0]:
                    a = acc[key] = [pdate, 0.0, 0.0, 0.0, 0]          # date, sum p*w, sum w, sum p, n
                if pdate == a[0]:
                    a[1] += modal * (arr or 0)
                    a[2] += arr or 0
                    a[3] += modal
                    a[4] += 1
            for (mid, t), (pdate, pw, w, ps, n) in acc.items():
                by_type.setdefault(mid, {})[t] = {"price": round(pw / w if w else ps / n), "date": pdate.isoformat()}
    if not rows:
        raise HTTPException(404, "No recent prices for this crop")
    prices = sorted(r[7] for r in rows)
    median = prices[len(prices) // 2]
    left_out = [r[1] for r in rows if not (median / OUTLIER <= r[7] <= median * OUTLIER)]
    rows = [r for r in rows if median / OUTLIER <= r[7] <= median * OUTLIER]
    markets = []
    for mid, name, names, district, state, lat, lon, price, pdate, syn, tonnes, state_name in rows:
        m = {"id": mid, "name": name, "names": names or {}, "district": district, "state": state, "state_name": state_name,
             "lat": round(lat, 5), "lon": round(lon, 5), "today": {"price": round(price), "date": pdate.isoformat()},
             "arrivals_t_per_day": round(tonnes, 1) if tonnes else None, "is_synthetic": bool(syn)}
        if mid in by_type:
            m["today_by_type"] = by_type[mid]
        if mid in fc:
            f = read_days(fc[mid])
            if f:
                m["forecast"] = f
        markets.append(m)
    return {"commodity": commodity, "as_of": d.isoformat(), "forecast_issue": issue.isoformat() if issue else None,
            "days": list(DAYS), "markets": markets, "median_price": round(median), "left_out_outliers": sorted(left_out),
            "costs": {"freight_rs_per_tonne_km": {k: FREIGHT[k] for k in ("light_truck", "average", "heavy_trailer")},
                      "freight_source": FREIGHT["source"], "road_factor": ROAD_FACTOR,
                      "storage_loss_pct_week": loss, "max_hold_days": max_hold},
            "notes": {"interpolated": "Day 14 and day 28 are read between the 7-, 15- and 30-day forecasts.",
                      "not_included": "Market fees, commission, loading and unloading are not included.",
                      "distance": "Road distance is estimated as 1.3 times the straight-line distance.",
                      "types": "today_by_type: each onion type's price on its latest day this week (red, white, small,"
                               " organic, unstated = the market gave no type). Forecasts are for all types together.",
                      "left_out": "Uzhavar Sandhai (retail) markets, small onion / shallot prices, and prices more than "
                                  "3 times (or under a third of) the median of all markets are left out."}}
