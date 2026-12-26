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
    assert [(h["crop_year"], h["release"]) for h in s["history"]][-4:] == [
        ("2024-25", "final"), ("2025-26", "AE1"), ("2025-26", "AE2"), ("2025-26", "AE3")]
    assert s["history"][0] == {"crop_year": "2021-22", "release": "final", "release_date": "", "area_lakh_ha": None,
                               "production_lakh_t": 316.87}
    assert [h["production_lakh_t"] for h in s["state_history"]["MH"]] == [136.69, 120.33, 86.02, 135.58, 114.63]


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


def test_cold_storage_totals_add_up():
    from app.api.supply import cold_storage
    c = cold_storage()
    assert c["year"] == 2024 and c["india_lakh_t"] == 397.08
    assert round(sum(x["capacity_lakh_t"] for x in c["states"]), 0) == 397
    assert c["states"][0]["geo"] == "UP"


class _Cur:
    def __init__(self, rows):
        self.rows, self.q = rows, None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, args):
        assert "partner_iso3 = 'WLD'" in sql            # never add the per-country rows on top of the world total
        self.q, self.imp = args, "'IMPORT'" in sql

    def fetchone(self):
        if self.imp:
            return (0.2, 12) if self.q[1] == "2022-07-01" else (None, 0)
        return self.rows.get(self.q[1], (None, 0, None))


class _Conn:
    def __init__(self, rows):
        self.rows = rows

    def cursor(self):
        return _Cur(self.rows)


def test_onion_balance_lines_are_labelled_and_residual_not_forced():
    from datetime import date

    from app.api.supply import balance
    b = balance(_Conn({"2022-07-01": (26.95, 12, date(2023, 6, 1)), "2025-07-01": (10.0, 5, date(2025, 11, 1))}))
    y = {x["crop_year"]: x for x in b["years"]}
    lines = {l["key"]: l for l in y["2022-23"]["lines"]}
    assert lines["production"]["status"] == "verified" and lines["exports"]["status"] == "verified"
    assert lines["losses"]["status"] == "estimated" and lines["household"]["status"] == "estimated"
    assert lines["losses"]["lakh_t"] == round(302.08 * 0.0727, 2)
    assert lines["imports"]["lakh_t"] == 0.2 and lines["imports"]["status"] == "verified"
    assert lines["other"]["lakh_t"] == round(302.08 + 0.2 - 26.95 - lines["losses"]["lakh_t"] - 193.61, 2)
    part = {l["key"]: l for l in y["2025-26"]["lines"]}
    assert part["exports"]["status"] == "partial" and part["exports"]["months"] == 5
