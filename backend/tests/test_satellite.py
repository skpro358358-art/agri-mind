from datetime import date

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
