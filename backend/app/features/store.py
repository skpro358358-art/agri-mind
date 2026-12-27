"""DB I/O for the feature store: read inputs, build features, write ml.features_daily (JSONB)."""
from __future__ import annotations

import math
from datetime import date
from pathlib import Path

import pandas as pd
import psycopg
from psycopg.types.json import Jsonb

from app.features.build import FEATURE_SET, build


def _df(conn, sql: str, params=()) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        cols = [c.name for c in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=cols)


def load_inputs(conn: psycopg.Connection, commodity: str, start: date, end: date) -> dict:
    lookback = pd.Timestamp(start) - pd.Timedelta(days=400)   # room for 28-day windows and yoy
    prices = _df(conn, """
        SELECT p.price_date, p.market_id, COALESCE(m.parent_market_id, m.id) AS group_id,
               p.arrival_tonnes::float, p.modal_price::float, p.min_price::float, p.max_price::float
        FROM mkt.v_prices_canonical p JOIN ref.markets m ON m.id = p.market_id
        JOIN ref.commodities c ON c.id = p.commodity_id
        WHERE c.code = %s AND p.price_date BETWEEN %s AND %s""", (commodity, lookback.date(), end))
    events = _df(conn, """SELECT e.event_type, e.effective_from, e.effective_to, e.value::float, e.unit, e.is_reviewed
                          FROM ext.policy_events e JOIN ref.commodities c ON c.id = e.commodity_id
                          WHERE c.code = %s AND e.country_iso3 = 'IND'""", (commodity,))
    weather = _df(conn, """SELECT wp.name AS point, w.obs_date, w.rain_mm, w.tmax_c, w.tmin_c, w.rh_mean
                           FROM ext.weather_daily w JOIN ext.weather_points wp ON wp.id = w.point_id
                           WHERE NOT w.is_forecast AND w.obs_date BETWEEN %s AND %s""", (lookback.date(), end))
    fc = _df(conn, """SELECT wp.name AS point, w.obs_date, w.issued_on, w.rain_mm, w.tmax_c
                      FROM ext.weather_daily w JOIN ext.weather_points wp ON wp.id = w.point_id
                      WHERE w.is_forecast AND w.issued_on BETWEEN %s AND %s""", (start, end))
    catch = _df(conn, """SELECT COALESCE(m.parent_market_id, m.id) AS group_id, wp.name, mc.weight
                         FROM ext.market_catchments mc JOIN ref.markets m ON m.id = mc.market_id
                         JOIN ext.weather_points wp ON wp.id = mc.point_id""")
    trade = _df(conn, """SELECT period_month, qty_kg::float, value_usd::float FROM ext.trade_flows
                         WHERE reporter_iso3='IND' AND partner_iso3='WLD' AND flow='EXPORT' AND hs_code='070310'""")
    buffer = None
    if commodity == "onion":          # the PSF buffer is onion only
        buffer = _df(conn, """SELECT season, as_of, quantity_t::float FROM ext.gov_procurement
                              WHERE event = 'PROCUREMENT' AND status = 'actual' AND quantity_t IS NOT NULL""")
    accounts = None
    if commodity == "onion":
        q = ("SELECT season, agency, event, status, quantity_t::float, as_of, COALESCE(seed_key, source_url) AS key FROM ")
        accounts = (_df(conn, q + "ext.gov_procurement"), _df(conn, q + "ext.gov_stock_movements"))
    production = None
    hp = Path(__file__).resolve().parents[3] / "data" / "seed" / "hort_estimates.csv"
    if hp.exists():
        h = pd.read_csv(hp, dtype=str)
        production = h[(h["crop"] == commodity) & (h["geo"] == "IN") & h["production_lakh_t"].notna()].copy()
    catchments: dict[int, dict[str, float]] = {}
    for _, r in catch.iterrows():
        catchments.setdefault(int(r["group_id"]), {})[r["name"]] = float(r["weight"])
    for c in ("rain_mm", "tmax_c", "tmin_c", "rh_mean"):
        if c in weather:
            weather[c] = weather[c].astype(float)
        if c in fc:
            fc[c] = fc[c].astype(float)
    return {"prices": prices, "events": events, "weather_obs": weather, "weather_fc": fc, "catchments": catchments, "trade": trade,
            "buffer": buffer, "production": production, "buffer_accounts": accounts}


def _clean(v):
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else round(f, 6)


def build_and_store(conn: psycopg.Connection, commodity: str, start: date, end: date) -> dict:
    inp = load_inputs(conn, commodity, start, end)
    if inp["prices"].empty:
        return {"rows": 0, "features": 0}
    feats = build(end=end, **inp)
    feats = feats[feats["feature_date"] >= pd.Timestamp(start)]
    cols = [c for c in feats.columns if c not in ("group_id", "feature_date")]
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM ref.commodities WHERE code=%s", (commodity,))
        cid = cur.fetchone()[0]
        rows = [(r.feature_date.date(), int(r.group_id), cid, FEATURE_SET,
                 Jsonb({c: _clean(getattr(r, c)) for c in cols})) for r in feats.itertuples(index=False)]
        cur.executemany("""INSERT INTO ml.features_daily (feature_date, market_id, commodity_id, feature_set, features)
                           VALUES (%s,%s,%s,%s,%s) ON CONFLICT (market_id, commodity_id, feature_set, feature_date)
                           DO UPDATE SET features = EXCLUDED.features""", rows)
        cur.execute("""INSERT INTO ml.feature_runs (feature_set, commodity_id, date_from, date_to, rows_written, n_features)
                       VALUES (%s,%s,%s,%s,%s,%s)""", (FEATURE_SET, cid, start, end, len(rows), len(cols)))
    conn.commit()
    return {"rows": len(rows), "features": len(cols), "groups": int(feats["group_id"].nunique())}
