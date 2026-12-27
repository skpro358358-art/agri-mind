"""Phase 3 command line.

  python -m app.ml.cli backtest --synthetic            # pipeline check on generated data (labelled)
  python -m app.ml.cli backtest --start 2016-02-01     # real data from the database
  python -m app.ml.cli train-forecast [--synthetic]    # train champions, write ml.forecasts + model files
  python -m app.ml.cli reselect --out reports          # re-run selection, skill rule and calibration on the saved
                                                       # backtest predictions (no training, no database)
"""
from __future__ import annotations

import argparse
import csv
import json
from datetime import date
from pathlib import Path

import pandas as pd

from app.core.timeutil import today_ist
from app.features.build import build
from app.ml import champion, reliability, report, skill
from app.ml.dataset import add_targets
from app.ml.evaluate import BacktestConfig, compare, metrics, run_backtest

ROOT = Path(__file__).resolve().parents[3]


def seed_events() -> pd.DataFrame:
    with open(ROOT / "data/seed/policy_events.csv", encoding="utf-8") as fh:
        ev = pd.DataFrame(list(csv.DictReader(fh)))
    ev["value"] = pd.to_numeric(ev["value"], errors="coerce")
    ev["effective_to"] = ev["effective_to"].replace("", None)
    ev["is_reviewed"] = ev["reviewed"].str.lower() == "true"
    return ev


def synthetic_dataset(end: date = date(2026, 12, 19)):
    from app.ml.synthetic import generate
    ev = seed_events()
    prices, wx, catch = generate(ev, end=end)
    return add_targets(build(prices, end, ev, wx, catch), prices), prices


def db_dataset(start: date, end: date, commodity: str = "onion", max_tier: int | None = None):
    from app.core.config import get_settings
    from app.features.store import load_inputs
    from app.pipeline.load import connect
    with connect(get_settings().database_url) as conn:
        inp = load_inputs(conn, commodity, start, end)
        if max_tier is not None:        # pooled model cost grows with markets; Tier 1-2 is the product focus
            with conn.cursor() as cur:
                cur.execute("SELECT id FROM ref.markets WHERE parent_market_id IS NULL AND priority_tier <= %s", (max_tier,))
                keep = {r[0] for r in cur.fetchall()}
            inp["prices"] = inp["prices"][inp["prices"]["group_id"].isin(keep)]
    return add_targets(build(end=end, **inp), inp["prices"]), inp["prices"]


MIN_HISTORY_DAYS = 3 * 365     # backtest origins need ~2 years before them, plus a year to evaluate


def _names(commodity: str) -> tuple[dict, dict]:
    """Market names for every main yard ({group_id: {lang: name}}) and the crop's names, for the summaries."""
    from app.core.config import get_settings
    from app.pipeline.load import connect
    with connect(get_settings().database_url) as conn, conn.cursor() as cur:
        cur.execute("SELECT id, name, names_i18n FROM ref.markets WHERE parent_market_id IS NULL")
        markets = {i: {**(n18 or {}), "en": n} for i, n, n18 in cur.fetchall()}
        cur.execute("SELECT name, names_i18n FROM ref.commodities WHERE code=%s", (commodity,))
        n, n18 = cur.fetchone()
    return markets, {**(n18 or {}), "en": n}


