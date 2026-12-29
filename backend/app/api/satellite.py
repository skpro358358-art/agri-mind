"""Crop greenness (NDVI) from Sentinel-2 around onion-belt towns, by district, against the same 10-day window in
earlier years. Shown for information only: it does not feed the price model until checked against government crop
estimates. Public, no login.

  GET /v1/satellite?state=MH
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_conn

router = APIRouter(prefix="/v1", tags=["satellite"])
MIN_CLEAR = 0.3            # a window with under 30% clear pixels is too cloudy to read
SERIES = 18                # about six months of 10-day windows


def window_index(d: date) -> int:
    return (d - date(d.year, 1, 1)).days // 10


def district_series(rows) -> dict[date, tuple[float, float]]:
    """rows: (date_from, mean, valid, total) for all points of a district -> {date_from: (weighted mean, clear share)}"""
    acc: dict[date, list] = defaultdict(lambda: [0.0, 0, 0])
    for d, mean, valid, total in rows:
        a = acc[d]
        a[2] += total or 0
        if mean is not None and valid:
            a[0] += float(mean) * valid
            a[1] += valid
    return {d: (a[0] / a[1], a[1] / a[2]) for d, a in acc.items() if a[1] and a[2]}


# Flag a window only when water is clearly above usual: at least 1 point more of the land AND at least twice the usual
# share, with 3+ earlier years to compare. The radar mostly sees dams, rivers and ponds; flooded fields under rain are
# often missed, so this is "surface water", not a flood map.
FLOOD_PP = 1.0
FLOOD_RATIO = 2.0
MIN_YEARS = 3


def water_block(rows) -> dict | None:
    """rows: (date_from, date_to, share, valid, total) for one district's points -> latest radar window, usual share for
    those 10 days in earlier years, and windows in the last ~6 months with clearly more water than usual."""
    acc: dict[date, list] = defaultdict(lambda: [0.0, 0, None])
    for d0, d1, share, valid, _total in rows:
        if share is None or not valid:
            continue
        a = acc[d0]
        a[0] += float(share) * valid
        a[1] += valid
        a[2] = d1
    ser = {d: (a[0] / a[1], a[2]) for d, a in acc.items() if a[1]}
    if not ser:
        return None

    def usual(d: date):
        past = [v[0] for dd, v in ser.items() if window_index(dd) == window_index(d) and dd.year < d.year]
        return (sum(past) / len(past), len(past)) if past else (None, 0)

    def row(d: date):
        share, d1 = ser[d]
        u, n = usual(d)
        extra = round(100 * (share - u), 1) if u is not None else None
        return {"from": d.isoformat(), "to": d1.isoformat(), "water_pct": round(100 * share, 1),
                "usual_pct": round(100 * u, 1) if u is not None else None, "usual_years": n, "extra_pp": extra,
                "flag": extra is not None and n >= MIN_YEARS and extra >= FLOOD_PP and share >= FLOOD_RATIO * u}
    dates = sorted(ser)
    latest = dates[-1]
    recent = [row(d) for d in dates if d >= latest - timedelta(days=180)]
    return {"latest": row(latest), "flagged": [r for r in recent if r["flag"]], "series": recent}


@router.get("/satellite")
def satellite(state: str = Query("MH", max_length=3), conn=Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("""SELECT d.name, w.name, n.date_from, n.date_to, n.ndvi_mean, n.valid_px, n.total_px,
                              w.latitude::float, w.longitude::float
                       FROM ext.ndvi n JOIN ext.weather_points w ON w.id = n.point_id
                       JOIN ref.districts d ON d.id = w.district_id JOIN ref.states s ON s.id = d.state_id
                       WHERE s.code = %s ORDER BY n.date_from""", (state.upper(),))
        rows = cur.fetchall()
        cur.execute("""SELECT d.name, n.date_from, n.date_to, n.water_share, n.valid_px, n.total_px
                       FROM ext.s1_water n JOIN ext.weather_points w ON w.id = n.point_id
                       JOIN ref.districts d ON d.id = w.district_id JOIN ref.states s ON s.id = d.state_id
                       WHERE s.code = %s ORDER BY n.date_from""", (state.upper(),))
        wrows = cur.fetchall()
    if not rows:
        raise HTTPException(404, "No satellite data yet")
    water_by_d: dict[str, list] = defaultdict(list)
    for dist, *rest in wrows:
        water_by_d[dist].append(tuple(rest))
    by_d: dict[str, list] = defaultdict(list)
    towns: dict[str, set] = defaultdict(set)
    ends: dict[date, date] = {}
    pts: dict[str, dict[str, dict]] = defaultdict(dict)       # district -> town -> {lat, lon, by window}
    for dist, town, d0, d1, mean, valid, total, lat, lon in rows:
        by_d[dist].append((d0, mean, valid, total))
        towns[dist].add(town)
        ends[d0] = d1
        p = pts[dist].setdefault(town, {"town": town, "lat": lat, "lon": lon, "w": {}})
        if mean is not None and total and valid / total >= MIN_CLEAR:
            p["w"][d0] = mean
    out = []
    for dist, rs in sorted(by_d.items()):
        ser = district_series(rs)
        clear = {d: v for d, v in ser.items() if v[1] >= MIN_CLEAR}
        if not clear:
            continue

        def normal(d: date, clear=clear):
            k = window_index(d)
            past = [v[0] for dd, v in clear.items() if window_index(dd) == k and dd.year < d.year]
            return (sum(past) / len(past), len(past)) if past else (None, 0)

        latest = max(clear)
        nm, years = normal(latest)
        series = []
        for d in sorted(ser)[-SERIES:]:
            v = ser[d]
            n_, _ = normal(d)
            series.append({"from": d.isoformat(), "to": ends[d].isoformat(),
                           "ndvi": round(v[0], 3) if v[1] >= MIN_CLEAR else None, "clear_pct": round(100 * v[1]),
                           "normal": round(n_, 3) if n_ is not None else None})
        points = [{"town": p["town"], "lat": round(p["lat"], 4), "lon": round(p["lon"], 4),
                   "ndvi": round(p["w"][latest], 3) if latest in p["w"] else None}
                  for p in sorted(pts[dist].values(), key=lambda p: p["town"])]
        out.append({"district": dist, "towns": sorted(towns[dist]), "points": points,
                    "latest": {"from": latest.isoformat(), "to": ends[latest].isoformat(),
                               "ndvi": round(clear[latest][0], 3), "clear_pct": round(100 * clear[latest][1]),
                               "normal": round(nm, 3) if nm is not None else None, "normal_years": years,
                               "vs_normal_pct": round(100 * (clear[latest][0] / nm - 1), 1) if nm else None},
                    "series": series, "water": water_block(water_by_d.get(dist, []))})
    if not out:
        raise HTTPException(404, "Only cloudy windows so far")
    return {"state": state.upper(), "districts": out, "min_clear_pct": round(100 * MIN_CLEAR),
            "flood_pp": FLOOD_PP,
            "note": "Greenness of all land within about 5 km of each town (crops, trees and grass), not onion alone. "
                    "Surface water is the share of the same land that Sentinel-1 radar sees as open water: mostly dams, "
                    "rivers and ponds. Flooded fields during rain are often missed, so it is not a flood map. "
                    "Neither is used in price forecasts yet.",
            "source": "Sentinel-2 L2A and Sentinel-1 GRD via Copernicus Data Space Ecosystem (EU Copernicus programme)"}


GEO_DIR = Path(__file__).resolve().parents[3] / "data" / "geo"


@router.get("/geo/districts/{state}")
def district_map(state: str):
    """District outlines of a state as SVG paths (data/geo/districts-<STATE>.json, built by
    deploy/tools/build_district_map.py from DataMeet's Census 2011 boundaries, CC BY 2.5 India)."""
    f = GEO_DIR / f"districts-{state.upper()[:3]}.json"
    if not f.is_file():
        raise HTTPException(404, "No district map for this state yet")
    return json.loads(f.read_text(encoding="utf-8"))
