import csv
from datetime import date
from pathlib import Path

import pandas as pd

from app.api.gov import seasons
from app.features.build import buffer_features

SEED = Path(__file__).resolve().parents[2] / "data/seed"


def test_seed_rows_are_sourced_and_statuses_valid():
    with open(SEED / "gov_buffer.csv", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    with open(SEED / "source_reliability.csv", encoding="utf-8") as fh:
        keys = {r["source_key"] for r in csv.DictReader(fh)}
    assert len(rows) >= 35
    for r in rows:
        assert r["source_url"].startswith("https://") and r["source_key"] in keys
        allowed = {"announced", "actual", "estimate"} if r["table"] == "procurement" else \
            {"announced", "planned", "completed", "actual", "estimate"}
        assert r["status"] in allowed
        assert not (r["event"] == "TARGET" and r["status"] != "announced")        # a target is never "actual"
    assert len({(r["table"], r["season"], r["agency"], r["event"], r["as_of"], r["status"]) for r in rows}) == len(rows)


def test_buffer_feature_no_lookahead_and_agencies_add():
    b = pd.DataFrame([{"season": "2023-24", "as_of": "2023-07-31", "quantity_t": 150000},
                      {"season": "2023-24", "as_of": "2023-07-31", "quantity_t": 150000},
                      {"season": "2023-24", "as_of": "2023-11-04", "quantity_t": 506000}])
    d = pd.DatetimeIndex(["2023-07-30", "2023-08-01", "2023-11-04", "2024-03-31", "2024-04-01"])
    f = buffer_features(d, b)["buffer_procured_lmt"].tolist()
    assert f == [0.0, 3.0, 5.06, 5.06, 0.0]          # new season from 1 April starts at zero


def test_seasons_keep_targets_apart_and_label_estimate():
    proc = [
        {"season": "2026-27", "agency": "NAFED+NCCF", "event": "TARGET", "status": "announced", "quantity_t": 200000,
         "price": None, "price_unit": None, "as_of": date(2026, 4, 1), "description": "t", "source_url": "https://a",
         "source_key": "press"},
        {"season": "2026-27", "agency": "NAFED+NCCF", "event": "PROCUREMENT", "status": "actual", "quantity_t": 121000,
         "price": None, "price_unit": None, "as_of": date(2026, 8, 26), "description": "p", "source_url": "https://b",
         "source_key": "press"}]
    stock = [{"season": "2026-27", "agency": "NAFED+NCCF", "event": "RELEASED", "status": "completed", "quantity_t": 4000,
              "price": None, "price_unit": None, "as_of": date(2026, 9, 6), "description": "r", "source_url": "https://c",
              "source_key": "press"}]
    s = seasons(proc, stock, {"press": "medium"})[0]
    assert s["target"]["status"] == "announced" and s["target"]["value"] == 200000
    assert s["procured"]["value"] == 121000 and s["procured"]["confidence"] == "medium"
    assert s["left_estimate"]["value"] == 117000 and s["left_estimate"]["status"] == "estimate"
