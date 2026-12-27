"""Stage B (proposal rev. 2): government stock account, logistics movements, storage figures."""
import csv
from datetime import date
from pathlib import Path

import pandas as pd

from app.est.stock_g import account, balance_on, season_of

SEED = Path(__file__).resolve().parents[2] / "data/seed"


def _rows(items):
    return pd.DataFrame([{"season": s, "agency": a, "event": e, "status": st, "quantity_t": q, "as_of": d, "key": k}
                         for s, a, e, st, q, d, k in items])


PROC = _rows([
    ("2023-24", "NAFED", "PROCUREMENT", "actual", 150000, "2023-07-31", "n"),
    ("2023-24", "NCCF", "PROCUREMENT", "actual", 150000, "2023-07-31", "c"),
    ("2023-24", "NAFED+NCCF", "TARGET", "announced", 700000, "2023-11-04", "t"),          # a target is never stock
    ("2023-24", "NAFED+NCCF", "PROCUREMENT", "actual", 506000, "2023-11-04", "both"),
    ("2023-24", "NAFED", "PROCUREMENT", "actual", 200000, "2023-11-04", "n2"),            # same day: combined wins
    ("2023-24", "NAFED", "LOSS", "actual", 6000, "2024-01-15", "loss"),
])
STOCK = _rows([
    ("2023-24", "DoCA", "RELEASE_START", "completed", None, "2023-08-11", "start"),
    ("2023-24", "DoCA", "RELEASED", "completed", 100000, "2023-12-20", "rel"),
    ("2023-24", "DoCA", "RELEASED", "planned", 999999, "2023-12-25", "plan"),             # planned is not released
])


def test_account_adds_agencies_uses_combined_and_ignores_targets():
    a = {r["month"].isoformat()[:7]: r for r in account(PROC, STOCK, today=date(2026, 12, 27))}
    assert "2023-06" not in a and a["2023-07"]["procured_cum_t"] == 300000            # NAFED + NCCF, same date
    assert a["2023-11"]["procured_cum_t"] == 506000                                   # combined row, not 706000
    assert a["2023-12"]["released_cum_t"] == 100000 and a["2023-12"]["closing_t"] == 406000
    assert a["2024-01"]["lost_t"] == 6000 and a["2024-01"]["closing_t"] == 400000
    assert a["2024-03"]["closing_t"] == 400000 and "2024-04" not in a                 # season ends in March
    assert all(r["status"] == "reported_balance" for r in a.values())
    assert a["2023-08"]["inputs"]["release_started"] and not a["2023-08"]["inputs"]["release_reported"]
    assert a["2023-12"]["inputs"]["release_reported"]
    for m in a.values():                                                               # flows add up month to month
        assert round(m["opening_t"] + m["procured_t"] - m["released_t"] - m["lost_t"], 1) == m["closing_t"]


def test_account_has_no_future_months():
    p = _rows([("2026-27", "NAFED+NCCF", "PROCUREMENT", "actual", 121000, "2026-08-26", "x")])
    rows = account(p, STOCK.iloc[0:0], today=date(2026, 12, 27))
    assert rows[-1]["month"] == date(2026, 12, 1)


def test_balance_uses_only_figures_dated_before_the_day():
    d = pd.DatetimeIndex(["2023-07-30", "2023-07-31", "2023-12-19", "2023-12-20", "2024-04-01"])
    b = balance_on(PROC, STOCK, d).tolist()
    assert b == [0.0, 300000.0, 506000.0, 406000.0, 0.0]
    assert season_of(date(2024, 3, 31)) == "2023-24" and season_of(date(2024, 4, 1)) == "2024-25"


def _keys():
    with open(SEED / "source_reliability.csv", encoding="utf-8") as fh:
        return {r["source_key"] for r in csv.DictReader(fh)}


def test_logistics_seed_is_sourced():
    keys = _keys()
    with open(SEED / "logistics_flows.csv", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) >= 10
    for r in rows:
        assert r["source_url"].startswith("https://") and r["source_key"] in keys
        assert r["status"] in {"arrived", "dispatched", "planned", "cumulative"}
        assert r["kind"] in {"RAIL_RAKE", "RAIL_SEASON", "ROAD_SEASON"} and float(r["quantity_t"]) > 0
        assert season_of(date.fromisoformat(r["event_date"])) == r["season"] or r["status"] == "cumulative"


def test_storage_seed_keeps_capacity_apart_from_stock():
    keys = _keys()
    with open(SEED / "storage_capacity.csv", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) >= 5
    for r in rows:
        assert r["source_url"].startswith("https://") and r["source_key"] in keys
        assert r["measure"] in {"capacity", "capacity_added", "capacity_planned", "quantity_stored"}
        assert r["status"] in {"reported", "planned"}
    assert any(r["measure"] == "quantity_stored" for r in rows)


def test_new_input_starts_switched_off():
    from app.ml.dataset import DISABLED_FEATURES
    assert "buffer_left_lmt" in DISABLED_FEATURES
