"""Phase 3 loaders: FAOSTAT world production, daily USD exchange rates, market coordinates.

  python -m app.pipeline.world production        # FAOSTAT onion production, last 8 years
  python -m app.pipeline.world fx                # USD/INR and USD/AED, last 120 days (fills gaps, idempotent)
  python -m app.pipeline.world geocode [--limit 120]   # coordinates for main yards that have none
  python -m app.pipeline.world exporters         # world's top onion exporters by year (UN Comtrade, yearly)
"""
from __future__ import annotations

import argparse
import json
from datetime import timedelta

from app.core.timeutil import today_ist

STATE_NAMES_GEONAMES = {"Odisha": "Odisha", "Delhi": "Delhi", "Puducherry": "Puducherry", "Uttarakhand": "Uttarakhand"}


def load_production(conn, rows) -> int:
    """Full refresh per item (FAOSTAT revises past years; a filter change must not leave old rows behind)."""
    if not rows:
        return 0
    with conn.cursor() as cur:
        cur.execute("DELETE FROM ext.world_production WHERE item_code = ANY(%s)", (list({r.item_code for r in rows}),))
        cur.executemany("""INSERT INTO ext.world_production (item_code, area, area_m49, year, production_t, flag, fetched_on)
                           VALUES (%s,%s,%s,%s,%s,%s,current_date)
                           ON CONFLICT (item_code, area, year) DO UPDATE SET production_t=EXCLUDED.production_t,
                             flag=EXCLUDED.flag, area_m49=EXCLUDED.area_m49, fetched_on=current_date""",
                        [(r.item_code, r.area, r.area_m49, r.year, r.production_t, r.flag) for r in rows])
    conn.commit()
    return len(rows)


TOP_EXPORTERS = 15          # countries whose buyers are fetched each year
EXPORTER_YEARS = 5          # first run: the last five complete years


def fetch_exporters(connector, year: int, hs_code: str = "070310", top_n: int = TOP_EXPORTERS) -> list:
    """Every reporting country's exports to the World for one year, then the buyers of the largest exporters."""
    world = connector.annual(year, hs_code)
    top = [r.reporter_code for r in sorted((r for r in world if r.partner_code == 0), key=lambda r: -(r.qty_kg or 0))
           if r.qty_kg][:top_n]
    rows = {(r.reporter_code, r.partner_code): r for r in world}
    for i in range(0, len(top), 3):                         # 3 exporters per call stays under the 500-row cap
        for r in connector.annual(year, hs_code, reporters=top[i:i + 3], partners=None):
            rows.setdefault((r.reporter_code, r.partner_code), r)
    return list(rows.values())


def load_exporters(conn, rows, year: int, hs_code: str = "070310", flow: str = "EXPORT") -> int:
    """Full refresh of one year: Comtrade revises past years and late reporters arrive for months."""
    if not rows:
        return 0
    with conn.cursor() as cur:
        cur.execute("DELETE FROM ext.trade_annual WHERE hs_code=%s AND flow=%s AND year=%s", (hs_code, flow, year))
        cur.executemany("""INSERT INTO ext.trade_annual (year, reporter_code, partner_code, hs_code, flow, qty_kg, value_usd)
                           VALUES (%s,%s,%s,%s,%s,%s,%s)
                           ON CONFLICT (hs_code, flow, year, reporter_code, partner_code) DO UPDATE
                             SET qty_kg=EXCLUDED.qty_kg, value_usd=EXCLUDED.value_usd, fetched_on=current_date""",
                        [(r.year, r.reporter_code, r.partner_code, r.hs_code, r.flow, r.qty_kg, r.value_usd)
                         for r in rows if r.flow == flow and r.year == year])
    conn.commit()
    return len(rows)


def exporter_years(conn, today, hs_code: str = "070310") -> list[int]:
    """Years to (re)fetch: all of the last five on the first run, else the two latest (still being reported).
    Empty if fetched in the last 7 days."""
    with conn.cursor() as cur:
        cur.execute("SELECT min(year), max(fetched_on) FROM ext.trade_annual WHERE hs_code=%s AND flow='EXPORT'", (hs_code,))
        first, last = cur.fetchone()
    if last and (today - last).days < 7:
        return []
    y = today.year - 1
    if first is None or first > y - EXPORTER_YEARS + 1:
        return list(range(y - EXPORTER_YEARS + 1, y + 1))
    return [y - 1, y]


def load_fx(conn, rates, source: str) -> int:
    with conn.cursor() as cur:
        cur.executemany("""INSERT INTO ext.fx_daily (rate_date, base, quote, rate, source) VALUES (%s,%s,%s,%s,%s)
                           ON CONFLICT (base, quote, rate_date) DO UPDATE SET rate=EXCLUDED.rate, source=EXCLUDED.source""",
                        [(r.rate_date, r.base, r.quote, r.rate, source) for r in rates])
    conn.commit()
    return len(rates)


