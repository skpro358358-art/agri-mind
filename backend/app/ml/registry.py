"""Model versioning: save boosters to disk, register versions in ml.model_versions, write ml.forecasts.
MLflow logging is used when MLFLOW_TRACKING_URI is set and mlflow is installed (optional dependency).
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

import pandas as pd
import psycopg
from psycopg.types.json import Jsonb

from app.ml.forecast import TrainedSet
from app.ml.models import LGBMQuantile


def save_models(ts: TrainedSet, root: str | Path, version: str) -> Path:
    d = Path(root) / version
    d.mkdir(parents=True, exist_ok=True)
    from app.ml.dataset import MIN_HORIZON
    meta = {"features": ts.features, "horizon_only_inputs": MIN_HORIZON,     # added at those horizons and beyond
            "trained_until": str(ts.trained_until.date()), "champions":
            {f"{t}_{h}": n for (t, h), n in ts.champions.items()}}
    for (t, h), m in ts.models.items():
        if isinstance(m, LGBMQuantile):
            for q, mod in m.models.items():
                mod.booster_.save_model(str(d / f"{t}_{h}_q{int(q * 100)}.txt"))
            meta[f"{t}_{h}_q_hat"] = m.q_hat
    (d / "meta.json").write_text(json.dumps(meta, indent=2))
    return d


def register(conn: psycopg.Connection, ts: TrainedSet, metrics: pd.DataFrame, commodity: str,
             status: str = "CANDIDATE", mlflow_run_id: str | None = None) -> dict:
    ids = {}
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM ref.commodities WHERE code=%s", (commodity,))
        cid = cur.fetchone()[0]
        for target in sorted({t for t, _ in ts.models}):
            m = metrics[metrics["target"] == target] if not metrics.empty else metrics
            payload = json.loads(m.to_json(orient="records")) if not m.empty else []
            if status == "CHAMPION":      # one champion per crop and target: the previous one is retired, not deleted
                cur.execute("""UPDATE ml.model_versions SET status='RETIRED'
                               WHERE commodity_id=%s AND target=%s AND status='CHAMPION'""", (cid, target.upper()))
            cur.execute("""INSERT INTO ml.model_versions (target, algorithm, commodity_id, mlflow_run_id, status, trained_until, metrics)
                           VALUES (%s,'ensemble',%s,%s,%s,%s,%s) RETURNING id""",
                        (target.upper(), cid, mlflow_run_id, status, ts.trained_until.date(),
                         Jsonb({"champions": {str(h): n for (t, h), n in ts.champions.items() if t == target},
                                "backtest": payload})))
            ids[target] = cur.fetchone()[0]
    conn.commit()
    return ids


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else f      # NaN -> NULL


def write_forecasts(conn: psycopg.Connection, fc: pd.DataFrame, commodity: str, version_ids: dict,
                    is_synthetic: bool) -> int:
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM ref.commodities WHERE code=%s", (commodity,))
        cid = cur.fetchone()[0]
        rows = []
        for r in fc.itertuples(index=False):
            summ = getattr(r, "summary", None)
            rows.append((r.issue_date.date(), r.target_date.date(), int(r.horizon), "MARKET", int(r.group_id), None, cid,
                         r.target.upper(), float(r.p10), float(r.p50), float(r.p90), r.direction,
                         float(r.confidence), Jsonb(list(r.drivers)), version_ids[r.target], is_synthetic,
                         Jsonb(summ) if isinstance(summ, dict) else None, r.model, bool(r.low_confidence),
                         _num(getattr(r, "base", None)), _num(getattr(r, "raw_confidence", None)),
                         _num(getattr(r, "prob_up", None)), _num(getattr(r, "prob_down", None))))
        # never lose a published forecast: copy this run's issue dates' existing rows to the archive before replacing
        for issue in sorted({r[0] for r in rows}):
            cur.execute("""INSERT INTO ml.forecast_archive SELECT f.*, now() FROM ml.forecasts f
                           WHERE f.issue_date=%s AND f.commodity_id=%s""", (issue, cid))
        cur.executemany("""INSERT INTO ml.forecasts (issue_date, target_date, horizon_days, level, market_id, state_id,
                               commodity_id, target, p10, p50, p90, direction, confidence, drivers, model_version_id, is_synthetic,
                               summary, model_name, low_confidence, base_value, raw_confidence, prob_up, prob_down)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                           ON CONFLICT (issue_date, horizon_days, level, COALESCE(market_id, 0), COALESCE(state_id, 0), commodity_id, target)
                           DO UPDATE SET p10=EXCLUDED.p10, p50=EXCLUDED.p50, p90=EXCLUDED.p90, direction=EXCLUDED.direction,
                               confidence=EXCLUDED.confidence, drivers=EXCLUDED.drivers,
                               model_version_id=EXCLUDED.model_version_id, is_synthetic=EXCLUDED.is_synthetic,
                               summary=EXCLUDED.summary, model_name=EXCLUDED.model_name,
                               low_confidence=EXCLUDED.low_confidence, base_value=EXCLUDED.base_value,
                               raw_confidence=EXCLUDED.raw_confidence, prob_up=EXCLUDED.prob_up,
                               prob_down=EXCLUDED.prob_down""", rows)
        # A re-run replaces that day's set (the old rows are in ml.forecast_archive): markets no longer forecast (e.g. main yard stopped reporting) are removed,
        # so the app never shows a forecast built by an older run.
        for (issue, target), g in fc.groupby([fc["issue_date"].dt.date, fc["target"].str.upper()]):
            cur.execute("""DELETE FROM ml.forecasts WHERE issue_date=%s AND commodity_id=%s AND target=%s AND level='MARKET'
                           AND NOT (market_id = ANY(%s))""", (issue, cid, target, [int(x) for x in g["group_id"]]))
    conn.commit()
    return len(rows)


def log_mlflow(metrics: pd.DataFrame, params: dict, tags: dict) -> str | None:
    if not os.getenv("MLFLOW_TRACKING_URI"):
        return None
    try:
        import mlflow
    except ImportError:
        return None
    with mlflow.start_run(tags=tags) as run:
        mlflow.log_params(params)
        for r in metrics.itertuples():
            for k in ("MAPE", "pinball", "coverage_80", "direction_acc"):
                mlflow.log_metric(f"{r.model}.{r.target}.h{r.horizon}.{k}", float(getattr(r, k)))
        return run.info.run_id
