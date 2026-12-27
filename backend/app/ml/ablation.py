"""With/without test for groups of model inputs, on the same walk-forward folds (proposal section H).

An input group is kept only if LightGBM's WAPE improves by at least KEEP_GAIN (relative) at one of the 15/30/60/90-day
horizons and is not worse by more than MAX_LOSS at any of them. Results are written to reports/ablation_<crop>.json
so every test, kept or rejected, is on record.

  python -m app.ml.ablation --commodity onion --max-tier 2
"""
from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

import pandas as pd

from app.core.timeutil import today_ist
from app.ml.evaluate import BacktestConfig, metrics, run_backtest

ROOT = Path(__file__).resolve().parents[3]
GROUPS = {
    "govt_buffer": ["buffer_release_active", "buffer_release_lmt", "buffer_procured_lmt"],
    "production_estimates": ["prod_estimate_yoy"],
    "export_policy": ["export_ban", "export_duty_pct", "mep_usd", "days_since_policy_change"],
}
HORIZONS = (15, 30, 60, 90)
KEEP_GAIN = 0.02
MAX_LOSS = 0.01


def wape(df: pd.DataFrame, cfg: BacktestConfig) -> dict:
    m = metrics(run_backtest(df, cfg))
    m = m[(m["target"] == "price") & (m["model"] == "lightgbm")]
    return {int(r.horizon): round(float(r.WAPE), 3) for r in m.itertuples()}


def decide(base: dict, without: dict) -> dict:
    """base: WAPE with every input; without: WAPE with the group removed. Gain = how much worse 'without' is."""
    gains = {h: round((without[h] - base[h]) / without[h], 4) for h in base if without.get(h)}
    keep = any(g >= KEEP_GAIN for g in gains.values()) and all(g >= -MAX_LOSS for g in gains.values())
    return {"relative_gain_by_horizon": gains, "keep": keep}


def main(argv=None):
    from app.ml.cli import db_dataset
    ap = argparse.ArgumentParser()
    ap.add_argument("--commodity", default="onion")
    ap.add_argument("--max-tier", type=int, default=2)
    ap.add_argument("--start", default="2016-02-01")
    ap.add_argument("--first-origin", default="2024-01-01")
    ap.add_argument("--last-origin", default="2026-09-01")
    ap.add_argument("--step", type=int, default=120)
    ap.add_argument("--groups", default=",".join(GROUPS))
    a = ap.parse_args(argv)
    import app.ml.dataset as D
    D.DISABLED_FEATURES, D.MIN_HORIZON = set(), {}   # test every input, including ones switched off by an earlier test
    df, _ = db_dataset(date.fromisoformat(a.start), today_ist(), a.commodity, a.max_tier)
    cfg = BacktestConfig(a.first_origin, a.last_origin, a.step, horizons=HORIZONS, targets=("price",),
                         challengers=False)
    base = wape(df, cfg)
    out = {"date": today_ist().isoformat(), "commodity": a.commodity, "max_tier": a.max_tier, "model": "lightgbm",
           "folds": f"{a.first_origin}..{a.last_origin} every {a.step} days", "wape_all_inputs": base,
           "rule": f"keep if WAPE improves >= {KEEP_GAIN:.0%} at a horizon and is not worse > {MAX_LOSS:.0%} at any",
           "groups": {}}
    for g in a.groups.split(","):
        cols = [c for c in GROUPS[g] if c in df.columns]
        if not cols:
            out["groups"][g] = {"skipped": "no such columns"}
            continue
        w = wape(df.drop(columns=cols), cfg)
        out["groups"][g] = {"columns": cols, "wape_without": w, **decide(base, w)}
        print(json.dumps({g: out["groups"][g]}), flush=True)
    p = ROOT / "reports" / f"ablation_{a.commodity}.json"
    p.write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
