"""Database loading: reference seeding, market registry, run bookkeeping, price upserts (psycopg 3)."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

from app.connectors.base import ValidationResult
from app.pipeline.markets import MarketRegistry, MarketRow, normalize

SEED_DIR = Path(__file__).resolve().parents[3] / "data" / "seed"

# Agmarknet 2.0 onion varieties (commodity id 23), captured 2026-12-20.
ONION_VARIETIES = [
    "1st Sort", "2nd Sort", "Bangalore-Samall", "Beelary-Red", "Bellary", "Big", "Bombay (U.P.)", "Chinchwad",
    "Dry F.A.Q.", "Fursungi", "Halva", "Hybrid", "Local", "Medium", "Nasik", "New Pune", "Onion",
    "Onion-Organic", "Other", "Pole", "Puna", "Pusa-Red", "Red", "Small", "Small - I", "Small No. II",
    "Telagi", "Tripur", "Unhali", "White", "Rose Onion",
]
# Our own names (Agmarknet's Tamil entry for onion is the word for garlic, so we don't copy theirs).
ONION_NAMES = {"en": "Onion", "mr": "कांदा", "hi": "प्याज", "gu": "ડુંગળી", "kn": "ಈರುಳ್ಳಿ",
               "te": "ఉల్లిపాయ", "ta": "வெங்காயம்"}


def connect(url: str) -> psycopg.Connection:
    return psycopg.connect(url.replace("postgresql+psycopg://", "postgresql://"))


def _csv(name: str, seed_dir: Path) -> list[dict]:
    with open(seed_dir / name, encoding="utf-8") as f:
        return [r for r in csv.DictReader(f)]


class StateLookup:
    def __init__(self, seed_dir: Path = SEED_DIR):
        self.by_name: dict[str, str] = {}
        for r in _csv("states.csv", seed_dir):
            for n in [r["name"], *filter(None, r["aliases"].split("|"))]:
                self.by_name[normalize(n)] = r["code"]

    def code(self, name: str | None) -> str | None:
        return self.by_name.get(normalize(name))


# ---------------------------------------------------------------- reference seeding
def get_state_id(cur, code: str) -> int:
    cur.execute("SELECT id FROM ref.states WHERE code=%s", (code,))
    return cur.fetchone()[0]


def get_or_create_district(cur, state_code: str, name: str) -> int:
    sid = get_state_id(cur, state_code)
    cur.execute("SELECT id FROM ref.districts WHERE state_id=%s AND lower(name)=lower(%s)", (sid, name))
    row = cur.fetchone()
    if row:
        return row[0]
    cur.execute("INSERT INTO ref.districts (state_id, name) VALUES (%s,%s) RETURNING id", (sid, name))
    return cur.fetchone()[0]


def get_or_create_market(cur, state_code: str, district: str, name: str, market_type: str = "APMC",
                         tier: int = 3, name_mr: str | None = None) -> int:
    did = get_or_create_district(cur, state_code, district)
    cur.execute("SELECT id FROM ref.markets WHERE district_id=%s AND lower(name)=lower(%s)", (did, name))
    row = cur.fetchone()
    if row:
        if name_mr:
            cur.execute("UPDATE ref.markets SET names_i18n = names_i18n || %s WHERE id=%s",
                        (Jsonb({"mr": name_mr}), row[0]))
        return row[0]
    cur.execute(
        "INSERT INTO ref.markets (district_id, name, market_type, priority_tier, names_i18n) "
        "VALUES (%s,%s,%s,%s,%s) RETURNING id",
        (did, name, market_type, tier, Jsonb({"mr": name_mr} if name_mr else {})))
    return cur.fetchone()[0]


def source_id(cur, code: str) -> int:
    cur.execute("SELECT id FROM ref.data_sources WHERE code=%s", (code,))
    return cur.fetchone()[0]


def commodity_rows(seed_dir: Path = SEED_DIR) -> list[dict]:
    return _csv("commodities.csv", seed_dir)


def seed_commodities(cur, seed_dir: Path = SEED_DIR) -> int:
    """data/seed/commodities.csv. is_active is only set on first insert: after that the admin switch decides."""
    rows = commodity_rows(seed_dir)
    for r in rows:
        names = {"en": r["name"], **{k[5:]: v for k, v in r.items() if k.startswith("name_") and v}}
        cur.execute(
            """INSERT INTO ref.commodities (code, name, names_i18n, category, hs_codes, agmarknet_code, msamb_code,
                   is_active, sort_order, storage_loss_pct_week, max_hold_days, notes)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (code) DO UPDATE SET name=EXCLUDED.name, names_i18n=EXCLUDED.names_i18n,
                   category=EXCLUDED.category, hs_codes=EXCLUDED.hs_codes, agmarknet_code=EXCLUDED.agmarknet_code,
                   msamb_code=EXCLUDED.msamb_code, sort_order=EXCLUDED.sort_order,
                   storage_loss_pct_week=EXCLUDED.storage_loss_pct_week, max_hold_days=EXCLUDED.max_hold_days,
                   notes=EXCLUDED.notes""",
            (r["code"], r["name"], Jsonb(names), r["category"], r["hs_codes"].split("|"), r["agmarknet_id"],
             r["msamb_code"] or None, r["is_active"].lower() == "true", int(r["sort_order"]),
             float(r["storage_loss_pct_week"]), int(r["max_hold_days"]), r["notes"] or None))
    return len(rows)


def seed_reference(conn: psycopg.Connection, seed_dir: Path = SEED_DIR) -> dict:
    with conn.cursor() as cur:
        for r in _csv("states.csv", seed_dir):
            cur.execute("INSERT INTO ref.states (code, name) VALUES (%s,%s) ON CONFLICT (code) DO NOTHING",
                        (r["code"], r["name"]))
        seed_commodities(cur, seed_dir)
        cur.execute("SELECT id FROM ref.commodities WHERE code='onion'")
        onion = cur.fetchone()[0]
        for v in ONION_VARIETIES:
            cur.execute("INSERT INTO ref.varieties (commodity_id, name) VALUES (%s,%s) ON CONFLICT DO NOTHING", (onion, v))

        parents: list[tuple[int, str, str, str]] = []   # (market_id, state, district, parent_name)
        for r in _csv("onion_markets_priority.csv", seed_dir):
            mid = get_or_create_market(cur, r["state_code"], r["district"], r["market"], r["market_type"],
                                       int(r["priority_tier"]))
            cur.execute("UPDATE ref.markets SET priority_tier=LEAST(priority_tier,%s) WHERE id=%s",
                        (int(r["priority_tier"]), mid))
            if r["parent_market"]:
                parents.append((mid, r["state_code"], r["district"], r["parent_market"]))
        n_alias = 0
        for r in _csv("market_aliases.csv", seed_dir):
            mid = get_or_create_market(cur, r["state_code"], r["district"], r["market"], r["market_type"] or "APMC",
                                       3, r["raw_name"] if r["source"] == "msamb" else None)
            if r["parent_market"]:
                parents.append((mid, r["state_code"], r["district"], r["parent_market"]))
            cur.execute(
                "INSERT INTO ref.market_aliases (source_id, raw_state, raw_district, raw_name, market_id, match_method, match_score) "
                "VALUES (%s,%s,%s,%s,%s,'MANUAL',1.0) "
                "ON CONFLICT (source_id, raw_state, raw_district, raw_name) DO UPDATE SET market_id=EXCLUDED.market_id",
                (source_id(cur, r["source"]), r["state_code"], "", normalize(r["raw_name"]), mid))
            n_alias += 1
        for mid, st, dist, parent in parents:
            pid = get_or_create_market(cur, st, dist, parent, "APMC", 3)
            cur.execute("UPDATE ref.markets SET parent_market_id=%s, market_type='SUB_YARD' WHERE id=%s AND id<>%s",
                        (pid, mid, pid))
        cur.execute("SELECT count(*) FROM ref.markets")
        n_markets = cur.fetchone()[0]
    conn.commit()
    return {"markets": n_markets, "aliases": n_alias}


def load_registry(conn: psycopg.Connection) -> MarketRegistry:
    with conn.cursor() as cur:
        cur.execute("""SELECT m.id, m.name, s.code, d.name FROM ref.markets m
                       JOIN ref.districts d ON d.id=m.district_id JOIN ref.states s ON s.id=d.state_id
                       WHERE m.is_active""")
        markets = [MarketRow(*r) for r in cur.fetchall()]
        cur.execute("""SELECT ds.code, a.raw_state, a.raw_name, a.market_id FROM ref.market_aliases a
                       JOIN ref.data_sources ds ON ds.id=a.source_id WHERE a.market_id IS NOT NULL""")
        aliases = {}
        for src, st, raw, mid in cur.fetchall():
            aliases[(src, st, normalize(raw)) if st else (src, normalize(raw))] = mid
    return MarketRegistry(markets, aliases)


# ---------------------------------------------------------------- runs + prices
def start_run(cur, source_code: str, flow_name: str, params: dict) -> str:
    cur.execute("INSERT INTO raw.ingestion_runs (source_id, flow_name, params) VALUES (%s,%s,%s) RETURNING id",
                (source_id(cur, source_code), flow_name, Jsonb(params)))
    return str(cur.fetchone()[0])


def finish_run(cur, run_id: str, status: str, fetched: int, loaded: int, rejected: int, error: str | None = None):
    cur.execute("""UPDATE raw.ingestion_runs SET finished_at=now(), status=%s, rows_fetched=%s, rows_loaded=%s,
                   rows_rejected=%s, error=%s WHERE id=%s""", (status, fetched, loaded, rejected, error, run_id))


def record_raw_file(cur, run_id: str, key: str, sha256: str, size: int):
    cur.execute("INSERT INTO raw.raw_files (run_id, object_key, sha256, bytes) VALUES (%s,%s,%s,%s)",
                (run_id, key, sha256, size))


def record_rejected(cur, run_id: str, res: ValidationResult):
    r = res.record
    payload = {"date": r.price_date.isoformat(), "state": r.raw_state, "district": r.raw_district,
               "market": r.raw_market, "variety": r.variety, "grade": r.grade, "arrival_t": r.arrival_tonnes,
               "min": r.min_price, "modal": r.modal_price, "max": r.max_price, "raw": r.raw}
    cur.execute("INSERT INTO raw.rejected_rows (run_id, payload, reasons) VALUES (%s,%s,%s)",
                (run_id, Jsonb(json.loads(json.dumps(payload, default=str))), res.reasons))


def queue_alias(cur, source_code: str, state: str | None, district: str | None, raw_name: str,
                suggestion: str | None, score: float):
    cur.execute(
        "INSERT INTO ref.market_aliases (source_id, raw_state, raw_district, raw_name, market_id, match_method, match_score) "
        "VALUES (%s,%s,%s,%s,NULL,NULL,%s) ON CONFLICT (source_id, raw_state, raw_district, raw_name) DO NOTHING",
        (source_id(cur, source_code), state or "", district or "", normalize(raw_name), score))


def variety_id(cur, commodity_id: int, name: str, cache: dict) -> int:
    k = (commodity_id, name.lower())
    if k not in cache:
        cur.execute("SELECT id FROM ref.varieties WHERE commodity_id=%s AND (lower(name)=lower(%s) OR %s = ANY(aliases))",
                    (commodity_id, name, name))
        row = cur.fetchone()
        if not row:
            cur.execute("INSERT INTO ref.varieties (commodity_id, name) VALUES (%s,%s) RETURNING id", (commodity_id, name))
            row = cur.fetchone()
        cache[k] = row[0]
    return cache[k]


def commodity_id(cur, name: str, cache: dict) -> int | None:
    k = name.lower()
    if k not in cache:
        cur.execute("SELECT id FROM ref.commodities WHERE lower(name)=%s OR code=%s", (k, k))
        row = cur.fetchone()
        cache[k] = row[0] if row else None
    return cache[k]


UPSERT = """
INSERT INTO mkt.market_prices (price_date, market_id, commodity_id, variety_id, grade, source_id,
    arrival_tonnes, min_price, modal_price, max_price, quality_flags, is_synthetic, run_id)
VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
ON CONFLICT (market_id, commodity_id, variety_id, grade, source_id, price_date) DO UPDATE SET
    arrival_tonnes=EXCLUDED.arrival_tonnes, min_price=EXCLUDED.min_price, modal_price=EXCLUDED.modal_price,
    max_price=EXCLUDED.max_price, quality_flags=EXCLUDED.quality_flags, run_id=EXCLUDED.run_id, loaded_at=now()
"""


# ---------------------------------------------------------------- duplicate markets
DERIVED_MARKET_TABLES = ("ml.features_daily", "ml.forecasts", "ml.forecast_scores")      # rebuilt by the next run
LINKED_MARKET_TABLES = ("ref.market_aliases", "ext.market_catchments", "ref.calendar_events",
                        "app.alert_events", "app.alert_rules", "app.subscriptions")


def merge_duplicate_markets(conn: psycopg.Connection) -> list[dict]:
    """Markets in one district whose names match after normalize() are one market. data.gov.in's daily feed calls a
    market "Aluva Market" and its history "Aluva", so a backfill can create a second row. The older row (lower id)
    keeps its prices; the newer one's prices are added where that day/variety/grade/source is missing, its links move
    over, its derived rows (features, forecasts, scores) are dropped for the next run to rebuild, and it is deleted."""
    with conn.cursor() as cur:
        cur.execute("SELECT id, name, district_id FROM ref.markets ORDER BY id")
        first: dict[tuple, tuple[int, str]] = {}
        pairs = []
        for mid, name, did in cur.fetchall():
            key = (did, normalize(name))
            if key in first:
                pairs.append((first[key], (mid, name)))
            else:
                first[key] = (mid, name)
        out = []
        for (keep, keep_name), (dup, dup_name) in pairs:
            cur.execute("""INSERT INTO mkt.market_prices (price_date, market_id, commodity_id, variety_id, grade, source_id,
                               arrival_tonnes, min_price, modal_price, max_price, quality_flags, is_synthetic, run_id)
                           SELECT price_date, %s, commodity_id, variety_id, grade, source_id, arrival_tonnes, min_price,
                                  modal_price, max_price, quality_flags, is_synthetic, run_id
                           FROM mkt.market_prices WHERE market_id=%s ON CONFLICT DO NOTHING""", (keep, dup))
            moved = cur.rowcount
            cur.execute("DELETE FROM mkt.market_prices WHERE market_id=%s", (dup,))
            for t in DERIVED_MARKET_TABLES:
                cur.execute(f"DELETE FROM {t} WHERE market_id=%s", (dup,))
            for t in LINKED_MARKET_TABLES:
                cur.execute(f"UPDATE {t} SET market_id=%s WHERE market_id=%s", (keep, dup))
            cur.execute("UPDATE ref.markets SET parent_market_id=%s WHERE parent_market_id=%s", (keep, dup))
            cur.execute("UPDATE ref.markets SET priority_tier=LEAST(priority_tier, (SELECT priority_tier FROM ref.markets "
                        "WHERE id=%s)) WHERE id=%s", (dup, keep))
            cur.execute("DELETE FROM ref.markets WHERE id=%s", (dup,))
            out.append({"kept": keep_name, "merged": dup_name, "prices_added": moved})
    conn.commit()
    return out


def apply_forecast_markets(conn: psycopg.Connection, seed_dir: Path = SEED_DIR) -> dict:
    """data/seed/forecast_markets.csv: markets outside the original priority list that get forecasts (Tier 2), one or two
    per state, chosen for the longest recent price history. Only raises a market's tier; markets are not created here
    (one missing from this database is listed, e.g. before its history file is imported)."""
    done, missing = [], []
    with conn.cursor() as cur:
        for r in _csv("forecast_markets.csv", seed_dir):
            cur.execute("""UPDATE ref.markets m SET priority_tier=LEAST(m.priority_tier, %s)
                           FROM ref.districts d, ref.states s
                           WHERE d.id=m.district_id AND s.id=d.state_id AND s.code=%s AND d.name=%s AND m.name=%s
                             AND m.parent_market_id IS NULL RETURNING m.id""",
                        (int(r["priority_tier"]), r["state_code"], r["district"], r["market"]))
            (done if cur.fetchone() else missing).append(f"{r['market']} ({r['state_code']})")
    conn.commit()
    return {"tier_set": len(done), "missing": missing}
