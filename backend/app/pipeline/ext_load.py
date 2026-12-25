"""Seeding and loading for Phase 2 data: countries, weather points/catchments, policy events, weather, trade."""
from __future__ import annotations

import csv
from pathlib import Path

import psycopg

from app.connectors.comtrade import TradeRecord
from app.connectors.openmeteo import Point, WeatherRecord
from app.connectors.policy_news import Candidate
from app.pipeline.load import SEED_DIR, get_state_id, source_id

WEATHER_COLS = ["tmin_c", "tmax_c", "rain_mm", "rh_mean", "soil_moisture", "et0_mm", "wind_max_kmh", "precip_prob"]


def _csv(name: str, seed_dir: Path) -> list[dict]:
    with open(seed_dir / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def seed_phase2(conn: psycopg.Connection, seed_dir: Path = SEED_DIR) -> dict:
    out = {}
    with conn.cursor() as cur:
        for r in _csv("countries.csv", seed_dir):
            cur.execute("""INSERT INTO ref.countries (iso3, name, currency, comtrade_code, role) VALUES (%s,%s,%s,%s,%s)
                           ON CONFLICT (iso3) DO UPDATE SET comtrade_code=EXCLUDED.comtrade_code, role=EXCLUDED.role""",
                        (r["iso3"], r["name"], r["currency"] or None, int(r["comtrade_code"]), r["role"]))
        for r in _csv("weather_points.csv", seed_dir):
            cur.execute("SELECT id FROM ref.districts WHERE state_id=%s AND lower(name)=lower(%s)",
                        (get_state_id(cur, r["state_code"]), r["district"]))
            d = cur.fetchone()
            cur.execute("""INSERT INTO ext.weather_points (name, latitude, longitude, district_id, taluka, geonames_id, source)
                           VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (latitude, longitude) DO UPDATE SET name=EXCLUDED.name""",
                        (r["name"], r["latitude"], r["longitude"], d[0] if d else None, r["taluka"],
                         int(r["geonames_id"]), r["source"]))
        n_c = 0
        for r in _csv("market_catchments.csv", seed_dir):
            cur.execute("""SELECT m.id FROM ref.markets m JOIN ref.districts d ON d.id=m.district_id
                           WHERE lower(m.name)=lower(%s) AND lower(d.name)=lower(%s) AND d.state_id=%s""",
                        (r["market"], r["district"], get_state_id(cur, r["state_code"])))
            m = cur.fetchone()
            cur.execute("SELECT id FROM ext.weather_points WHERE name=%s", (r["point"],))
            p = cur.fetchone()
            if m and p:
                cur.execute("""INSERT INTO ext.market_catchments (market_id, point_id, weight) VALUES (%s,%s,%s)
                               ON CONFLICT (market_id, point_id) DO UPDATE SET weight=EXCLUDED.weight""",
                            (m[0], p[0], float(r["weight"])))
                n_c += 1
        cur.execute("SELECT id FROM ref.commodities WHERE code='onion'")
        onion = cur.fetchone()[0]
        n_p = 0
        for r in _csv("policy_events.csv", seed_dir):
            key = f"{r['event_type']}:{r['country_iso3']}:{r['effective_from']}"
            cur.execute("""INSERT INTO ext.policy_events (event_type, commodity_id, country_iso3, effective_from, effective_to,
                               value, unit, description, source_url, extracted_by, confidence, is_reviewed, seed_key)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'MANUAL',1.0,%s,%s)
                           ON CONFLICT (seed_key) DO UPDATE SET effective_to=EXCLUDED.effective_to, value=EXCLUDED.value,
                               description=EXCLUDED.description, source_url=EXCLUDED.source_url, is_reviewed=EXCLUDED.is_reviewed""",
                        (r["event_type"], onion, r["country_iso3"], r["effective_from"], r["effective_to"] or None,
                         float(r["value"]) if r["value"] else None, r["unit"] or None, r["description"],
                         r["source_url"] or None, r["reviewed"].lower() == "true", key))
            n_p += 1
        out = {"catchment_links": n_c, "policy_events": n_p}
    conn.commit()
    return out


def weather_points(conn: psycopg.Connection) -> list[Point]:
    with conn.cursor() as cur:
        cur.execute("SELECT name, latitude, longitude FROM ext.weather_points ORDER BY id")
        return [Point(n, float(a), float(b)) for n, a, b in cur.fetchall()]


def load_weather(conn: psycopg.Connection, records: list[WeatherRecord], source: str = "openmeteo") -> int:
    with conn.cursor() as cur:
        cur.execute("SELECT name, id FROM ext.weather_points")
        ids = dict(cur.fetchall())
        sid = source_id(cur, source)
        rows = [(r.obs_date, ids[r.point], sid, r.issued_on, r.is_forecast, *[r.values.get(c) for c in WEATHER_COLS])
                for r in records if r.point in ids]
        cols = ", ".join(WEATHER_COLS)
        upd = ", ".join(f"{c}=EXCLUDED.{c}" for c in WEATHER_COLS)
        cur.executemany(
            f"""INSERT INTO ext.weather_daily (obs_date, point_id, source_id, issued_on, is_forecast, {cols})
                VALUES (%s,%s,%s,%s,%s,{",".join(["%s"] * len(WEATHER_COLS))})
                ON CONFLICT (point_id, source_id, issued_on, obs_date) DO UPDATE SET {upd}""", rows)
    conn.commit()
    return len(rows)


def load_trade(conn: psycopg.Connection, records: list[TradeRecord], source: str = "comtrade") -> dict:
    with conn.cursor() as cur:
        cur.execute("SELECT comtrade_code, iso3 FROM ref.countries WHERE comtrade_code IS NOT NULL")
        iso = dict(cur.fetchall())
        sid = source_id(cur, source)
        rows, unknown = [], set()
        for r in records:
            rep, par = iso.get(r.reporter_code), iso.get(r.partner_code)
            if not rep or not par:
                unknown.add(r.partner_code if rep else r.reporter_code)
                continue
            rows.append((r.period_month, rep, par, r.hs_code, r.flow, r.qty_kg, r.value_usd, sid))
        cur.executemany("""INSERT INTO ext.trade_flows (period_month, reporter_iso3, partner_iso3, hs_code, flow, qty_kg, value_usd, source_id)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                           ON CONFLICT (reporter_iso3, partner_iso3, hs_code, flow, source_id, period_month)
                           DO UPDATE SET qty_kg=EXCLUDED.qty_kg, value_usd=EXCLUDED.value_usd""", rows)
    conn.commit()
    return {"loaded": len(rows), "unknown_partner_codes": sorted(unknown)}


def store_candidates(conn: psycopg.Connection, items: list[tuple[str, str, str, Candidate]]) -> int:
    """items: (headline, url, published_date ISO, candidate). Stored unreviewed; models ignore them until approved."""
    with conn.cursor() as cur:
        cur.execute("SELECT code, id FROM ref.commodities")
        ids = dict(cur.fetchall())
        for headline, url, published, c in items:
            cur.execute("""INSERT INTO ext.policy_events (event_type, commodity_id, country_iso3, effective_from, value, unit,
                               description, source_url, extracted_by, confidence, is_reviewed)
                           VALUES (%s,%s,'IND',%s,%s,%s,%s,%s,'RULE',%s,FALSE)""",
                        (c.event_type, ids.get(c.commodity, ids["onion"]), published, c.value, c.unit, headline[:500], url, c.confidence))
    conn.commit()
    return len(items)
