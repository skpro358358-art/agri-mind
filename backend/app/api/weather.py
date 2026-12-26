"""Weather for onion-growing districts: rain against the normal for the same days of the year, and warnings from the
16-day forecast (very hot days, heavy rain). Public, no login.

"Normal" here is the average of the same calendar window in 2015-2025 (Open-Meteo ERA5 reanalysis kept in
ext.weather_daily), not IMD's 1971-2020 normal, and the screen says so. Categories follow IMD's rainfall departure
bands. Observed data lag real time by about 5 days (the reanalysis is published late), so every window ends on the
last observed day and the answer states that day.

  GET /v1/weather?state=MH
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_conn

router = APIRouter(prefix="/v1", tags=["weather"])

NORMAL_FIRST, NORMAL_LAST = 2015, 2025
HOT_C = 40.0            # IMD: heatwave consideration starts at 40 °C max in the plains
HEAVY_MM = 64.5         # IMD: heavy rain 64.5-115.5 mm in 24 h
RAINY_MM = 2.5          # IMD: a rainy day
DRY_MM_PER_DAY = 0.5    # a window whose normal is under 0.5 mm/day (min 5 mm) is dry season: a % departure
                        # there swings on one or two rainy years, so report mm only


def dry_limit(days: int) -> float:
    return max(5.0, DRY_MM_PER_DAY * days)


def category(dep_pct: float | None, normal_mm: float, actual_mm: float, days: int = 30) -> str:
    """IMD departure bands. 'dry_season' when the normal itself is near zero."""
    if normal_mm < dry_limit(days):
        return "dry_season"
    if actual_mm <= 0:
        return "no_rain"
    assert dep_pct is not None
    if dep_pct >= 60:
        return "large_excess"
    if dep_pct >= 20:
        return "excess"
    if dep_pct > -20:
        return "normal"
    if dep_pct > -60:
        return "deficient"
    return "large_deficient"


def season_start(end: date) -> date:
    """Rain year starts 1 June (monsoon), as in IMD's seasonal totals."""
    return date(end.year if end.month >= 6 else end.year - 1, 6, 1)


def window_sum(series: dict[date, float], start: date, end: date) -> tuple[float, int]:
    days, total, n = (end - start).days + 1, 0.0, 0
    for i in range(days):
        v = series.get(start + timedelta(days=i))
        if v is not None:
            total += v
            n += 1
    return total, n


def _shift(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year - years)
    except ValueError:           # 29 Feb
        return d.replace(year=d.year - years, day=28)


def compare_window(series: dict[date, float], start: date, end: date) -> dict:
    """Actual rain in [start, end] against the mean of the same calendar days in NORMAL_FIRST..NORMAL_LAST.
    When some recent days are still missing (the reanalysis is published late), both sides use only the days that
    are present, so the comparison stays like for like; days_with_data says how many."""
    span = (end - start).days + 1
    present = [start + timedelta(days=i) for i in range(span) if (start + timedelta(days=i)) in series]
    actual = sum(series[d] for d in present)
    out = {"rain_mm": round(actual, 1), "days_with_data": len(present), "days": span}
    if len(present) < 0.5 * span:
        return {**out, "normal_mm": None, "departure_pct": None, "category": "no_normal"}
    past = []
    for y in range(NORMAL_FIRST, NORMAL_LAST + 1):
        shift = end.year - y
        if _shift(end, shift) >= start:          # never let the current window count as its own normal
            continue
        days = [_shift(d, shift) for d in present]
        vals = [series[d] for d in days if d in series]
        if len(vals) >= 0.9 * len(days):
            past.append(sum(vals) * len(days) / len(vals))
    if not past:
        return {**out, "normal_mm": None, "departure_pct": None, "category": "no_normal"}
    normal = sum(past) / len(past)
    n = len(present)
    dep = None if normal < dry_limit(n) else round(100 * (actual / normal - 1))
    return {**out, "normal_mm": round(normal, 1), "departure_pct": dep,
            "category": category(dep, normal, actual, n), "normal_years": len(past)}


