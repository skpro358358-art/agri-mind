"""Best market snapshot: day 14 and 28 read between trained horizons."""
import math

from app.api.bestmarket import between, read_days


def test_between_is_log_linear_and_hits_endpoints():
    assert math.isclose(between(7, (7, 1000), (15, 1200)), 1000)
    assert round(between(15, (7, 1000), (15, 1200))) == 1200
    v = between(14, (7, 1000), (15, 1200))
    assert 1000 < v < 1200 and math.isclose(v, math.exp(math.log(1000) + 7 / 8 * math.log(1.2)))


def test_read_days_uses_neighbouring_horizons_and_skips_missing():
    fc = {7: {"p10": 900, "p50": 1000, "p90": 1100, "model": "persistence"},
          15: {"p10": 950, "p50": 1200, "p90": 1500, "model": "lightgbm"},
          30: {"p10": 700, "p50": 1100, "p90": 1700, "model": "lightgbm"}}
    d = read_days(fc)
    assert d["7"]["p50"] == 1000 and d["7"]["from_horizons"] == [7] and d["7"]["model"] == "persistence"
    assert d["14"]["from_horizons"] == [7, 15] and 1000 < d["14"]["p50"] < 1200 and d["14"]["model"] == "lightgbm+persistence"
    assert d["28"]["from_horizons"] == [15, 30] and 1100 < d["28"]["p50"] < 1200
    assert d["28"]["p10"] < d["28"]["p50"] < d["28"]["p90"]
    assert set(read_days({7: fc[7]})) == {"7"}               # no 15/30-day forecast: no day 14 or 28
