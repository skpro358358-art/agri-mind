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


def test_production_feature_uses_only_released_estimates():
    from app.features.build import production_features
    est = pd.DataFrame([
        {"crop_year": "2022-23", "release": "final", "release_date": "2024-03-07", "production_lakh_t": "302.08"},
        {"crop_year": "2023-24", "release": "AE1", "release_date": "2024-03-07", "production_lakh_t": "254.73"},
        {"crop_year": "2023-24", "release": "AE3", "release_date": None, "production_lakh_t": "242.44"},
        {"crop_year": "2024-25", "release": "final", "release_date": "2026-03-17", "production_lakh_t": "307.67"}])
    d = pd.DatetimeIndex(["2024-03-06", "2024-03-07", "2025-01-01", "2026-03-17"])
    f = production_features(d, est)["prod_estimate_yoy"]
    assert pd.isna(f.iloc[0])                                   # nothing released yet
    assert round(f.iloc[1], 3) == round(254.73 / 302.08 - 1, 3)
    assert round(f.iloc[2], 3) == round(242.44 / 302.08 - 1, 3)  # undated AE3 assumed out by 31 Dec 2024
    assert round(f.iloc[3], 3) == round(307.67 / 242.44 - 1, 3)


def test_district_seed_rows_have_sources_and_stage():
    with open(SEED / "district_crop_stats.csv", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert rows and all(r["source_url"].startswith("https://") and r["stage"] for r in rows)
    assert {r["crop_year"] for r in rows if r["source_key"] == "des_apy"} == {"2003-04"}