@router.get("/weather")
def weather(state: str = Query("MH", max_length=3), conn=Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("""SELECT w.id, w.name, d.name FROM ext.weather_points w JOIN ref.districts d ON d.id = w.district_id
                       JOIN ref.states s ON s.id = d.state_id WHERE s.code = %s ORDER BY d.name, w.name""", (state.upper(),))
        points = cur.fetchall()
        if not points:
            raise HTTPException(404, "No weather points in this state")
        ids = [p[0] for p in points]
        cur.execute("""SELECT point_id, obs_date, rain_mm, tmax_c FROM ext.weather_daily
                       WHERE NOT is_forecast AND point_id = ANY(%s) AND rain_mm IS NOT NULL""", (ids,))
        obs: dict[int, dict[date, float]] = defaultdict(dict)
        tmax_obs: dict[int, dict[date, float]] = defaultdict(dict)
        for pid, d, r, t in cur.fetchall():
            obs[pid][d] = float(r)
            if t is not None:
                tmax_obs[pid][d] = float(t)
        cur.execute("""SELECT max(issued_on) FROM ext.weather_daily WHERE is_forecast AND point_id = ANY(%s)""", (ids,))
        issued = cur.fetchone()[0]
        fc: dict[int, list[tuple]] = defaultdict(list)
        if issued:
            cur.execute("""SELECT point_id, obs_date, rain_mm, tmax_c, precip_prob FROM ext.weather_daily
                           WHERE is_forecast AND issued_on = %s AND point_id = ANY(%s) AND obs_date >= %s
                           ORDER BY obs_date""", (issued, ids, issued))
            for pid, d, r, t, pp in cur.fetchall():
                fc[pid].append((d, r, t, pp))
    last_obs = max((max(s) for s in obs.values() if s), default=None)
    if last_obs is None:
        raise HTTPException(404, "No observed weather yet")

    by_district: dict[str, list] = defaultdict(list)
    for pid, name, district in points:
        by_district[district].append((pid, name))
    out = []
    for district, pts in by_district.items():
        # district series = mean over its points for each day all of them have
        days = set.intersection(*(set(obs[p]) for p, _ in pts)) if all(obs[p] for p, _ in pts) else set()
        series = {d: sum(obs[p][d] for p, _ in pts) / len(pts) for d in days}
        if not series:
            continue
        end = max(series)          # last day every point of the district has
        windows = {"last_7_days": compare_window(series, end - timedelta(days=6), end),
                   "last_30_days": compare_window(series, end - timedelta(days=29), end),
                   "season": compare_window(series, season_start(end), end)}
        windows["season"]["from"] = season_start(end).isoformat()
        hot30 = max((tmax_obs[p].get(last_obs - timedelta(days=i), -99) for p, _ in pts for i in range(30)), default=None)
        # forecast: worst point in the district decides each day's flags
        f_days: dict[date, dict] = {}
        for p, _ in pts:
            for d, r, t, pp in fc.get(p, []):
                cur_d = f_days.setdefault(d, {"rain_mm": 0.0, "tmax_c": None, "prob": None, "n": 0, "rain_max": 0.0})
                cur_d["n"] += 1
                cur_d["rain_mm"] += float(r or 0)
                cur_d["rain_max"] = max(cur_d["rain_max"], float(r or 0))
                if t is not None:
                    cur_d["tmax_c"] = max(cur_d["tmax_c"] or -99, float(t))
                if pp is not None:
                    cur_d["prob"] = max(cur_d["prob"] or 0, float(pp))
        fdays = [{"date": d.isoformat(), "rain_mm": round(v["rain_mm"] / v["n"], 1), "tmax_c": v["tmax_c"],
                  "rain_prob_pct": v["prob"], "heavy_rain": v["rain_max"] >= HEAVY_MM,
                  "very_hot": (v["tmax_c"] or -99) >= HOT_C}
                 for d, v in sorted(f_days.items())]
        out.append({
            "district": district, "points": [n for _, n in pts], "observed_to": end.isoformat(), **windows,
            "max_temp_30d_c": round(hot30, 1) if hot30 and hot30 > -99 else None,
            "forecast": {"days": len(fdays), "rain_mm": round(sum(x["rain_mm"] for x in fdays), 1),
                         "rainy_days": sum(1 for x in fdays if x["rain_mm"] >= RAINY_MM),
                         "heavy_rain_days": [x["date"] for x in fdays if x["heavy_rain"]],
                         "very_hot_days": [x["date"] for x in fdays if x["very_hot"]],
                         "max_temp_c": max((x["tmax_c"] for x in fdays if x["tmax_c"] is not None), default=None),
                         "daily": fdays},
        })
    return {"state": state.upper(), "observed_to": last_obs.isoformat(),
            "forecast_issued": issued.isoformat() if issued else None,
            "normal": f"average of {NORMAL_FIRST}-{NORMAL_LAST} for the same days",
            "thresholds": {"very_hot_c": HOT_C, "heavy_rain_mm": HEAVY_MM, "rainy_day_mm": RAINY_MM},
            "source": "Open-Meteo (ERA5 reanalysis and 16-day forecast)", "districts": out}
