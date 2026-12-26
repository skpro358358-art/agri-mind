"""Public forecast track record: how the forecasts did, by horizon and by market.

* live: every published forecast scored against the price that actually came (ml.forecast_scores), last `days`.
* backtest: the weekly walk-forward test of every method (reports/backtest_metrics_real_<crop>.csv), with the
  method chosen per horizon (champions_real_<crop>.csv). Both show "no change" (persistence) for comparison.
"""
from __future__ import annotations

import csv
import math
from datetime import timedelta
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.db import get_conn
from app.core.timeutil import today_ist

router = APIRouter(prefix="/v1/accuracy", tags=["accuracy"])
REPORTS = Path(__file__).resolve().parents[3] / "reports"
KEEP = ("model", "horizon", "n", "MAPE", "WAPE", "RMSE", "coverage_80", "direction_acc")


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else round(f, 1)


def backtest(commodity: str, reports: Path = REPORTS) -> dict | None:
    mp, cp = reports / f"backtest_metrics_real_{commodity}.csv", reports / f"champions_real_{commodity}.csv"
    if not (mp.exists() and cp.exists()):
        return None
    with open(cp, encoding="utf-8") as f:
        champ = {int(r["horizon"]): r["champion"] for r in csv.DictReader(f) if r["target"] == "price"}
    with open(mp, encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["target"] == "price"]
    out = []
    for h in sorted(champ):
        hr = {r["model"]: r for r in rows if int(r["horizon"]) == h}
        c, base = hr.get(champ[h]), hr.get("persistence")
        if not c:
            continue
        out.append({"horizon": h, "champion": champ[h], **{k: _num(c.get(k)) for k in KEEP if k not in ("model", "horizon")},
                    "MAPE_no_change": _num(base.get("MAPE")) if base else None,
                    "models": [{k: (r.get(k) if k == "model" else _num(r.get(k))) for k in KEEP if k != "horizon"}
                               for r in hr.values()]})
    return {"by_horizon": out, "updated": pd.Timestamp(mp.stat().st_mtime, unit="s").date().isoformat()}


@router.get("/{commodity}")
def accuracy(commodity: str, days: int = Query(90, ge=7, le=730), conn=Depends(get_conn)):
    from app.ml.score import by_market, summarise
    as_of = today_ist()
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM ref.commodities WHERE code=%s", (commodity,))
        if not cur.fetchone():
            raise HTTPException(404, f"Unknown commodity '{commodity}'")
        cur.execute("""SELECT s.issue_date, s.horizon_days AS horizon, lower(s.target) AS target, s.status, s.confidence,
                              s.abs_pct_error, s.in_band, s.direction_hit, s.market_id, s.actual, s.p50,
                              abs(s.base_value - s.actual) / NULLIF(s.actual, 0) AS naive_abs_pct_error
                       FROM ml.forecast_scores s JOIN ref.commodities c ON c.id = s.commodity_id
                       WHERE c.code=%s AND s.target_date >= %s""", (commodity, as_of - timedelta(days=days)))
        cols = [d.name for d in cur.description]
        df = pd.DataFrame(cur.fetchall(), columns=cols)
        cur.execute("SELECT id, name FROM ref.markets WHERE parent_market_id IS NULL")
        names = dict(cur.fetchall())
    for c in ("confidence", "abs_pct_error", "naive_abs_pct_error"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    live = summarise(df) if not df.empty else {"by_horizon": [], "scored": 0}
    live["by_horizon"] = [r for r in live["by_horizon"] if r["target"] == "price"]
    live["by_market"] = by_market(df, names) if not df.empty else []
    bt = backtest(commodity)
    if not live["scored"] and bt is None:
        raise HTTPException(404, f"No forecast track record for '{commodity}' yet")
    return {"commodity": commodity, "as_of": as_of.isoformat(), "days": days, "live": live, "backtest": bt}
