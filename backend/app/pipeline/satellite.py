"""Load Sentinel-2 NDVI (greenness) and Sentinel-1 open-water share around onion-belt points. Skips quietly when the
CDSE OAuth client is not configured.

Free Copernicus accounts get 10,000 processing units and 10,000 requests a month, so:
  * each product refreshes at most once every REFRESH_HOURS (the site builds twice a day), last REFRESH_DAYS only;
  * history from 2019 is fetched a point-year per request, at most HISTORY_PER_RUN requests per product per run,
    so the back-fill is spread over a few runs;
  * a 403/429 from the API (quota) stops that product for this run.

  python -m app.pipeline.satellite
"""
from __future__ import annotations

import json
import os
from datetime import UTC, date, datetime, timedelta

from app.core.timeutil import today_ist

HISTORY_FROM = date(2019, 1, 1)
REFRESH_DAYS = 40
REFRESH_HOURS = 20
HISTORY_PER_RUN = 40
PRODUCTS = {"ndvi": "ext.ndvi", "water": "ext.s1_water"}


def grid_start(d: date) -> date:
    """Start of the 10-day window containing d. Windows restart on 1 January each year (as each yearly request does),
    so window k of every year covers the same days of the year and can be compared with earlier years."""
    jan1 = date(d.year, 1, 1)
    return jan1 + timedelta(days=10 * ((d - jan1).days // 10))


def load(conn, point_id: int, rows, product: str = "ndvi") -> int:
    with conn.cursor() as cur:
        if product == "ndvi":
            cur.executemany("""INSERT INTO ext.ndvi (point_id, date_from, date_to, ndvi_mean, ndvi_stdev, valid_px, total_px)
                               VALUES (%s,%s,%s,%s,%s,%s,%s)
                               ON CONFLICT (point_id, date_from) DO UPDATE SET date_to=EXCLUDED.date_to,
                                 ndvi_mean=EXCLUDED.ndvi_mean, ndvi_stdev=EXCLUDED.ndvi_stdev, valid_px=EXCLUDED.valid_px,
                                 total_px=EXCLUDED.total_px, fetched_at=now()""",
                            [(point_id, r.date_from, r.date_to, r.mean, r.stdev, r.valid_px, r.total_px) for r in rows])
        else:
            cur.executemany("""INSERT INTO ext.s1_water (point_id, date_from, date_to, water_share, valid_px, total_px)
                               VALUES (%s,%s,%s,%s,%s,%s)
                               ON CONFLICT (point_id, date_from) DO UPDATE SET date_to=EXCLUDED.date_to,
                                 water_share=EXCLUDED.water_share, valid_px=EXCLUDED.valid_px,
                                 total_px=EXCLUDED.total_px, fetched_at=now()""",
                            [(point_id, r.date_from, r.date_to, r.mean, r.valid_px, r.total_px) for r in rows])
    conn.commit()
    return len(rows)


def plan(points, have_years: dict, last_fetch: dict, end: date, now: datetime, first_this_year: dict | None = None
         ) -> list[tuple]:
    """Requests to make this run for one product: (point_id, lat, lon, start, end). History missing for a point comes
    first (capped at HISTORY_PER_RUN): whole earlier years, and this year from 1 January up to the refresh window when
    the point has nothing that early; then a refresh of the last REFRESH_DAYS for points not fetched recently."""
    first_this_year = first_this_year or {}
    hist, fresh = [], []
    refresh_from = max(date(end.year, 1, 1), grid_start(end - timedelta(days=REFRESH_DAYS)))
    for pid, _name, lat, lon in points:
        years = have_years.get(pid, set())
        for y in range(HISTORY_FROM.year, end.year):
            if y not in years:
                hist.append((pid, lat, lon, date(y, 1, 1), date(y, 12, 31)))
        f = first_this_year.get(pid)
        if refresh_from > date(end.year, 1, 1) and (f is None or f > date(end.year, 1, 1)):
            hist.append((pid, lat, lon, date(end.year, 1, 1), refresh_from - timedelta(days=1)))
        lf = last_fetch.get(pid)
        if lf is None or now - lf >= timedelta(hours=REFRESH_HOURS):
            fresh.append((pid, lat, lon, refresh_from, end))
    return hist[:HISTORY_PER_RUN] + fresh


def _state(conn, table: str):
    with conn.cursor() as cur:
        cur.execute(f"SELECT point_id, array_agg(DISTINCT extract(year FROM date_from)::int), max(fetched_at), "
                    f"min(date_from) FILTER (WHERE date_from >= date_trunc('year', current_date)) FROM {table} "
                    "GROUP BY point_id")
        rows = cur.fetchall()
    return {r[0]: set(r[1]) for r in rows}, {r[0]: r[2] for r in rows}, {r[0]: r[3] for r in rows}


def main(argv=None):
    cid, secret = os.environ.get("CDSE_CLIENT_ID", ""), os.environ.get("CDSE_CLIENT_SECRET", "")
    if not cid or not secret:
        print(json.dumps({"skipped": "CDSE_CLIENT_ID / CDSE_CLIENT_SECRET not set"}))
        return
    import httpx

    from app.connectors.sentinel import SentinelConnector
    from app.core.config import get_settings
    from app.pipeline.load import connect
    sc = SentinelConnector(cid, secret)
    end, now = today_ist(), datetime.now(UTC)
    out = {}
    with connect(get_settings().database_url) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, name, latitude, longitude FROM ext.weather_points ORDER BY id")
            points = [(r[0], r[1], float(r[2]), float(r[3])) for r in cur.fetchall()]
        for product, table in PRODUCTS.items():
            have, last, first = _state(conn, table)
            todo = plan(points, have, last, end, now, first)
            fetch = sc.ndvi if product == "ndvi" else sc.water
            res = {"requests": 0, "rows": 0, "failed": 0}
            for pid, lat, lon, s, e in todo:
                try:
                    res["rows"] += load(conn, pid, fetch(lat, lon, s, e), product)
                    res["requests"] += 1
                except httpx.HTTPStatusError as ex:
                    res["failed"] += 1
                    if ex.response.status_code in (402, 403, 429):     # quota: stop this product for this run
                        res["stopped"] = f"HTTP {ex.response.status_code}"
                        break
                except Exception as ex:  # noqa: BLE001 - recorded; the next run retries
                    res["failed"] += 1
                    res["last_error"] = str(ex)[:120]
            res["history_points_left"] = sum(1 for p in points for y in range(HISTORY_FROM.year, end.year)
                                             if y not in _state(conn, table)[0].get(p[0], set()))
            out[product] = res
    print(json.dumps(out))


if __name__ == "__main__":
    main()