def select_and_save(pred: pd.DataFrame, out: Path, tag: str, info: dict, synthetic: bool):
    """Champion per horizon, the strict skill rule, per-market rule, calibration and accuracy detail, from backtest rows."""
    from app.ml import accuracy_detail
    m = metrics(pred)
    champs = skill.gate(pred, champion.select(m))
    gate = skill.market_gate(pred, champs)
    skill.save(gate, out / f"market_gate_{tag}.json")
    (out / f"backtest_{tag}.md").write_text(report.backtest_report(m, compare(m), champs, info, synthetic))
    m.to_csv(out / f"backtest_metrics_{tag}.csv", index=False)
    champs.to_csv(out / f"champions_{tag}.csv", index=False)
    rel = reliability.fit(pred, champs)
    reliability.save(rel, out / f"reliability_{tag}.json")
    accuracy_detail.save(accuracy_detail.build(pred, champs, rel=rel, gate=gate), out / f"accuracy_detail_{tag}.json")
    rt = reliability.table(pred, champs)
    with open(out / f"backtest_{tag}.md", "a", encoding="utf-8") as fh:
        fh.write("\n## Direction confidence: stated vs what happened\n\nConfidence shown in the app is the "
                 "observed rate (isotonic fit per horizon), not the stated one.\n\n"
                 + rt.to_markdown(index=False) + "\n")
    return m, champs, rel


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["backtest", "train-forecast", "reselect"])
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--start", default="2016-02-01")
    ap.add_argument("--end", default=None)
    ap.add_argument("--first-origin", default="2024-01-01")
    ap.add_argument("--last-origin", default="2026-09-01")
    ap.add_argument("--step", type=int, default=120)
    ap.add_argument("--out", default=str(ROOT / "reports"))
    ap.add_argument("--commodity", default="onion")
    ap.add_argument("--max-tier", type=int, default=None, help="only market groups with priority_tier <= N (real data)")
    ap.add_argument("--reuse-backtest", action="store_true",
                    help="train-forecast: use the saved champions/metrics CSVs in --out instead of re-running the backtest")
    ap.add_argument("--horizons", default=None,
                    help="backtest only these horizons (e.g. 30,60,90) and merge them into the saved results")
    ap.add_argument("--to-db", action="store_true", help="register the models and save forecasts for the app (real data only)")
    a = ap.parse_args(argv)
    if a.cmd == "reselect":
        tag = "synthetic" if a.synthetic else f"real_{a.commodity}"
        out = Path(a.out)
        pred = pd.read_csv(out / f"backtest_predictions_{tag}.csv.gz", parse_dates=["origin", "feature_date"])
        _, champs, _ = select_and_save(pred, out, tag, {"reselected_from": "saved predictions"}, a.synthetic)
        print(champs.to_string(index=False))
        return
    end = date.fromisoformat(a.end) if a.end else today_ist()
    df, _ = synthetic_dataset(end) if a.synthetic else db_dataset(date.fromisoformat(a.start), end, a.commodity, a.max_tier)
    if not a.synthetic:
        days = (df["feature_date"].max() - df["feature_date"].min()).days if len(df) else 0
        if days < MIN_HISTORY_DAYS:     # never publish forecasts trained on a few weeks of prices
            print(json.dumps({"skipped": a.commodity, "history_days": days, "needed": MIN_HISTORY_DAYS}))
            return
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tag = "synthetic" if a.synthetic else f"real_{a.commodity}"
    cfg = BacktestConfig(a.first_origin, a.last_origin, a.step)
    if a.horizons:
        cfg.horizons = tuple(int(h) for h in a.horizons.split(","))
    saved = [out / f"backtest_metrics_{tag}.csv", out / f"champions_{tag}.csv"]
    if a.reuse_backtest and a.cmd == "train-forecast" and not all(p.exists() for p in saved):
        # never start a multi-hour backtest from the daily forecast job: wait for the crop's weekly backtest
        print(json.dumps({"skipped": a.commodity, "reason": "no backtest yet; forecasts start after the weekly backtest",
                          "missing": [str(p) for p in saved]}))
        return
    if a.reuse_backtest and a.cmd == "train-forecast" and all(p.exists() for p in saved):
        m = pd.read_csv(out / f"backtest_metrics_{tag}.csv")
        champs = pd.read_csv(out / f"champions_{tag}.csv")
        rel = reliability.load(out / f"reliability_{tag}.json")
        pred = m
    else:
        pred = run_backtest(df, cfg)
        pf = out / f"backtest_predictions_{tag}.csv.gz"
        if a.horizons and pf.exists():          # partial re-run: keep the other horizons' saved forecasts
            old = pd.read_csv(pf, parse_dates=["origin", "feature_date"])
            pred = pd.concat([old[~old["horizon"].isin(cfg.horizons)], pred], ignore_index=True)
        info = {**cfg.__dict__, "n_groups": int(df["group_id"].nunique())}
        # when this backtest ran: the daily cloud run keeps whichever copy of these files is newer (deploy/merge_reports.py)
        (out / f"backtest_stamp_{tag}.txt").write_text(pd.Timestamp.now(tz="Asia/Kolkata").isoformat(timespec="seconds"))
        pred.to_csv(out / f"backtest_predictions_{tag}.csv.gz", index=False)   # for confidence calibration
        m, champs, rel = select_and_save(pred, out, tag, info, a.synthetic)
    if a.cmd == "train-forecast":
        from app.ml.forecast import predict_latest, train
        ts = train(df, champs)
        lgb_h = [h for (t, h), mm in sorted(ts.models.items()) if t == "price" and hasattr(mm, "importance")]
        imp = ts.models[("price", lgb_h[0])].importance() if lgb_h else None
        (out / f"model_card_{tag}.md").write_text(
            report.model_card(champs, imp, {"trained_until": str(ts.trained_until.date())}, a.synthetic))
        names, crop = ({}, None) if a.synthetic else _names(a.commodity)
        fc = predict_latest(ts, df, names, crop, rel, skill.load(out / f"market_gate_{tag}.json"))
        if a.to_db and not a.synthetic:
            from app.core.config import get_settings
            from app.ml.registry import register, write_forecasts
            from app.pipeline.load import connect
            with connect(get_settings().database_url) as conn:
                ids = register(conn, ts, m, a.commodity, status="CHAMPION")
                print(json.dumps({"forecasts_saved": write_forecasts(conn, fc, a.commodity, ids, is_synthetic=False)}))
        fc.to_json(out / f"forecasts_{tag}.json", orient="records", date_format="iso", force_ascii=False, indent=1)
    print(json.dumps({"report": str(out / f"backtest_{tag}.md"), "rows": len(pred)}, indent=2))


if __name__ == "__main__":
    main()
