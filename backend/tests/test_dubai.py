"""Dubai outlook: the elasticity method on synthetic series with a known answer."""
from datetime import date

import numpy as np

from app.exports.dubai import _months_between, elasticity, walk_forward


def test_elasticity_recovers_known_value():
    rng = np.random.default_rng(1)
    lx = np.cumsum(rng.normal(0, 0.15, 60)) + 7
    ly = 0.5 * lx + rng.normal(0, 0.01, 60)
    assert abs(elasticity(ly, lx, 59, 1) - 0.5) < 0.05
    assert abs(elasticity(ly, lx, 59, 3) - 0.5) < 0.05
    assert elasticity(ly, lx, 5, 1) is None            # too little history


def test_walk_forward_beats_repeating_last_price_when_linked():
    rng = np.random.default_rng(2)
    lx = np.cumsum(rng.normal(0, 0.2, 80)) + 7
    ly = 0.5 * lx + rng.normal(0, 0.02, 80)
    wf = walk_forward(ly, lx, 2)
    assert wf["n"] > 40 and wf["mape_pct"] < wf["naive_mape_pct"] and wf["lo"] < 0 < wf["hi"]


def test_months_between():
    assert _months_between(date(2026, 8, 1), date(2027, 1, 1)) == 5
