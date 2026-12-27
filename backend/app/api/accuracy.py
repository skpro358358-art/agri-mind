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


WEAK_HORIZON = 30
WEAK_TOP = 8


def detail(commodity: str, names: dict, reports: Path = REPORTS) -> dict | None:
    """Big-move accuracy by horizon and the weakest markets at WEAK_HORIZON days (ml.accuracy_detail)."""
    import json
    p = reports / f"accuracy_detail_real_{commodity}.json"
    if not p.exists():
        return None
    d = json.loads(p.read_text())
    rows = []
    for gid, hs in d.get("by_market", {}).items():
        r = hs.get(str(WEAK_HORIZON))
        if r and r.get("WAPE") is not None:
            rows.append({"market_id": int(gid), "market": names.get(int(gid), str(gid)), **r})
    rows.sort(key=lambda r: -r["WAPE"])
    return {"big_move_pct": d.get("big_move_pct"), "big_moves": [{"horizon": r["horizon"], "champion": r["champion"],
            **r["big_moves"]} for r in d.get("by_horizon", [])],
            "weak_horizon": WEAK_HORIZON, "weak_markets": rows[:WEAK_TOP], "markets_measured": len(rows)}


def backtest(commodity: str, reports: Path = REPORTS) -> dict | None:
    mp, cp = reports / f"backtest_metrics_real_{commodity}.csv", reports / f"champions_real_{commodity}.csv"
    if not (mp.exists() and cp.exists()):
        return None
    with open(cp, encoding="utf-8") as f:
        crow = {int(r["horizon"]): r for r in csv.DictReader(f) if r["target"] == "price"}
    champ = {h: r["champion"] for h, r in crow.items()}
    with open(mp, encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["target"] == "price"]
    import json
    dp = reports / f"accuracy_detail_real_{commodity}.json"
    held = {}
    if dp.exists():     # how often the calibrated range held the price on the latest forecast dates (out of time)
        for x in json.loads(dp.read_text()).get("by_horizon", []):
            held[int(x["horizon"])] = (x.get("range_held_latest") or {}).get("model")
    out = []
    for h in sorted(champ):
        hr = {r["model"]: r for r in rows if int(r["horizon"]) == h}
        c, base = hr.get(champ[h]), hr.get("persistence")
        if not c:
            continue
        out.append({"horizon": h, "champion": champ[h], **{k: _num(c.get(k)) for k in KEEP if k not in ("model", "horizon")},
                    "MAPE_no_change": _num(base.get("MAPE")) if base else None,
                    "WAPE_no_change": _num(base.get("WAPE")) if base else None,
                    "coverage_latest": _num(held.get(h)),
                    # strict rule (app.ml.skill): the model tested, its gain over the best baseline and the 90% range
                    "rule": {"model_tested": crow[h].get("model_tested") or champ[h],
                             "served": crow[h].get("served_by_rule") or "model",
                             "gain_pct": _num(crow[h].get("gain_pct")), "gain_lo": _num(crow[h].get("gain_lo")),
                             "gain_hi": _num(crow[h].get("gain_hi"))},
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
    if bt is not None:
        bt["detail"] = detail(commodity, names)
    if not live["scored"] and bt is None:
        raise HTTPException(404, f"No forecast track record for '{commodity}' yet")
    return {"commodity": commodity, "as_of": as_of.isoformat(), "days": days, "live": live, "backtest": bt}
