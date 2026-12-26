"""Open-Meteo weather: historical (ERA5 reanalysis) and 16-day forecast, many points per request.

Verified 2026-12-20:
  archive : https://archive-api.open-meteo.com/v1/archive?latitude=a,b&longitude=x,y&start_date&end_date&daily=...
  forecast: https://api.open-meteo.com/v1/forecast?latitude=..&longitude=..&forecast_days=16&daily=...
With several coordinates the response is a JSON list in the SAME ORDER as the request. Each item's
lat/lon is snapped to the model grid (e.g. 20.1427 -> 20.1406), so we map by position, not coordinates.
Archive data lags real time by about 5 days (recent days come back as null and are skipped, never filled).
Licence: free for non-commercial use. Commercial launch needs an Open-Meteo API plan (or NASA POWER + IMD).
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from app.connectors.http import PoliteClient

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_VARS = ["temperature_2m_max", "temperature_2m_min", "precipitation_sum", "relative_humidity_2m_mean",
                "soil_moisture_0_to_7cm_mean", "et0_fao_evapotranspiration", "wind_speed_10m_max"]
FORECAST_VARS = ["temperature_2m_max", "temperature_2m_min", "precipitation_sum", "precipitation_probability_max"]
FIELD_MAP = {  # Open-Meteo name -> ext.weather_daily column
    "temperature_2m_max": "tmax_c", "temperature_2m_min": "tmin_c", "precipitation_sum": "rain_mm",
    "relative_humidity_2m_mean": "rh_mean", "soil_moisture_0_to_7cm_mean": "soil_moisture",
    "et0_fao_evapotranspiration": "et0_mm", "wind_speed_10m_max": "wind_max_kmh",
    "precipitation_probability_max": "precip_prob",
}
MAX_POINTS_PER_CALL = 50


@dataclass(frozen=True)
class Point:
    name: str
    latitude: float
    longitude: float


@dataclass
class WeatherRecord:
    point: str
    obs_date: date
    issued_on: date
    is_forecast: bool
    values: dict[str, float | None]


def parse(payload, points: Sequence[Point], is_forecast: bool, issued_on: date | None = None) -> list[WeatherRecord]:
    items = payload if isinstance(payload, list) else [payload]
    if len(items) != len(points):
        raise ValueError(f"expected {len(points)} locations, got {len(items)}")
    out = []
    for pt, item in zip(points, items):
        daily = item.get("daily", {})
        for i, ds in enumerate(daily.get("time", [])):
            vals = {FIELD_MAP[k]: (v[i] if i < len(v) else None) for k, v in daily.items() if k in FIELD_MAP}
            if all(v is None for v in vals.values()):
                continue  # not yet available (archive delay)
            d = date.fromisoformat(ds)
            out.append(WeatherRecord(pt.name, d, issued_on if is_forecast else d, is_forecast, vals))
    return out


class OpenMeteoConnector:
    source_code = "openmeteo"

    def __init__(self, client: PoliteClient | None = None, api_key: str | None = None):
        self.client = client or PoliteClient(per_minute=30)
        self.api_key = api_key  # commercial plan: customer-api.open-meteo.com + apikey param

    def _params(self, pts: Sequence[Point], daily: list[str]) -> dict:
        p = {"latitude": ",".join(f"{x.latitude:.5f}" for x in pts),
             "longitude": ",".join(f"{x.longitude:.5f}" for x in pts),
             "daily": ",".join(daily), "timezone": "Asia/Kolkata"}
        if self.api_key:
            p["apikey"] = self.api_key
        return p

    def archive(self, points: Sequence[Point], start: date, end: date) -> list[WeatherRecord]:
        out = []
        for i in range(0, len(points), MAX_POINTS_PER_CALL):
            chunk = points[i:i + MAX_POINTS_PER_CALL]
            params = {**self._params(chunk, ARCHIVE_VARS), "start_date": start.isoformat(), "end_date": end.isoformat()}
            out += parse(self.client.get(ARCHIVE_URL, params=params).json(), chunk, is_forecast=False)
        return out

    def forecast(self, points: Sequence[Point], issued_on: date, days: int = 16) -> list[WeatherRecord]:
        out = []
        for i in range(0, len(points), MAX_POINTS_PER_CALL):
            chunk = points[i:i + MAX_POINTS_PER_CALL]
            params = {**self._params(chunk, FORECAST_VARS), "forecast_days": days}
            out += parse(self.client.get(FORECAST_URL, params=params).json(), chunk, True, issued_on)
        return out


# ------------------------------------------------------------------ geocoding (market coordinates)
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"


def pick_place(results: list[dict], state_name: str, district: str | None) -> dict | None:
    """Best geocoding hit in India: same state required; same district (admin2) preferred; then most populous."""
    def norm(x):
        return " ".join(str(x or "").lower().replace("district", "").split())
    hits = [r for r in results if r.get("country_code") == "IN" and norm(r.get("admin1")) == norm(state_name)]
    if not hits:
        return None
    same = [r for r in hits if district and norm(district) in (norm(r.get("admin2")), norm(r.get("admin3")))]
    pool = same or hits
    return max(pool, key=lambda r: r.get("population") or 0) | {"_district_match": bool(same)}


def geocode(client: PoliteClient, name: str, state_name: str, district: str | None) -> dict | None:
    """Open-Meteo geocoding (GeoNames). Market names often carry 'APMC', '(F&V)' and the like: those are stripped."""
    import re
    q = re.sub(r"\(.*?\)|\bapmc\b|\bmarket( yard)?\b|\bmandi\b|\bkrushi\b|\bsub yard\b", " ", name, flags=re.IGNORECASE)
    q = " ".join(q.replace("-", " ").split())
    if not q:
        return None
    r = client.get(GEOCODE_URL, params={"name": q, "count": 10, "language": "en", "countryCode": "IN"})
    return pick_place(r.json().get("results") or [], state_name, district)
