"""Calibrate Up/Down/Stable confidence against what actually happened in the backtest.

`direction()` turns the P10/P50/P90 band into a probability for the label. The band itself is calibrated for
coverage, but that does not make the label probability honest: on real onion data (Dec 2026) the 14-day model
said "Up, 85-96%" for most markets while its backtest direction accuracy was 52%.

So for each target x horizon we take the champion's backtest forecasts, recompute the stated confidence, check
whether the label came true, and fit an isotonic (monotone) map stated -> observed hit rate. Live forecasts
show the mapped value. Stated confidence is kept as `raw_confidence` for audit.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from app.ml.direction import STABLE_BAND, classify

MIN_ROWS = 500
# Band calibration (proposal rev. 2, section 1.3). Each edge of the 80% band is moved out by a fixed margin on the log
# scale (never in, at most BAND_MAX_ADD = x1.5), so that the band holds about 80% of prices on forecast dates it was
# NOT fitted to. In the Dec 2026 onion backtest, coverage swung from 34% to 99% between forecast dates (all markets
# move together), so a margin fitted on all dates at once held only 74% at 15-30 days on the latest dates.
#   1. the margin is the q-quantile of past misses beyond each edge; q is the smallest value in BAND_QS for which an
#      expanding-window check (fit on dates before each inner date, test on that date) averages >= BAND_TARGET%;
#   2. that is checked once on the last BAND_HOLDOUT forecast dates, which the choice of q never saw ("holdout");
#   3. the margin served is then fitted on all dates with the same q.
BAND_TARGET = 80.0
BAND_MAX_ADD = 0.405
BAND_HOLDOUT = 3
BAND_INNER_FIRST = 2          # inner check starts at the 3rd forecast date (needs two dates before it to fit on)
BAND_QS = tuple(round(0.85 + 0.005 * i, 3) for i in range(29))     # 0.85 .. 0.99
# Multi-day calls above ~85% rest on very few independent episodes: in the Dec 2026 onion backtest, 14-day calls
# stated >= 95% were right 92-94% of the time, but nearly all came from two windows (late Dec 2024, Apr 2026)
# where every market moved together. Two episodes can't support "92%" to a farmer, so we cap until history grows.
MAX_MULTI_DAY = 0.85


def _cdf_vec(x: np.ndarray, q10: np.ndarray, q50: np.ndarray, q90: np.ndarray) -> np.ndarray:
    """Vectorised version of direction._cdf (same piecewise-linear CDF, same tails)."""
    eps = 1e-9
    lo = np.maximum(0.0, 0.1 - (q10 - x) * 0.4 / np.maximum(q50 - q10, eps))
    hi = np.minimum(1.0, 0.9 + (x - q90) * 0.4 / np.maximum(q90 - q50, eps))
    mid_lo = 0.1 + (x - q10) * 0.4 / np.maximum(q50 - q10, eps)
    mid_hi = 0.5 + (x - q50) * 0.4 / np.maximum(q90 - q50, eps)
    return np.where(x <= q10, lo, np.where(x >= q90, hi, np.where(x <= q50, mid_lo, mid_hi)))


def stated_confidence(pred: pd.DataFrame, band: float = STABLE_BAND) -> pd.DataFrame:
    """pred: backtest rows (base, actual, p10, p50, p90). Adds label, conf (as direction() states it) and hit."""
    g = pred[(pred["actual"] > 0) & (pred["base"] > 0) & pred[["p10", "p50", "p90"]].notna().all(axis=1)].copy()
    b = g["base"].values
    q10, q50, q90 = (np.log(g[c].values / b) for c in ("p10", "p50", "p90"))
    up_t, dn_t = np.log1p(band), np.log1p(-band)
    p_up = 1 - _cdf_vec(np.full_like(q50, up_t), q10, q50, q90)
    p_dn = _cdf_vec(np.full_like(q50, dn_t), q10, q50, q90)
    p_st = np.clip(1 - p_up - p_dn, 0, None)
    g["label"] = classify(q50, band)
    g["conf"] = np.select([g["label"] == "UP", g["label"] == "DOWN"], [p_up, p_dn], p_st)
    actual = classify(np.log(g["actual"].values / b), band)
    g["hit"] = (actual == g["label"].values).astype(float)
    g["p_up"], g["p_down"] = p_up, p_dn
    g["was_up"], g["was_down"] = (actual == "UP").astype(float), (actual == "DOWN").astype(float)
    return g


def _fit_one(g: pd.DataFrame) -> dict | None:
    from sklearn.isotonic import IsotonicRegression
    s = stated_confidence(g)
    if len(s) < MIN_ROWS:
        return None

    def iso(x, y):
        ir = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip").fit(x, y)
        return {"x": [round(float(v), 4) for v in ir.X_thresholds_], "y": [round(float(v), 4) for v in ir.y_thresholds_]}
    e = {**iso(s["conf"], s["hit"]), "n": len(s), "accuracy": round(float(s["hit"].mean()), 4),
         # probability of a rise / a fall (beyond the +-3% "stable" band), each mapped to how often it happened
         "up": iso(s["p_up"], s["was_up"]), "down": iso(s["p_down"], s["was_down"])}
    b = band_scales(g)
    if b:
        e["band"] = b
    return e


def fit(pred: pd.DataFrame, champions: pd.DataFrame) -> dict:
    """{target: {horizon: {"x": [...], "y": [...], "n": int, "accuracy": float, "band": {...}}}} for each champion.
    Where the champion is a model, "no change" is fitted too, under "<horizon>/persistence", for the markets that are
    served "no change" by the per-market rule (app.ml.skill.market_gate)."""
    out: dict = {}
    for r in champions.itertuples():
        sel = (pred["target"] == r.target) & (pred["horizon"] == r.horizon)
        e = _fit_one(pred[sel & (pred["model"] == r.champion)])
        if e:
            out.setdefault(r.target, {})[str(int(r.horizon))] = e
        if r.champion != "persistence":
            e = _fit_one(pred[sel & (pred["model"] == "persistence")])
            if e:
                out.setdefault(r.target, {})[f"{int(r.horizon)}/persistence"] = e
    return out


def _entry(rel: dict | None, target: str, horizon: int, model: str | None = None) -> dict | None:
    """The fitted entry for the served champion, or for another model (e.g. "persistence") if given."""
    key = str(int(horizon)) if model is None else f"{int(horizon)}/{model}"
    return (rel or {}).get(target, {}).get(key)


def _margins(g: pd.DataFrame, q: float) -> tuple[float, float]:
    d = np.log(g["actual"] / g["p50"])
    wl = np.log(g["p50"] / g["p10"]).clip(lower=1e-6)
    wu = np.log(g["p90"] / g["p50"]).clip(lower=1e-6)
    return (float(np.clip(np.quantile(-d - wl, q), 0.0, BAND_MAX_ADD)),
            float(np.clip(np.quantile(d - wu, q), 0.0, BAND_MAX_ADD)))


def _cover(g: pd.DataFrame, lo: float = 0.0, hi: float = 0.0) -> float:
    return float(100 * ((g["actual"] >= g["p10"] * np.exp(-lo)) & (g["actual"] <= g["p90"] * np.exp(hi))).mean())


def band_scales(g: pd.DataFrame) -> dict:
    """g: backtest rows of one model x target x horizon (origin, actual, p10, p50, p90)."""
    g = g[(g["actual"] > 0) & (g["p10"] > 0) & (g["p50"] > 0) & (g["p90"] > 0)]
    if len(g) < MIN_ROWS:
        return {}
    origins = sorted(g["origin"].unique()) if "origin" in g else []
    n = len(origins)
    if n >= BAND_INNER_FIRST + BAND_HOLDOUT + 1:
        inner = origins[BAND_INNER_FIRST:n - BAND_HOLDOUT]

        def inner_cover(q):
            return float(np.mean([_cover(g[g["origin"] == o], *_margins(g[g["origin"] < o], q)) for o in inner]))
        q = next((q for q in BAND_QS if inner_cover(q) >= BAND_TARGET), BAND_QS[-1])
        cut = origins[n - BAND_HOLDOUT]
        held = g[g["origin"] >= cut]
        hold = {"coverage_holdout_before": round(_cover(held), 1),
                "coverage_holdout": round(_cover(held, *_margins(g[g["origin"] < cut], q)), 1),
                "inner_coverage": round(inner_cover(q), 1), "holdout_dates": BAND_HOLDOUT}
    else:                         # too few forecast dates for an out-of-time check: plain 10% per edge
        q, hold = 0.9, {}
    lo_add, hi_add = _margins(g, q)
    return {"lo_add": round(lo_add, 4), "hi_add": round(hi_add, 4), "q": q, "coverage_before": round(_cover(g), 1),
            "coverage_after": round(_cover(g, lo_add, hi_add), 1), **hold}


def widen(rel: dict | None, target: str, horizon: int, p10: float, p50: float, p90: float,
          model: str | None = None) -> tuple[float, float]:
    """Calibrated P10/P90 for display; unchanged where the backtest needed no widening."""
    b = (_entry(rel, target, horizon, model) or {}).get("band")
    if not b or "hi_add" not in b or p10 <= 0 or p50 <= 0 or p90 <= 0:
        return p10, p90
    return p10 * float(np.exp(-b["lo_add"])), p90 * float(np.exp(b["hi_add"]))


def table(pred: pd.DataFrame, champions: pd.DataFrame, bins=(0, .2, .4, .6, .8, 1.0001)) -> pd.DataFrame:
    """Stated vs observed, by confidence bucket, for the report."""
    rows = []
    for r in champions.itertuples():
        g = pred[(pred["model"] == r.champion) & (pred["target"] == r.target) & (pred["horizon"] == r.horizon)]
        s = stated_confidence(g)
        if s.empty:
            continue
        s["bucket"] = pd.cut(s["conf"], bins, right=False)
        for b, x in s.groupby("bucket", observed=True):
            rows.append({"target": r.target, "horizon": int(r.horizon), "model": r.champion,
                         "stated": f"{b.left:.0%}-{min(b.right, 1):.0%}", "n": len(x),
                         "mean_stated": round(x["conf"].mean(), 3), "observed": round(x["hit"].mean(), 3)})
    return pd.DataFrame(rows)


def apply(rel: dict | None, target: str, horizon: int, conf: float, model: str | None = None) -> float:
    m = _entry(rel, target, horizon, model)
    if not m:
        return conf
    c = float(np.interp(conf, m["x"], m["y"]))
    return min(c, MAX_MULTI_DAY) if horizon >= 7 else c


def apply_probs(rel: dict | None, target: str, horizon: int, p_up: float, p_down: float,
                model: str | None = None) -> tuple[float, float] | None:
    """Calibrated chance of a rise and of a fall; None when the backtest had no mapping (no number is shown then)."""
    m = _entry(rel, target, horizon, model)
    if not m or "up" not in m:
        return None
    up = float(np.interp(p_up, m["up"]["x"], m["up"]["y"]))
    dn = float(np.interp(p_down, m["down"]["x"], m["down"]["y"]))
    if horizon >= 7:
        up, dn = min(up, MAX_MULTI_DAY), min(dn, MAX_MULTI_DAY)
    tot = up + dn
    if tot > 1:                       # two separate maps can add past 100%: scale back, keep their ratio
        up, dn = up / tot, dn / tot
    return round(up, 3), round(dn, 3)


def save(rel: dict, path: Path) -> None:
    path.write_text(json.dumps(rel, indent=1))


def load(path: Path) -> dict | None:
    return json.loads(path.read_text()) if path.exists() else None
