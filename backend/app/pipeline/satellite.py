"""Load Sentinel-2 NDVI around onion-belt points. Skips quietly when the CDSE OAuth client is not configured.

First run per point: 10-day NDVI from 2019 (for the normal); later runs: the last 60 days (clouds clear late and
Copernicus reprocesses, so recent windows are refreshed).

  python -m app.pipeline.satellite
"""
from __future__ import annotations

import json
import os
from datetime import date, timedelta

from app.core.timeutil import today_ist

HISTORY_FROM = date(2019, 1, 1)
REFRESH_DAYS = 60


def grid_start(d: date) -> date:
    """Start of the 10-day window containing d. Windows restart on 1 January each year (as each yearly request does),
    so window k of every year covers the same days of the year and can be compared with earlier years."""
    jan1 = date(d.year, 1, 1)
    return jan1 + timedelta(days=10 * ((d - jan1).days // 10))


def load(conn, point_id: int, rows) -> int:
    with conn.cursor() as cur:
        cur.executemany("""INSERT INTO ext.ndvi (point_id, date_from, date_to, ndvi_mean, ndvi_stdev, valid_px, total_px)
                           VALUES (%s,%s,%s,%s,%s,%s,%s)
                           ON CONFLICT (point_id, date_from) DO UPDATE SET date_to=EXCLUDED.date_to,
                             ndvi_mean=EXCLUDED.ndvi_mean, ndvi_stdev=EXCLUDED.ndvi_stdev, valid_px=EXCLUDED.valid_px,
                             total_px=EXCLUDED.total_px, fetched_at=now()""",
                        [(point_id, r.date_from, r.date_to, r.mean, r.stdev, r.valid_px, r.total_px) for r in rows])
    conn.commit()
    return len(rows)


def main(argv=None):
    cid, secret = os.environ.get("CDSE_CLIENT_ID", ""), os.environ.get("CDSE_CLIENT_SECRET", "")
    if not cid or not secret:
        print(json.dumps({"skipped": "CDSE_CLIENT_ID / CDSE_CLIENT_SECRET not set"}))
        return
    from app.connectors.sentinel import SentinelConnector
    from app.core.config import get_settings
    from app.pipeline.load import connect
    sc = SentinelConnector(cid, secret)
    end = today_ist()
    out = {}
    with connect(get_settings().database_url) as conn:
        with conn.cursor() as cur:
            cur.execute("""SELECT w.id, w.name, w.latitude, w.longitude, (SELECT max(date_from) FROM ext.ndvi n
                           WHERE n.point_id = w.id) FROM ext.weather_points w ORDER BY w.id""")
            points = cur.fetchall()
        for pid, name, lat, lon, last in points:
            # history is fetched a year per call so one failure loses little
            start = HISTORY_FROM if last is None else grid_start(end - timedelta(days=REFRESH_DAYS))
            n = 0
            try:
                s = start
                while s <= end:
                    e = min(date(s.year, 12, 31), end)
                    n += load(conn, pid, sc.ndvi(float(lat), float(lon), s, e))
                    s = e + timedelta(days=1)
                out[name] = n
            except Exception as ex:  # noqa: BLE001 - recorded; the next run retries this point
                out[name] = f"failed: {str(ex)[:120]}"
    print(json.dumps(out))


if __name__ == "__main__":
    main()
