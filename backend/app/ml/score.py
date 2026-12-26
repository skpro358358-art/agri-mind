"""Live track record: score every published forecast once its target date has passed.

  python -m app.ml.score run                       # score all due forecasts (daily job)
  python -m app.ml.score report --days 90          # accuracy by horizon, vs "no change", stated vs observed confidence
  python -m app.ml.score replay reports/forecasts_asof_*.json   # score saved forecast files without touching ml.*

Rules (the same ones used to build training targets, so live scores compare with the backtest):
- price actual = MAIN YARD price on target_date, else its last report <= 3 days before (closures);
- arrival actual = all yards' arrivals that day (same bridging);
- a forecast is due once prices dated AFTER its target date have arrived for that commodity, so a late
  report isn't scored as a missing one; with no report up to 7 days after, it is recorded as NO_ACTUAL.
"""
from __future__ import annotations

import argparse
import json
from datetime import date, timedelta

import numpy as np
import pandas as pd

from app.core.timeutil import today_ist
from app.features.build import group_daily
from app.ml.direction import classify

BRIDGE_DAYS = 3
NO_ACTUAL_AFTER_DAYS = 7
BASE_BRIDGE_DAYS = 7          # modal_last carries a price forward up to 7 days (features.build)


def daily_values(prices: pd.DataFrame) -> pd.DataFrame:
    """prices: price_date, market_id, group_id, arrival_tonnes, modal_price, min_price, max_price.
    Returns group_id, date, price (main yard), arrival (all yards) on a continuous calendar, unbridged."""
    d = group_daily(prices)
    out = []
    for gid, g in d.groupby("group_id"):
        s = g.set_index("price_date").sort_index()
        idx = pd.date_range(s.index.min(), s.index.max(), freq="D")
        s = s.reindex(idx)
        out.append(pd.DataFrame({"group_id": gid, "date": idx, "price": s["modal"].values,
                                 "arrival": s["arrival_t"].values}))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=["group_id", "date", "price", "arrival"])


def _lookup(dv: pd.DataFrame, keys: pd.DataFrame, col: str, bridge: int) -> tuple[np.ndarray, np.ndarray]:
    """Value of `col` for each (group_id, day), else the last one up to `bridge` days before. Returns (value, date)."""
    vals, dates = np.full(len(keys), np.nan), np.full(len(keys), np.datetime64("NaT", "ns"), dtype="datetime64[ns]")
    idx = dv.dropna(subset=[col]).set_index(["group_id", "date"])[col]
    for k in range(bridge + 1):
        miss = np.isnan(vals)
        if not miss.any():
            break
        day = keys["day"].values[miss] - np.timedelta64(k, "D")
        got = idx.reindex(pd.MultiIndex.from_arrays([keys["group_id"].values[miss], day])).values
        hit = ~np.isnan(got)
        pos = np.flatnonzero(miss)[hit]
        vals[pos], dates[pos] = got[hit], day[hit]
    return vals, dates


def score_frame(fc: pd.DataFrame, dv: pd.DataFrame, as_of: date) -> pd.DataFrame:
    """fc: issue_date, target_date, horizon, group_id, target ('price'|'arrival'), model, base (may be NaN),
    p10, p50, p90, direction, confidence. Returns one row per forecast that is due, with status and scores."""
    if fc.empty:
        return fc.assign(status=[])
    fc = fc.copy()
    for c in ("issue_date", "target_date"):
        fc[c] = pd.to_datetime(fc[c]).dt.tz_localize(None).dt.normalize()
    fc["target"] = fc["target"].str.lower()
    latest = dv.dropna(subset=["price"]).groupby("group_id")["date"].max() if not dv.empty else pd.Series(dtype="datetime64[ns]")
    newest_any = latest.max() if len(latest) else pd.NaT
    as_of = pd.Timestamp(as_of)
    # due: commodity has data after the target date, or the no-actual grace period has run out
    due = (fc["target_date"] < newest_any) | (fc["target_date"] + pd.Timedelta(days=NO_ACTUAL_AFTER_DAYS) < as_of)
    fc = fc[due].reset_index(drop=True)
    if fc.empty:
        return fc.assign(status=[])
    out = []
    for tgt, g in fc.groupby("target"):
        col = "price" if tgt == "price" else "arrival"
        keys = pd.DataFrame({"group_id": g["group_id"].values, "day": g["target_date"].values})
        actual, adate = _lookup(dv, keys, col, BRIDGE_DAYS)
        g = g.assign(actual=actual, actual_date=adate)
        if "base" not in g or g["base"].isna().any():   # forecasts written before base_value existed
            bkeys = pd.DataFrame({"group_id": g["group_id"].values, "day": g["issue_date"].values})
            b, _ = _lookup(dv, bkeys, col, BASE_BRIDGE_DAYS)
            g["base"] = g["base"].fillna(pd.Series(b, index=g.index)) if "base" in g else b
        out.append(g)
    s = pd.concat(out, ignore_index=True)
    ok = s["actual"].notna() & (s["actual"] > 0)
    s["status"] = np.where(ok, "SCORED", "NO_ACTUAL")
    a, b = s["actual"].where(ok), s["base"].where(s["base"] > 0)
    s["abs_pct_error"] = (s["p50"] - a).abs() / a
    s["naive_abs_pct_error"] = (b - a).abs() / a                    # "no change" from the same base
    s["in_band"] = np.where(ok, (a >= s["p10"]) & (a <= s["p90"]), None)
    s["direction_actual"] = np.where(ok & b.notna(), classify(np.log((a / b).fillna(1).values)), None)
    s["direction_hit"] = np.where(ok & b.notna(), s["direction_actual"] == s["direction"], None)
    return s