def geocode_markets(conn, client, limit: int = 120) -> dict:
    """Main yards with recent prices and no coordinates: weather points of the same name first (already geocoded),
    then Open-Meteo geocoding (same state required, same district preferred)."""
    from app.connectors.openmeteo import geocode
    with conn.cursor() as cur:
        cur.execute("""UPDATE ref.markets m SET latitude=w.latitude, longitude=w.longitude, geo_source='weather point'
                       FROM ext.weather_points w WHERE m.latitude IS NULL AND m.district_id = w.district_id
                         AND lower(m.name) = lower(w.name)""")
        from_points = cur.rowcount
        cur.execute("""SELECT m.id, m.name, d.name, s.name FROM ref.markets m JOIN ref.districts d ON d.id=m.district_id
                       JOIN ref.states s ON s.id=d.state_id
                       WHERE m.latitude IS NULL AND m.parent_market_id IS NULL AND m.is_active
                         AND (m.geo_source IS NULL OR m.geo_source <> 'not found')
                         AND EXISTS (SELECT 1 FROM mkt.market_prices p WHERE p.market_id=m.id AND p.price_date >= current_date-400)
                       ORDER BY m.priority_tier, m.id LIMIT %s""", (limit,))
        todo = cur.fetchall()
    found = district_only = missing = 0
    for mid, name, district, state in todo:
        try:
            hit = geocode(client, name, STATE_NAMES_GEONAMES.get(state, state), district)
            how = "geocoded (town)" if hit else None
            if not hit:                                     # fall back to the district headquarters
                hit = geocode(client, district, STATE_NAMES_GEONAMES.get(state, state), district)
                how = "geocoded (district)" if hit else None
        except Exception as e:  # noqa: BLE001 - try again on a later run
            print(f"geocode {name}: {str(e)[:100]}", flush=True)
            continue
        with conn.cursor() as cur:
            if hit:
                cur.execute("UPDATE ref.markets SET latitude=%s, longitude=%s, geo_source=%s WHERE id=%s",
                            (hit["latitude"], hit["longitude"], how, mid))
                found += how == "geocoded (town)"
                district_only += how == "geocoded (district)"
            else:
                cur.execute("UPDATE ref.markets SET geo_source='not found' WHERE id=%s", (mid,))
                missing += 1
        conn.commit()
    return {"from_weather_points": from_points, "town": found, "district_centre": district_only, "not_found": missing,
            "tried": len(todo)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["production", "fx", "geocode", "exporters"])
    ap.add_argument("--limit", type=int, default=120)
    a = ap.parse_args(argv)
    from app.core.config import get_settings
    from app.pipeline.load import connect
    with connect(get_settings().database_url) as conn:
        if a.cmd == "production":
            from app.connectors.faostat import FaostatConnector
            with conn.cursor() as cur:
                cur.execute("""SELECT max(fetched_on), bool_or(area = 'China' OR area LIKE '%%Countries%%'
                                                          OR area LIKE '%%Ã%%') FROM ext.world_production""")
                last, stale = cur.fetchone()
            if last and (today_ist() - last).days < 7 and not stale:
                print(json.dumps({"skipped": f"fetched on {last}"}))
                return
            y = today_ist().year
            out = {"rows": load_production(conn, FaostatConnector().production(list(range(y - 9, y))))}
        elif a.cmd == "exporters":
            from app.connectors.comtrade import ComtradeConnector
            ct = ComtradeConnector(api_key=get_settings().comtrade_api_key or None)
            years, out = exporter_years(conn, today_ist()), {}
            for y in years:
                try:
                    out[y] = load_exporters(conn, fetch_exporters(ct, y), y)
                except Exception as e:  # noqa: BLE001 - one year failing must not stop the others
                    out[y] = f"failed: {str(e)[:150]}"
            if not years:
                out = {"skipped": "fetched in the last 7 days"}
        elif a.cmd == "fx":
            from app.connectors.fx import FxConnector
            c = FxConnector()
            end = today_ist()
            with conn.cursor() as cur:
                cur.execute("SELECT max(rate_date) FROM ext.fx_daily WHERE base='USD' AND quote='INR'")
                last = cur.fetchone()[0]
            start = (last - timedelta(days=7)) if last else end - timedelta(days=3 * 365)   # first run: 3 years
            out = {"rows": load_fx(conn, c.series(start, end, "USD", ("INR", "AED")), c.source),
                   "from": start.isoformat()}
        else:
            from app.connectors.http import PoliteClient
            out = geocode_markets(conn, PoliteClient(per_minute=40), a.limit)
    print(json.dumps(out, default=str))


if __name__ == "__main__":
    main()
