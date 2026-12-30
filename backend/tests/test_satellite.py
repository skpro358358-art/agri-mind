from datetime import UTC, date

import httpx

from app.api.satellite import district_series, window_index
from app.connectors import sentinel as S
from app.pipeline.satellite import grid_start

SAMPLE = {"data": [
    {"interval": {"from": "2026-11-27T00:00:00Z", "to": "2026-12-07T00:00:00Z"},
     "outputs": {"ndvi": {"bands": {"B0": {"stats": {"min": -0.1, "max": 0.8, "mean": 0.41, "stDev": 0.12,
                                                       "sampleCount": 40000, "noDataCount": 10000}}}}}},
    {"interval": {"from": "2026-12-07T00:00:00Z", "to": "2026-12-17T00:00:00Z"},
     "outputs": {"ndvi": {"bands": {"B0": {"stats": {"mean": "NaN", "sampleCount": 40000, "noDataCount": 40000}}}}}},
], "status": "OK"}


def test_parse_counts_clear_pixels_and_skips_nan():
    rows = S.parse(SAMPLE)
    assert rows[0].mean == 0.41 and rows[0].valid_px == 30000 and rows[0].total_px == 40000
    assert rows[1].mean is None and rows[1].valid_px == 0


def test_body_is_a_10km_box_with_cloud_mask():
    b = S.request_body(20.1, 74.0, date(2026, 1, 1), date(2026, 12, 31))
    x0, y0, x1, y1 = b["input"]["bounds"]["bbox"]
    assert round(x1 - x0, 3) == 0.09 and round(y1 - y0, 3) == 0.09
    assert b["aggregation"]["aggregationInterval"]["of"] == "P10D"
    assert "SCL" in b["aggregation"]["evalscript"] and b["input"]["data"][0]["type"] == "sentinel-2-l2a"


def test_connector_gets_token_once_and_falls_back_to_other_path():
    calls = []

    def handler(req: httpx.Request):
        calls.append(str(req.url))
        if "openid-connect/token" in str(req.url):
            assert b"client_credentials" in req.content
            return httpx.Response(200, json={"access_token": "t", "expires_in": 600})
        assert req.headers["Authorization"] == "Bearer t"
        if str(req.url).endswith("/statistics/v1"):
            return httpx.Response(404)
        return httpx.Response(200, json=SAMPLE)

    sc = S.SentinelConnector("id", "secret", httpx.Client(transport=httpx.MockTransport(handler)))
    sc.ndvi(20, 74, date(2026, 1, 1), date(2026, 1, 31))
    sc.ndvi(20, 74, date(2026, 2, 1), date(2026, 2, 28))
    assert sum("token" in c for c in calls) == 1
    assert calls[-1].endswith("/api/v1/statistics")       # remembered the path that worked


def test_windows_line_up_across_years():
    assert grid_start(date(2026, 12, 26)) == date(2026, 12, 17)
    assert window_index(date(2025, 3, 2)) == window_index(date(2024, 3, 2)) == 6


def test_district_series_weights_by_clear_pixels():
    d = date(2026, 12, 7)
    ser = district_series([(d, 0.5, 100, 100), (d, 0.2, 300, 1000), (d, None, 0, 900)])
    mean, clear = ser[d]
    assert round(mean, 3) == round((0.5 * 100 + 0.2 * 300) / 400, 3) and round(clear, 2) == 0.2


def test_skips_without_keys(monkeypatch, capsys):
    from app.pipeline import satellite
    monkeypatch.delenv("CDSE_CLIENT_ID", raising=False)
    satellite.main()
    assert "skipped" in capsys.readouterr().out


def test_s1_body_and_water_parse():
    b = S.request_body(20, 74, date(2025, 1, 1), date(2025, 12, 31), data=S.S1_DATA, evalscript=S.EVALSCRIPT_S1)
    d = b["input"]["data"][0]
    assert d["type"] == "sentinel-1-grd" and d["processing"]["orthorectify"] is True
    assert "-18.0" in b["aggregation"]["evalscript"]
    rows = S.parse({"data": [{"interval": {"from": "2025-09-28", "to": "2025-10-08"},
                              "outputs": {"water": {"bands": {"B0": {"stats": {"mean": 0.07, "sampleCount": 100, "noDataCount": 0}}}}}}]},
                   "water")
    assert rows[0].mean == 0.07 and rows[0].valid_px == 100