# ------------------------------------------------------------------ database
def _prices(conn, commodity_id: int, groups: list[int], start: date, end: date) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute("""SELECT p.price_date, p.market_id, COALESCE(m.parent_market_id, m.id) AS group_id,
                              p.arrival_tonnes::float, p.modal_price::float, p.min_price::float, p.max_price::float
                       FROM mkt.v_prices_canonical p JOIN ref.markets m ON m.id = p.market_id
                       WHERE p.commodity_id = %s AND COALESCE(m.parent_market_id, m.id) = ANY(%s)
                         AND p.price_date BETWEEN %s AND %s""", (commodity_id, groups, start, end))
        cols = [d.name for d in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=cols)


def _newest_price_date(conn, commodity_id: int):
    with conn.cursor() as cur:
        cur.execute("SELECT max(price_date) FROM mkt.market_prices WHERE commodity_id=%s", (commodity_id,))
        return cur.fetchone()[0]


def run(conn, as_of: date | None = None) -> dict:
    """Score every real forecast that is due and not yet scored. Idempotent."""
    as_of = as_of or today_ist()
    with conn.cursor() as cur:
        cur.execute("""SELECT f.issue_date, f.target_date, f.horizon_days, f.market_id, f.commodity_id, lower(f.target),
                              f.model_name, f.base_value::float, f.p10::float, f.p50::float, f.p90::float,
                              f.direction, f.confidence
                       FROM ml.forecasts f
                       LEFT JOIN ml.forecast_scores s USING (issue_date, horizon_days, market_id, commodity_id, target)
                       WHERE NOT f.is_synthetic AND f.level = 'MARKET' AND f.target_date < %s AND s.issue_date IS NULL""",
                    (as_of,))
        rows = cur.fetchall()
    cols = ["issue_date", "target_date", "horizon", "group_id", "commodity_id", "target", "model", "base",
            "p10", "p50", "p90", "direction", "confidence"]
    fc = pd.DataFrame(rows, columns=cols)
    summary = {"candidates": len(fc), "scored": 0, "no_actual": 0}
    for cid, g in fc.groupby("commodity_id"):
        start = g["issue_date"].min() - timedelta(days=BASE_BRIDGE_DAYS)
        end = max(g["target_date"].max(), _newest_price_date(conn, int(cid)) or g["target_date"].max())
        dv = daily_values(_prices(conn, int(cid), sorted({int(x) for x in g["group_id"]}), start, end))
        s = score_frame(g, dv, as_of)
        if s.empty:
            continue
        with conn.cursor() as cur:
            cur.executemany("""INSERT INTO ml.forecast_scores (issue_date, horizon_days, market_id, commodity_id, target,
                                   target_date, model_name, base_value, p10, p50, p90, direction, confidence, status, actual,
                                   actual_date, abs_pct_error, in_band, direction_actual, direction_hit)
                               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                               ON CONFLICT (issue_date, horizon_days, market_id, commodity_id, target) DO NOTHING""",
                            [(r.issue_date.date(), int(r.horizon), int(r.group_id), int(cid), r.target.upper(),
                              r.target_date.date(), r.model, _f(r.base), r.p10, r.p50, r.p90, r.direction, r.confidence,
                              r.status, _f(r.actual), None if pd.isna(r.actual_date) else pd.Timestamp(r.actual_date).date(),
                              _f(r.abs_pct_error), _b(r.in_band), r.direction_actual, _b(r.direction_hit))
                             for r in s.itertuples(index=False)])
        conn.commit()
        summary["scored"] += int((s["status"] == "SCORED").sum())
        summary["no_actual"] += int((s["status"] == "NO_ACTUAL").sum())
    return summary


def _f(v):
    return None if v is None or pd.isna(v) else float(v)


def _b(v):
    return None if v is None or (isinstance(v, float) and np.isnan(v)) else bool(v)


def _level_errors(g: pd.DataFrame) -> dict:
    """RMSE (Rs/qtl) and WAPE (% of total actual) where actual and P50 levels are present."""
    if not {"actual", "p50"} <= set(g.columns):
        return {}
    a, p = pd.to_numeric(g["actual"], errors="coerce"), pd.to_numeric(g["p50"], errors="coerce")
    ok = a.notna() & p.notna() & (a > 0)
    if not ok.any():
        return {}
    e = (a[ok] - p[ok]).abs()
    return {"RMSE": round(float(np.sqrt((e ** 2).mean()))), "WAPE": round(100 * float(e.sum() / a[ok].sum()), 1)}


