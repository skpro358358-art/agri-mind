"""Crop supply estimates: newest release vs last year's final figure, states sorted by production."""
from fastapi.testclient import TestClient

from app.api.supply import summary
from app.main import app


def test_onion_latest_vs_last_year():
    s = summary("onion")
    n = s["national"]
    assert (s["crop_year"], n["release"]) == ("2025-26", "AE3")
    assert n["production_lakh_t"] == 288.96 and n["prev_production_lakh_t"] == 307.67
    assert n["production_change_pct"] == -6.1
    assert s["states"][0]["name"] == "Maharashtra" and s["states"][0]["production_change_pct"] == -15.5
    assert [h["release"] for h in s["history"]] == ["final", "AE1", "AE2", "AE3"]


def test_newest_release_wins_and_unknown_crop(tmp_path):
    (tmp_path / "states.csv").write_text("code,name,aliases\nMH,Maharashtra,\n")
    (tmp_path / "hort_estimates.csv").write_text(
        "crop,geo,crop_year,release,release_date,area_lakh_ha,production_lakh_t,source_url\n"
        "garlic,IN,2025-26,AE1,2026-03-01,,10,x\ngarlic,IN,2025-26,AE2,2026-06-01,,12,x\n"
        "garlic,IN,2024-25,AE3,2025-11-01,,9,x\ngarlic,IN,2024-25,final,2026-03-01,,8,x\n")
    n = summary("garlic", tmp_path)["national"]
    assert (n["release"], n["production_lakh_t"], n["prev_production_lakh_t"], n["production_change_pct"]) == ("AE2", 12, 8, 50.0)
    assert TestClient(app).get("/v1/supply/onion").status_code == 200
    assert TestClient(app).get("/v1/supply/rice").status_code == 404
