"""Train the champion models on all history and produce forecasts for the latest date.

Output per APMC group × target × horizon: P10/P50/P90 (levels), direction + confidence, top drivers
(from the model actually used), and summaries in all 7 languages.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from app.core.lang import LANGS
from app.ml.dataset import HORIZONS, TARGETS, base_value, feature_columns, horizons_for, to_level
from app.ml.direction import LOW_CONFIDENCE, direction
from app.ml.evaluate import add_seasonal_baseline, cal_window
from app.ml.explain import drivers, summary
from app.ml.models import make
from app.ml.reliability import apply as apply_reliability
from app.ml.reliability import apply_probs
from app.ml.reliability import widen as widen_band

MIN_TRAIN_ROWS = 200


@dataclass
class TrainedSet:
    models: dict = field(default_factory=dict)      # (target, h) -> model
    champions: dict = field(default_factory=dict)   # (target, h) -> name
    fallback: dict = field(default_factory=dict)    # (target, h) -> "no change" model, for markets where the champion
                                                    # was worse than no change in the backtest (app.ml.skill.market_gate)
    features: list = field(default_factory=list)
    trained_until: pd.Timestamp | None = None


def train(df: pd.DataFrame, champions: pd.DataFrame | None = None, lgb_params: dict | None = None,
          cal_days: int = 120, horizons=HORIZONS, targets=TARGETS) -> TrainedSet:
    df = add_seasonal_baseline(df, horizons)
    champ = {(r.target, r.horizon): r.champion for r in champions.itertuples()} if champions is not None else {}
    ts = TrainedSet(features=[c for c in feature_columns(df) if not c.startswith("seasonal_")] + ["group_id"],
                    trained_until=df["feature_date"].max())
    for t in targets:
        for h in horizons_for(t, horizons):
            y = df[f"y_{t}_{h}"]
            if champions is not None and (t, h) not in champ:
                continue        # no backtest result (e.g. no arrival history yet): no model, no forecast
            if y.notna().sum() < MIN_TRAIN_ROWS:
                continue
            X = df.assign(seasonal_y=df[f"seasonal_{t}_{h}"])
            name = champ.get((t, h), "lightgbm")
            feats = [c for c in feature_columns(df, h) if not c.startswith("seasonal_")] + ["group_id"]
            m = make(name, feats, cal_window(cal_days, h), lgb_params)
            ts.models[(t, h)] = m.fit(X, y)
            ts.champions[(t, h)] = m.name
            if m.name != "persistence":
                ts.fallback[(t, h)] = make("persistence", feats).fit(X, y)
    return ts


def predict_latest(ts: TrainedSet, df: pd.DataFrame, market_names: dict[int, dict],
                   crop: dict | None = None, reliability: dict | None = None,
                   market_gate: dict | None = None) -> pd.DataFrame:
    """Forecast from each group's latest feature row. market_names: {group_id: {'en':..,'mr':..,'hi':..}}.
    market_gate: {target: {horizon: [group_id]}} markets served "no change" at that horizon (app.ml.skill)."""
    df = add_seasonal_baseline(df, sorted({h for _, h in ts.models}))
    latest = df.sort_values("feature_date").groupby("group_id").tail(1)
    rows = []
    for (t, h), m in ts.models.items():
        X = latest.assign(seasonal_y=latest[f"seasonal_{t}_{h}"])
        q = m.predict(X)
        gated = set((market_gate or {}).get(t, {}).get(str(h), []))
        fb = ts.fallback.get((t, h))
        use_fb = latest["group_id"].astype(int).isin(gated).values if (gated and fb is not None) else None
        if use_fb is not None and use_fb.any():
            q = np.where(use_fb[:, None], fb.predict(X), q)
        lv = np.column_stack([to_level(latest, t, q[:, i]) for i in range(3)])
        contrib = None
        if hasattr(m, "contributions"):
            try:
                contrib = m.contributions(X)
            except Exception:  # noqa: BLE001  explanations are a nice-to-have; never block a forecast on them
                contrib = None
        for i, (idx, r) in enumerate(latest.iterrows()):
            base = float(base_value(latest.loc[[idx]], t).iloc[0])
            if not np.isfinite(base) or base <= 0 or not np.all(np.isfinite(lv[i])):
                continue
            fb_row = use_fb is not None and bool(use_fb[i])
            mkey = "persistence" if fb_row else None        # reliability entry of the model actually used
            d = direction(base, *lv[i])
            if reliability:     # confidence = how often such calls came true in the backtest (app.ml.reliability)
                raw = d["confidence"]
                d["confidence"] = round(apply_reliability(reliability, t, h, raw, mkey), 3)
                d["raw_confidence"] = raw
                d["low_confidence"] = d["confidence"] < LOW_CONFIDENCE
                pr = apply_probs(reliability, t, h, d["probs"]["UP"], d["probs"]["DOWN"], mkey)
                d["prob_up"], d["prob_down"] = pr if pr else (None, None)
            p10, p90 = float(lv[i, 0]), float(lv[i, 2])
            if reliability:     # direction and confidence above use the model's own band, as calibrated
                p10, p90 = widen_band(reliability, t, h, p10, float(lv[i, 1]), p90, mkey)
            drv = drivers(contrib.loc[idx]) if (contrib is not None and not fb_row) else []
            names = market_names.get(int(r["group_id"]), {"en": str(r["group_id"])})
            row = {"group_id": int(r["group_id"]), "issue_date": r["feature_date"],
                   "target_date": r["feature_date"] + pd.Timedelta(days=h), "horizon": h, "target": t,
                   "model": "persistence" if fb_row else m.name, "base": base, "p10": p10, "p50": lv[i, 1], "p90": p90, **d,
                   "drivers": drv}
            if t == "price":
                row["summary"] = {lang: summary(names, h, p10, lv[i, 1], p90, d, drv, lang, crop) for lang in LANGS}
            rows.append(row)
    return pd.DataFrame(rows)
