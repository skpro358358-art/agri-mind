"""Up / Down / Stable with a probability, derived from the forecast quantiles.

The predicted distribution of the log change is approximated by a piecewise-linear CDF through
(P10, 0.1), (P50, 0.5), (P90, 0.9), extended linearly into the tails. "Stable" means within ±3%.
The label follows the P50 (same rule the backtest scores), and confidence = the probability the forecast
distribution puts on that label. Below 0.5 the app must say "low confidence".
"""
from __future__ import annotations

import numpy as np

STABLE_BAND = 0.03
LOW_CONFIDENCE = 0.5


def classify(log_change: np.ndarray, band: float = STABLE_BAND) -> np.ndarray:
    lc = np.asarray(log_change, dtype=float)
    return np.where(lc > np.log1p(band), "UP", np.where(lc < np.log1p(-band), "DOWN", "STABLE"))


def _cdf(x: float, q10: float, q50: float, q90: float) -> float:
    xs, ps = [q10, q50, q90], [0.1, 0.5, 0.9]
    eps = 1e-9
    if x <= q10:
        slope = 0.4 / max(q50 - q10, eps)
        return max(0.0, 0.1 - (q10 - x) * slope)
    if x >= q90:
        slope = 0.4 / max(q90 - q50, eps)
        return min(1.0, 0.9 + (x - q90) * slope)
    return float(np.interp(x, xs, ps))


def direction(base: float, p10: float, p50: float, p90: float, band: float = STABLE_BAND) -> dict:
    """Levels in, label + probabilities out."""
    q = [np.log(v / base) for v in (p10, p50, p90)]
    up_t, dn_t = np.log1p(band), np.log1p(-band)
    p_up = 1 - _cdf(up_t, *q)
    p_down = _cdf(dn_t, *q)
    p_stable = max(0.0, 1 - p_up - p_down)
    probs = {"UP": p_up, "DOWN": p_down, "STABLE": p_stable}
    label = str(classify(np.array([q[1]]), band)[0])
    conf = probs[label]
    return {"direction": label, "confidence": round(conf, 3), "low_confidence": conf < LOW_CONFIDENCE,
            "probs": {k: round(v, 3) for k, v in probs.items()}}