def by_market(s: pd.DataFrame, names: dict[int, str], min_n: int = 5) -> list[dict]:
    """Accuracy per market and horizon (price only) for the public accuracy page."""
    s = s[(s["status"] == "SCORED") & (s["target"] == "price")]
    out = []
    for (mid, h), g in s.groupby(["market_id", "horizon"]):
        if len(g) < min_n:
            continue
        hit = g["direction_hit"].dropna().astype(float)
        out.append({"market_id": int(mid), "market": names.get(int(mid), str(mid)), "horizon": int(h), "n": len(g),
                    "MAPE": round(100 * g["abs_pct_error"].mean(), 1),
                    "MAPE_no_change": round(100 * g["naive_abs_pct_error"].mean(), 1),
                    "coverage_80": round(100 * g["in_band"].astype(float).mean(), 1),
                    "direction_acc": round(100 * hit.mean(), 1) if len(hit) else None, **_level_errors(g)})
    return sorted(out, key=lambda r: (r["horizon"], r["market"]))


def summarise(s: pd.DataFrame) -> dict:
    """Accuracy by target x horizon from scored rows (columns as in score_frame / ml.forecast_scores)."""
    s = s[s["status"] == "SCORED"]
    out = []
    for (t, h), g in s.groupby(["target", "horizon"]):
        hit = g["direction_hit"].dropna().astype(float)
        row = {"target": t, "horizon": int(h), "n": len(g), "issue_dates": int(g["issue_date"].nunique()),
               "MAPE": round(100 * g["abs_pct_error"].mean(), 1),
               **_level_errors(g),
               "MAPE_no_change": round(100 * g["naive_abs_pct_error"].mean(), 1) if "naive_abs_pct_error" in g else None,
               "coverage_80": round(100 * g["in_band"].astype(float).mean(), 1),
               "direction_acc": round(100 * hit.mean(), 1) if len(hit) else None,
               "mean_confidence": round(100 * g["confidence"].mean(), 1)}
        hi = g[g["confidence"] >= 0.7]["direction_hit"].dropna().astype(float)
        row["n_conf_70plus"], row["acc_conf_70plus"] = len(hi), round(100 * hi.mean(), 1) if len(hi) else None
        out.append(row)
    return {"by_horizon": out, "scored": len(s)}


def report(conn, days: int = 90, as_of: date | None = None) -> dict:
    as_of = as_of or today_ist()
    with conn.cursor() as cur:
        cur.execute("""SELECT s.issue_date, s.horizon_days AS horizon, lower(s.target) AS target, s.status, s.confidence,
                              s.abs_pct_error, s.in_band, s.direction_hit, s.market_id, s.actual, s.p50,
                              abs(s.base_value - s.actual) / NULLIF(s.actual, 0) AS naive_abs_pct_error, c.code
                       FROM ml.forecast_scores s JOIN ref.commodities c ON c.id = s.commodity_id
                       WHERE s.target_date >= %s""", (as_of - timedelta(days=days),))
        cols = [d.name for d in cur.description]
        df = pd.DataFrame(cur.fetchall(), columns=cols)
    for c in ("confidence", "abs_pct_error", "naive_abs_pct_error"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return {code: summarise(g) for code, g in df.groupby("code")} if not df.empty else {}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "report", "replay"])
    ap.add_argument("files", nargs="*")
    ap.add_argument("--days", type=int, default=90)
    ap.add_argument("--as-of", default=None)
    ap.add_argument("--commodity", default="onion", help="replay: crop of the forecast files")
    a = ap.parse_args(argv)
    from app.core.config import get_settings
    from app.pipeline.load import connect
    as_of = date.fromisoformat(a.as_of) if a.as_of else today_ist()
    with connect(get_settings().database_url) as conn:
        if a.cmd == "run":
            print(json.dumps(run(conn, as_of)))
        elif a.cmd == "report":
            print(json.dumps(report(conn, a.days, as_of), indent=2))
        else:
            fc = pd.concat([pd.read_json(f) for f in a.files], ignore_index=True)
            with conn.cursor() as cur:
                cur.execute("SELECT id FROM ref.commodities WHERE code=%s", (a.commodity,))
                cid = cur.fetchone()[0]
            fc = fc.rename(columns={"model": "model"})
            start = pd.to_datetime(fc["issue_date"]).min().date() - timedelta(days=BASE_BRIDGE_DAYS)
            dv = daily_values(_prices(conn, cid, sorted({int(x) for x in fc["group_id"]}), start, as_of))
            s = score_frame(fc, dv, as_of)
            print(json.dumps(summarise(s), indent=2))


if __name__ == "__main__":
    main()
