"""Sentinel-2 NDVI statistics from the Sentinel Hub Statistical API on the Copernicus Data Space Ecosystem (CDSE).

Auth (OAuth client credentials, created in the CDSE dashboard, User settings > OAuth clients):
  POST https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token
       grant_type=client_credentials&client_id=..&client_secret=..   (reuse the token: token requests are rate limited)
Statistics:
  POST https://sh.dataspace.copernicus.eu/statistics/v1   (older docs: /api/v1/statistics; both are tried)
  -> {"data": [{"interval": {"from", "to"}, "outputs": {"ndvi": {"bands": {"B0": {"stats":
        {"min","max","mean","stDev","sampleCount","noDataCount"}}}}}}], "status": "OK"}
The evalscript masks clouds, cloud shadow, cirrus, snow and water with the scene classification (SCL), so the mean is
over clear land only; sampleCount - noDataCount is how many pixels were clear.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import date

import httpx

TOKEN_URL = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
STATS_URLS = ["https://sh.dataspace.copernicus.eu/statistics/v1", "https://sh.dataspace.copernicus.eu/api/v1/statistics"]
HALF_BOX_DEG = 0.045          # ~5 km either side of the town: a 10 x 10 km box of the surrounding farmland
RES_DEG = 0.0005              # ~50 m pixels: enough for an area average, light on processing units

EVALSCRIPT = """//VERSION=3
function setup() {
  return {input: [{bands: ["B04", "B08", "SCL", "dataMask"]}],
          output: [{id: "ndvi", bands: 1, sampleType: "FLOAT32"}, {id: "dataMask", bands: 1}]};
}
function evaluatePixel(s) {
  var ndvi = (s.B08 - s.B04) / (s.B08 + s.B04);
  // SCL 3 shadow, 6 water, 8-9 cloud, 10 cirrus, 11 snow: not clear land
  var clear = [3, 6, 8, 9, 10, 11].indexOf(s.SCL) === -1 ? 1 : 0;
  return {ndvi: [ndvi], dataMask: [s.dataMask * clear * (isFinite(ndvi) ? 1 : 0)]};
}"""


# Sentinel-1 radar sees through cloud. Calm open water reflects the radar away, so its VV backscatter is very low;
# below about -18 dB a pixel is counted as water (a common threshold for flood mapping with Sentinel-1 GRD).
WATER_DB = -18.0
EVALSCRIPT_S1 = """//VERSION=3
function setup() {
  return {input: [{bands: ["VV", "dataMask"]}],
          output: [{id: "water", bands: 1, sampleType: "FLOAT32"}, {id: "dataMask", bands: 1}]};
}
function evaluatePixel(s) {
  var db = 10 * Math.log(Math.max(s.VV, 1e-6)) / Math.LN10;
  return {water: [db < WATER_DB ? 1 : 0], dataMask: [s.dataMask]};
}""".replace("WATER_DB", str(WATER_DB))


@dataclass
class NdviRow:
    date_from: date
    date_to: date
    mean: float | None
    stdev: float | None
    valid_px: int
    total_px: int


def parse(payload: dict, output: str = "ndvi") -> list[NdviRow]:
    """For output "water" the mean is the share of pixels that are water (0-1)."""
    out = []
    for d in payload.get("data", []):
        iv = d.get("interval", {})
        stats = d.get("outputs", {}).get(output, {}).get("bands", {}).get("B0", {}).get("stats", {})
        n, nodata = int(stats.get("sampleCount") or 0), int(stats.get("noDataCount") or 0)
        mean = stats.get("mean")
        out.append(NdviRow(date.fromisoformat(str(iv.get("from"))[:10]), date.fromisoformat(str(iv.get("to"))[:10]),
                           float(mean) if isinstance(mean, (int, float)) else None,
                           float(stats["stDev"]) if isinstance(stats.get("stDev"), (int, float)) else None,
                           max(n - nodata, 0), n))
    return out


S2_DATA = {"type": "sentinel-2-l2a", "dataFilter": {"mosaickingOrder": "leastCC"}}
# IW mode, VV+VH, terrain-corrected (orthorectified on the Copernicus 30 m DEM) so hill slopes don't look like water
S1_DATA = {"type": "sentinel-1-grd",
           "dataFilter": {"acquisitionMode": "IW", "polarization": "DV", "resolution": "HIGH", "mosaickingOrder": "mostRecent"},
           "processing": {"backCoeff": "SIGMA0_ELLIPSOID", "orthorectify": True, "demInstance": "COPERNICUS_30"}}


def request_body(lat: float, lon: float, start: date, end: date, interval: str = "P10D",
                 data: dict | None = None, evalscript: str = EVALSCRIPT) -> dict:
    return {
        "input": {"bounds": {"bbox": [lon - HALF_BOX_DEG, lat - HALF_BOX_DEG, lon + HALF_BOX_DEG, lat + HALF_BOX_DEG],
                             "properties": {"crs": "http://www.opengis.net/def/crs/EPSG/0/4326"}},
                  "data": [data or S2_DATA]},
        "aggregation": {"timeRange": {"from": f"{start.isoformat()}T00:00:00Z", "to": f"{end.isoformat()}T23:59:59Z"},
                        "aggregationInterval": {"of": interval, "lastIntervalBehavior": "SHORTEN"},
                        "evalscript": evalscript, "resx": RES_DEG, "resy": RES_DEG},
    }


class SentinelConnector:
    def __init__(self, client_id: str, client_secret: str, client: httpx.Client | None = None):
        if not client_id or not client_secret:
            raise ValueError("CDSE_CLIENT_ID and CDSE_CLIENT_SECRET are required")
        self.id, self.secret = client_id, client_secret
        self.http = client or httpx.Client(timeout=180.0)
        self._token, self._expires = None, 0.0
        self._url = None

    def token(self) -> str:
        if self._token and time.time() < self._expires - 60:
            return self._token
        r = self.http.post(TOKEN_URL, data={"grant_type": "client_credentials", "client_id": self.id,
                                            "client_secret": self.secret})
        r.raise_for_status()
        j = r.json()
        self._token, self._expires = j["access_token"], time.time() + float(j.get("expires_in", 600))
        return self._token

    def ndvi(self, lat: float, lon: float, start: date, end: date) -> list[NdviRow]:
        return self._stats(request_body(lat, lon, start, end), "ndvi")

    def water(self, lat: float, lon: float, start: date, end: date) -> list[NdviRow]:
        """Share of radar pixels that look like open water, per 10-day window (Sentinel-1)."""
        return self._stats(request_body(lat, lon, start, end, data=S1_DATA, evalscript=EVALSCRIPT_S1), "water")

    def _stats(self, body: dict, output: str) -> list[NdviRow]:
        for url in ([self._url] if self._url else STATS_URLS):
            r = self.http.post(url, json=body, headers={"Authorization": f"Bearer {self.token()}"})
            if r.status_code == 404 and not self._url:
                continue                                   # try the other documented path
            if r.status_code == 429:
                time.sleep(10)
                r = self.http.post(url, json=body, headers={"Authorization": f"Bearer {self.token()}"})
            r.raise_for_status()
            self._url = url
            return parse(r.json(), output)
        raise RuntimeError("Statistical API not found at either documented path")
