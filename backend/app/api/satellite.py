"""Crop greenness (NDVI) from Sentinel-2 around onion-belt towns, by district, against the same 10-day window in
earlier years. Shown for information only: it does not feed the price model until checked against government crop
estimates. Public, no login.

  GET /v1/satellite?state=MH
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date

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


@router.get("/satellite")
def satellite(state: str = Query("MH", max_length=3), conn=Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("""SELECT d.name, w.name, n.date_from, n.date_to, n.ndvi_mean, n.valid_px, n.total_px
                       FROM ext.ndvi n JOIN ext.weather_points w ON w.id = n.point_id
                       JOIN ref.districts d ON d.id = w.district_id JOIN ref.states s ON s.id = d.state_id
                       WHERE s.code = %s ORDER BY n.date_from""", (state.upper(),))
        rows = cur.fetchall()
    if not rows:
        raise HTTPException(404, "No satellite data yet")
    by_d: dict[str, list] = defaultdict(list)
    towns: dict[str, set] = defaultdict(set)
    ends: dict[date, date] = {}
    for dist, town, d0, d1, mean, valid, total in rows:
        by_d[dist].append((d0, mean, valid, total))
        towns[dist].add(town)
        ends[d0] = d1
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
        out.append({"district": dist, "towns": sorted(towns[dist]),
                    "latest": {"from": latest.isoformat(), "to": ends[latest].isoformat(),
                               "ndvi": round(clear[latest][0], 3), "clear_pct": round(100 * clear[latest][1]),
                               "normal": round(nm, 3) if nm is not None else None, "normal_years": years,
                               "vs_normal_pct": round(100 * (clear[latest][0] / nm - 1), 1) if nm else None},
                    "series": series})
    if not out:
        raise HTTPException(404, "Only cloudy windows so far")
    return {"state": state.upper(), "districts": out, "min_clear_pct": round(100 * MIN_CLEAR),
            "note": "Greenness of all land within about 5 km of each town (crops, trees and grass), not onion alone. "
                    "Not used in price forecasts yet.",
            "source": "Sentinel-2 L2A via Copernicus Data Space Ecosystem (EU Copernicus programme)"}