def test_plan_caps_history_and_refreshes_once_a_day():
    from datetime import datetime, timedelta

    from app.pipeline import satellite as P
    now = datetime(2026, 12, 26, 12, tzinfo=UTC)
    pts = [(i, f"p{i}", 20.0, 74.0) for i in range(1, 20)]
    todo = P.plan(pts, {}, {}, date(2026, 12, 26), now)
    fresh = [t for t in todo if t[3] == date(2026, 11, 7)]
    assert len(fresh) == 19 and len(todo) == P.HISTORY_PER_RUN + 19          # history (incl. this year) capped at 40
    full = {i: set(range(2019, 2027)) for i in range(1, 20)}
    jan1 = {i: date(2026, 1, 1) for i in range(1, 20)}
    recent = {i: now - timedelta(hours=3) for i in range(1, 20)}
    assert P.plan(pts, full, recent, date(2026, 12, 26), now, jan1) == []      # fetched 3 h ago: nothing to do
    stale = {i: now - timedelta(hours=21) for i in range(1, 20)}
    again = P.plan(pts, full, stale, date(2026, 12, 26), now, jan1)
    assert len(again) == 19 and again[0][3] == date(2026, 11, 7)              # window start, not mid-window


def test_water_block_flags_extra_water_against_usual():
    from datetime import date as D

    from app.api.satellite import water_block
    rows = []
    for y, share in ((2023, 0.02), (2024, 0.03), (2025, 0.025)):     # usual 2.5%; 9% is +6.5 points and 3.6x
        rows.append((D(y, 9, 28), D(y, 10, 8), share, 1000, 1000))
    rows.append((D(2026, 9, 28), D(2026, 10, 8), 0.09, 800, 1000))
    rows.append((D(2026, 10, 8), D(2026, 10, 18), None, 0, 1000))          # no radar pass: ignored
    w = water_block(rows)
    assert w["latest"]["from"] == "2026-09-28" and w["latest"]["usual_pct"] == 2.5 and w["latest"]["extra_pp"] == 6.5
    assert w["latest"]["flag"] and len(w["flagged"]) == 1
    assert water_block([(D(2026, 1, 1), D(2026, 1, 11), None, 0, 10)]) is None


def test_water_flag_needs_twice_usual_and_three_years():
    from datetime import date as D

    from app.api.satellite import water_block
    base = [(D(y, 1, 1), D(y, 1, 11), 0.02, 100, 100) for y in (2023, 2024, 2025)]
    assert not water_block(base + [(D(2026, 1, 1), D(2026, 1, 11), 0.035, 100, 100)])["latest"]["flag"]   # +1.5 but 1.75x
    assert water_block(base + [(D(2026, 1, 1), D(2026, 1, 11), 0.045, 100, 100)])["latest"]["flag"]
    two = base[1:] + [(D(2026, 1, 1), D(2026, 1, 11), 0.09, 100, 100)]
    assert not water_block(two)["latest"]["flag"]                                                       # only 2 years


def test_plan_fills_this_year_before_refresh_window():
    from datetime import datetime

    from app.pipeline import satellite as P
    now = datetime(2026, 12, 26, 12, tzinfo=UTC)
    pts = [(1, "p1", 20.0, 74.0)]
    full = {1: set(range(2019, 2027))}
    todo = P.plan(pts, full, {1: now}, date(2026, 12, 26), now, {1: date(2026, 11, 7)})
    assert todo == [(1, 20.0, 74.0, date(2026, 1, 1), date(2026, 11, 6))]
    assert P.plan(pts, full, {1: now}, date(2026, 12, 26), now, {1: date(2026, 1, 1)}) == []


def test_district_map_file_and_endpoint():
    import json

    from fastapi.testclient import TestClient

    from app.api.satellite import GEO_DIR, district_map
    from app.main import app

    doc = json.loads((GEO_DIR / "districts-MH.json").read_text(encoding="utf-8"))
    names = {d["name"] for d in doc["districts"]}
    assert {"Nashik", "Pune", "Solapur", "Ahilyanagar"} <= names and len(names) == 35   # Census 2011, renamed ones current
    assert all(d["d"].startswith("M") and d["d"].endswith("Z") for d in doc["districts"])
    assert 0 < doc["height"] and doc["width"] == 1000 and "CC BY 2.5" in doc["source"]
    assert district_map("mh")["state"] == "MH"
    c = TestClient(app)
    tg = c.get("/v1/geo/districts/TG").json()                 # Telangana's districts are in Telangana, not AP
    assert "Hyderabad" in {d["name"] for d in tg["districts"]}
    assert "Hyderabad" not in {d["name"] for d in c.get("/v1/geo/districts/AP").json()["districts"]}
    assert "Vijayapura" in {d["name"] for d in c.get("/v1/geo/districts/KA").json()["districts"]}   # renamed
    assert len(list(GEO_DIR.glob("districts-*.json"))) >= 30
    assert c.get("/v1/geo/districts/XX").status_code == 404
