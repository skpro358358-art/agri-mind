"""Ingestion flows. Plain functions (testable), wrapped as Prefect flows when Prefect is installed.

CLI:
  python -m app.pipeline.flows seed
  python -m app.pipeline.flows msamb-daily
  python -m app.pipeline.flows msamb-snapshot data/snapshots/msamb_onion_2026-12-20_subset.tsv
  python -m app.pipeline.flows datagovin-backfill --state Maharashtra --district Nashik
  python -m app.pipeline.flows datagovin-backfill --priority          # all of data/seed/datagovin_districts.csv, resumes
  python -m app.pipeline.flows datagovin-replay data/raw/datagovin    # reload saved pages, no network
  python -m app.pipeline.flows seed-phase2
  python -m app.pipeline.flows weather-archive --start 2016-01-01 --end 2026-12-15
  python -m app.pipeline.flows weather-forecast
  python -m app.pipeline.flows comtrade --start 2016-01 --end 2026-10
  python -m app.pipeline.flows features --start 2016-02-01 --end 2026-12-19
"""
from __future__ import annotations

import argparse
import json
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path

import psycopg

from app.connectors import msamb
from app.connectors.base import FetchRequest, PriceRecord, RawPayload
from app.core.timeutil import today_ist
from app.pipeline import load as L
from app.pipeline.clean import ExtraCheck, clean
from app.pipeline.markets import SUGGEST, canonical_district
from app.pipeline.store import LocalRawStore


@dataclass
class RunSummary:
    run_id: str
    source: str
    fetched: int = 0
    loaded: int = 0
    rejected: int = 0
    unresolved_markets: list[str] = field(default_factory=list)
    auto_created_markets: list[str] = field(default_factory=list)
    status: str = "SUCCESS"


def _tidy_name(raw: str) -> str:
    """'PAMOHI(GARCHUK) APMC' -> 'Pamohi(Garchuk) APMC' (title case, but APMC stays upper case)."""
    import re
    return re.sub(r"\bApmc\b", "APMC", " ".join(raw.split()).title())


def ingest(conn: psycopg.Connection, source_code: str, payloads: Iterable[RawPayload],
           parse: Callable[[RawPayload], Iterable[PriceRecord]], store, flow_name: str, params: dict | None = None,
           extra_checks: Iterable[ExtraCheck] = (), allow_auto_create: bool = False) -> RunSummary:
    states = L.StateLookup()
    with conn.cursor() as cur:
        run_id = L.start_run(cur, source_code, flow_name, params or {})
    conn.commit()
    summary = RunSummary(run_id=run_id, source=source_code)
    try:
        records: list[PriceRecord] = []
        with conn.cursor() as cur:
            for i, p in enumerate(payloads):
                key = store.put(source_code, run_id, i, p)
                L.record_raw_file(cur, run_id, key, p.sha256, len(p.content))
                records.extend(parse(p))
        summary.fetched = len(records)
        accepted, rejected = clean(records, extra_checks)
        registry = L.load_registry(conn)
        rows, unresolved = [], set()
        cc, vc = {}, {}
        with conn.cursor() as cur:
            src_id = L.source_id(cur, source_code)
            for res in accepted:
                r = res.record
                st = states.code(r.raw_state)
                district = canonical_district(r.raw_district)
                m = registry.resolve(source_code, st, district, r.raw_market)
                mid = m.market_id
                if mid is None and allow_auto_create and st and district and (m.score < SUGGEST or not m.same_district):
                    mid = L.get_or_create_market(cur, st, district, _tidy_name(r.raw_market), "APMC", 3)
                    cur.execute(
                        "INSERT INTO ref.market_aliases (source_id, raw_state, raw_district, raw_name, market_id, match_method, match_score) "
                        "VALUES (%s,%s,%s,%s,%s,'AUTO_NEW',%s) ON CONFLICT (source_id, raw_state, raw_district, raw_name) "
                        "DO UPDATE SET market_id=EXCLUDED.market_id",
                        (src_id, st, district, L.normalize(r.raw_market), mid, m.score))
                    registry.add_alias(source_code, st, r.raw_market, mid)
                    summary.auto_created_markets.append(f"{r.raw_market} ({district}, {st})")
                if mid is None:
                    if r.raw_market not in unresolved:
                        L.queue_alias(cur, source_code, st, r.raw_district, r.raw_market, m.suggestion, m.score)
                        unresolved.add(r.raw_market)
                    res.reasons.append("unresolved market (queued for review)")
                    rejected.append(res)
                    continue
                cid = L.commodity_id(cur, r.commodity, cc)
                if cid is None:
                    res.reasons.append(f"unknown commodity {r.commodity}")
                    rejected.append(res)
                    continue
                vid = L.variety_id(cur, cid, r.variety, vc)
                rows.append((r.price_date, mid, cid, vid, r.grade, src_id, r.arrival_tonnes, r.min_price,
                             r.modal_price, r.max_price, res.flags, r.is_synthetic, run_id))
            if rows:
                cur.executemany(L.UPSERT, rows)
            for res in rejected:
                L.record_rejected(cur, run_id, res)
            summary.loaded, summary.rejected = len(rows), len(rejected)
            summary.unresolved_markets = sorted(unresolved)
            summary.status = "PARTIAL" if rejected else "SUCCESS"
            L.finish_run(cur, run_id, summary.status, summary.fetched, summary.loaded, summary.rejected)
        conn.commit()
    except Exception as e:
        conn.rollback()
        with conn.cursor() as cur:
            L.finish_run(cur, run_id, "FAILED", summary.fetched, 0, 0, str(e)[:2000])
        conn.commit()
        raise
    return summary


# ---------------------------------------------------------------- concrete flows
def active_commodities(conn, column: str = "msamb_code") -> list[str]:
    with conn.cursor() as cur:
        cur.execute(f"SELECT code FROM ref.commodities WHERE is_active AND {column} IS NOT NULL ORDER BY sort_order")
        return [r[0] for r in cur.fetchall()]


def msamb_daily(conn, store, connector: msamb.MsambConnector | None = None,
                commodity: str = "onion") -> RunSummary:
    c = connector or msamb.MsambConnector()
    today = today_ist()
    req = FetchRequest(start=today - timedelta(days=8), end=today, commodity=commodity)
    return ingest(conn, "msamb", c.fetch(req), c.parse, store, "msamb_daily", {"commodity": commodity},
                  extra_checks=[msamb.validate_unit])


def msamb_daily_all(conn, store, connector: msamb.MsambConnector | None = None) -> dict[str, RunSummary]:
    """One run per active commodity, so a failure for one crop doesn't stop the others."""
    out = {}
    for code in active_commodities(conn):
        if code not in msamb.COMMODITY_CODES:
            continue
        try:
            out[code] = msamb_daily(conn, store, connector, code)
        except Exception as e:  # noqa: BLE001 - already recorded as a FAILED run
            out[code] = RunSummary(run_id="", source=f"msamb:{code} {str(e)[:150]}", status="FAILED")
    return out


def msamb_snapshot(conn, store, path: str | Path) -> RunSummary:
    text = Path(path).read_text(encoding="utf-8")
    payload = RawPayload(content=text.encode("utf-8"), content_type="text/csv", url=f"file://{Path(path).name}")
    return ingest(conn, "msamb", [payload], lambda p: msamb.parse_tsv(p.content.decode("utf-8")), store,
                  "msamb_snapshot", {"file": Path(path).name}, extra_checks=[msamb.validate_unit])


def datagovin_daily(conn, store, api_key: str, commodity: str = "Onion", connector=None) -> RunSummary:
    """Today's prices from every market in India (all states); new markets are created as they appear."""
    from app.connectors.datagovin import DataGovInDailyConnector
    c = connector or DataGovInDailyConnector(api_key)
    req = FetchRequest(start=today_ist(), end=today_ist(), commodity=commodity)
    return ingest(conn, "datagovin", c.fetch(req), c.parse, store, "datagovin_daily", {"commodity": commodity},
                  allow_auto_create=True)


def datagovin_backfill(conn, store, api_key: str, locations: list[tuple[str, str]], commodity: str = "Onion",
                       connector=None) -> RunSummary:
    from app.connectors.datagovin import DataGovInConnector
    c = connector or DataGovInConnector(api_key)
    req = FetchRequest(start=date(2010, 1, 1), end=today_ist(), commodity=commodity, extra={"locations": locations})
    return ingest(conn, "datagovin", c.fetch(req), c.parse, store, "datagovin_backfill",
                  {"locations": locations, "commodity": commodity}, allow_auto_create=True)


def priority_locations(seed_dir: Path | None = None) -> list[tuple[str, str]]:
    """data/seed/datagovin_districts.csv: districts holding priority markets, with old AND new names."""
    import csv
    path = (seed_dir or L.SEED_DIR) / "datagovin_districts.csv"
    with path.open(encoding="utf-8") as f:
        rows = sorted(csv.DictReader(f), key=lambda r: int(r["tier"]))
    return [(r["state"], r["district"]) for r in rows]


def done_locations(conn, commodity: str) -> set[tuple[str, str]]:
    """Locations already backfilled (SUCCESS/PARTIAL) for this commodity, so a re-run can resume."""
    with conn.cursor() as cur:
        cur.execute("""SELECT params FROM raw.ingestion_runs WHERE flow_name='datagovin_backfill'
                       AND status IN ('SUCCESS','PARTIAL')""")
        out = set()
        for (p,) in cur.fetchall():
            if (p or {}).get("commodity", "Onion").lower() == commodity.lower():
                out |= {tuple(x) for x in p.get("locations", [])}
        return out


def datagovin_backfill_many(conn, store, api_key: str, locations: list[tuple[str, str]], commodity: str = "Onion",
                            resume: bool = True, connector=None) -> dict[str, dict]:
    """One run per district so each commits on its own and a failure doesn't lose the rest."""
    skip = done_locations(conn, commodity) if resume else set()
    out = {}
    for loc in locations:
        key = f"{loc[0]}/{loc[1]}"
        if tuple(loc) in skip:
            out[key] = {"status": "SKIPPED (already loaded)"}
            continue
        try:
            out[key] = asdict(datagovin_backfill(conn, store, api_key, [tuple(loc)], commodity, connector))
        except Exception as e:  # noqa: BLE001 - recorded as a FAILED run
            out[key] = {"status": "FAILED", "error": str(e)[:200]}
        print(key, out[key].get("status"), out[key].get("loaded"), flush=True)
    for m in L.merge_duplicate_markets(conn):       # "Aluva" (history) is "Aluva Market" (daily feed)
        print("merged market", m, flush=True)
    return out


def datagovin_replay(conn, store, raw_dir: str | Path) -> dict[str, dict]:
    """Reload saved data.gov.in pages (one ingest per original run) without fetching again,
    e.g. after adding market aliases. Files are <run_id>-<page>.csv|json, as written by the raw store."""
    from collections import defaultdict

    from app.connectors.datagovin import parse_payload
    groups: dict[str, list[Path]] = defaultdict(list)
    for f in Path(raw_dir).rglob("*"):
        if f.suffix in (".csv", ".json") and f.stem.rsplit("-", 1)[-1].isdigit():
            groups[f.stem.rsplit("-", 1)[0]].append(f)
    out = {}
    for run, files in sorted(groups.items()):
        files.sort()
        payloads = [RawPayload(content=f.read_bytes(),
                               content_type="text/csv" if f.suffix == ".csv" else "application/json",
                               url=f"file://{f.name}") for f in files]
        recs = [r for p in payloads[:1] for r in parse_payload(p)]
        loc = (recs[0].raw_state, recs[0].raw_district) if recs else ("?", "?")
        comm = recs[0].commodity if recs else "Onion"
        s = ingest(conn, "datagovin", payloads, parse_payload, store, "datagovin_backfill",
                   {"locations": [list(loc)], "commodity": comm, "replay_of": run}, allow_auto_create=True)
        out[f"{loc[0]}/{loc[1]}"] = asdict(s)
        print(loc, s.status, s.fetched, s.loaded, s.rejected, flush=True)
    return out


try:  # optional Prefect wrappers for scheduling (see docs/ARCHITECTURE.md §4)
    from prefect import flow

    @flow(name="msamb-daily", retries=2, retry_delay_seconds=600)
    def msamb_daily_flow():
        from app.core.config import get_settings
        s = get_settings()
        with L.connect(s.database_url) as conn:
            return asdict(msamb_daily(conn, LocalRawStore("data/raw")))
except ImportError:  # pragma: no cover
    pass


def phase2_command(conn, a) -> dict:
    from app.connectors.comtrade import ComtradeConnector
    from app.connectors.openmeteo import OpenMeteoConnector
    from app.features.store import build_and_store
    from app.pipeline import ext_load as X
    if a.cmd == "seed-phase2":
        return X.seed_phase2(conn)
    if a.cmd == "weather-archive":
        pts, om = X.weather_points(conn), OpenMeteoConnector()
        start, end = date.fromisoformat(a.start), date.fromisoformat(a.end)
        total, cur = 0, start
        while cur <= end:                                  # one year per request keeps responses small
            stop = min(date(cur.year, 12, 31), end)
            total += X.load_weather(conn, om.archive(pts, cur, stop))
            cur = date(cur.year + 1, 1, 1)
        return {"weather_rows": total}
    if a.cmd == "weather-forecast":
        return {"forecast_rows": X.load_weather(conn, OpenMeteoConnector().forecast(X.weather_points(conn), today_ist()))}
    if a.cmd == "comtrade-extra":
        from app.core.config import get_settings
        return comtrade_extra(conn, ComtradeConnector(api_key=get_settings().comtrade_api_key or None), today_ist())
    if a.cmd == "comtrade-missing":
        from app.core.config import get_settings
        return comtrade_missing(conn, ComtradeConnector(api_key=get_settings().comtrade_api_key or None), today_ist())
    if a.cmd == "comtrade":
        from app.core.config import get_settings
        ct, out = ComtradeConnector(api_key=get_settings().comtrade_api_key or None), {"loaded": 0, "unknown_partner_codes": set()}
        with conn.cursor() as cur:
            cur.execute("SELECT DISTINCT unnest(hs_codes) FROM ref.commodities WHERE is_active"
                        + (" AND code=%s" if a.commodity else ""), (a.commodity,) if a.commodity else ())
            hs_codes = sorted(r[0] for r in cur.fetchall())
        for hs in hs_codes:
            y, m = map(int, a.start.split("-"))
            ey, em = map(int, a.end.split("-"))
            while (y, m) <= (ey, em):
                r = X.load_trade(conn, ct.monthly(date(y, m, 1), hs_code=hs))
                out["loaded"] += r["loaded"]
                out["unknown_partner_codes"] |= set(r["unknown_partner_codes"])
                y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        out["hs_codes"] = hs_codes
        out["unknown_partner_codes"] = sorted(out["unknown_partner_codes"])
        return out
    return build_and_store(conn, a.commodity or "onion", date.fromisoformat(a.start), date.fromisoformat(a.end))


# Phase 3 pulls besides India's exports, filled a few months a day so the free Comtrade quota is never exhausted:
# each run fetches up to EXTRA_PER_RUN months per pull that have not been tried yet (newest first), back to
# EXTRA_FROM. A month is "tried" once a run fetched it without error, even if Comtrade had no rows for it.
EXTRA_FROM = date(2019, 1, 1)
EXTRA_PER_RUN = 8
EXTRA_LAG_MONTHS = 2          # Comtrade monthly data arrive about two months late; recent months are re-tried
EXTRA_PULLS = [
    ("india_imports", "070310", [699], "M", None),
    ("india_dehydrated_exports", "071220", [699], "X", [0]),
    # competitors' own export reports to India's main buyers (mirror data) and to the world
    ("competitors", "070310", [586, 818, 792, 528], "X", [0, 784, 50, 458, 144, 524, 702]),
]


def _months(a: date, b: date) -> list[date]:
    out, y, m = [], a.year, a.month
    while (y, m) <= (b.year, b.month):
        out.append(date(y, m, 1))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def extra_todo(tried: set[date], today: date, per_run: int = EXTRA_PER_RUN) -> list[date]:
    """Months to fetch this run: never-tried months newest first, plus the last EXTRA_LAG_MONTHS (data arrive late)."""
    last = date(today.year, today.month, 1)
    months = _months(EXTRA_FROM, last)[:-1]                       # up to last month
    recent = months[-EXTRA_LAG_MONTHS:]
    todo = [m for m in reversed(months) if m not in tried and m not in recent][:per_run]
    return sorted(set(todo) | set(recent))


def comtrade_extra(conn, ct, today: date, per_run: int = EXTRA_PER_RUN) -> dict:
    from app.pipeline import ext_load as X
    out = {}
    for name, hs, reporters, trade_flow, partners in EXTRA_PULLS:
        with conn.cursor() as cur:
            cur.execute("""SELECT params->>'month' FROM raw.ingestion_runs
                           WHERE flow_name='comtrade_extra' AND status='SUCCESS' AND params->>'pull'=%s""", (name,))
            tried = {date.fromisoformat(r[0]) for r in cur.fetchall()}
        n, done, failed = 0, 0, 0
        for month in extra_todo(tried, today, per_run):
            with conn.cursor() as cur:
                run = L.start_run(cur, "comtrade", "comtrade_extra", {"pull": name, "month": month.isoformat()})
            conn.commit()
            try:
                k = X.load_trade(conn, ct.query(month, hs, reporters, trade_flow, partners))["loaded"]
                status, err = "SUCCESS", None
                n, done = n + k, done + 1
            except Exception as e:  # noqa: BLE001 - recorded; the month is retried on a later run
                k, status, err, failed = 0, "FAILED", str(e)[:200], failed + 1
            with conn.cursor() as cur:
                L.finish_run(cur, run, status, k, k, 0, err)
            conn.commit()
            if failed >= 2:                     # quota or outage: stop for today
                break
        out[name] = {"rows": n, "months_done": done, "failed": failed, "months_tried_before": len(tried)}
    return out


CATCHUP_FROM = date(2019, 1, 1)
CATCHUP_PER_RUN = 24          # months per HS code per run, newest first (the latest 12 months show at once), so a new
                              # crop's history back to 2019 fills over a few days
CATCHUP_LAG_MONTHS = 4        # newer months are the monthly "comtrade" job's (Comtrade publishes ~2-4 months late)


def comtrade_missing(conn, ct, today: date) -> dict:
    """India's monthly exports for each active crop's HS code: fetch months from 2019 that have no row yet, newest first.
    The monthly 'comtrade' job only refreshes the last 6 months, so a crop added later would otherwise never get
    its history (export destinations and the Dubai outlook would stay empty or short)."""
    from app.pipeline import ext_load as X
    last = date(today.year, today.month, 1)
    for _ in range(CATCHUP_LAG_MONTHS):
        last = date(last.year - 1, 12, 1) if last.month == 1 else date(last.year, last.month - 1, 1)
    out = {}
    with conn.cursor() as cur:
        cur.execute("SELECT DISTINCT unnest(hs_codes) FROM ref.commodities WHERE is_active")
        codes = sorted(r[0] for r in cur.fetchall())
        for hs in codes:
            cur.execute("""SELECT DISTINCT period_month FROM ext.trade_flows
                           WHERE reporter_iso3='IND' AND flow='EXPORT' AND hs_code=%s""", (hs,))
            have = {r[0] for r in cur.fetchall()}
            months, m = [], CATCHUP_FROM
            while m <= last:
                if m not in have:
                    months.append(m)
                m = date(m.year + 1, 1, 1) if m.month == 12 else date(m.year, m.month + 1, 1)
            loaded, failed = 0, 0
            for m in sorted(months, reverse=True)[:CATCHUP_PER_RUN]:
                try:
                    loaded += X.load_trade(conn, ct.monthly(m, hs_code=hs))["loaded"]
                except Exception:  # noqa: BLE001  one bad month must not stop the others; retried next run
                    failed += 1
            out[hs] = {"missing": len(months), "fetched": min(len(months), CATCHUP_PER_RUN), "rows": loaded,
                       "failed": failed}
    return out


def main(argv=None):
    from app.core.config import get_settings
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["seed", "msamb-daily", "msamb-snapshot", "datagovin-daily", "datagovin-backfill", "datagovin-replay", "seed-phase2",
                                    "weather-archive", "weather-forecast", "comtrade", "comtrade-extra", "comtrade-missing", "features", "exports",
                                    "forecast-markets"])
    ap.add_argument("--start")
    ap.add_argument("--end")
    ap.add_argument("path", nargs="?")
    ap.add_argument("--state")
    ap.add_argument("--district")
    ap.add_argument("--priority", action="store_true",
                    help="datagovin-backfill: every district in data/seed/datagovin_districts.csv, resuming")
    ap.add_argument("--commodity", help="commodity code, e.g. tomato (default: onion; msamb-daily: all active)")
    a = ap.parse_args(argv)
    s = get_settings()
    store = LocalRawStore(Path("data/raw"))
    with L.connect(s.database_url) as conn:
        if a.cmd == "seed":
            print(L.seed_reference(conn))
            return
        if a.cmd == "forecast-markets":       # merge "X"/"X Market" twins, then raise the chosen markets to Tier 2
            print(json.dumps({"merged": L.merge_duplicate_markets(conn), **L.apply_forecast_markets(conn)},
                             ensure_ascii=False, indent=2))
            return
        if a.cmd in ("seed-phase2", "weather-archive", "weather-forecast", "comtrade", "comtrade-extra", "comtrade-missing",
                     "features"):
            print(json.dumps(phase2_command(conn, a), default=str, indent=2))
            return
        if a.cmd == "exports":
            from app.exports.summary import rebuild
            codes = [a.commodity] if a.commodity else active_commodities(conn, "hs_codes")
            print(json.dumps({c: rebuild(conn, c) for c in codes}, indent=2))
            return
        if a.cmd == "msamb-daily" and not a.commodity:
            print(json.dumps({k: asdict(v) for k, v in msamb_daily_all(conn, store).items()}, ensure_ascii=False, indent=2))
            return
        if a.cmd == "datagovin-replay":
            print(json.dumps(datagovin_replay(conn, store, a.path or "data/raw/datagovin"), ensure_ascii=False, indent=2))
            return
        if a.cmd == "datagovin-backfill" and (a.priority or not a.district):
            if not a.priority:
                ap.error("datagovin-backfill needs --state and --district, or --priority")
            name = (a.commodity or "onion").replace("_", " ").title()
            res = datagovin_backfill_many(conn, store, s.data_gov_in_api_key, priority_locations(), name)
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return
        if a.cmd == "msamb-daily":
            out = msamb_daily(conn, store, commodity=a.commodity)
        elif a.cmd == "msamb-snapshot":
            out = msamb_snapshot(conn, store, a.path)
        elif a.cmd == "datagovin-daily":
            if not s.data_gov_in_api_key:
                print("datagovin-daily: DATA_GOV_IN_API_KEY is not set; skipped (other states keep their last prices)")
                return
            if not a.commodity:      # every active crop, one run each
                with conn.cursor() as cur:
                    cur.execute("SELECT name FROM ref.commodities WHERE is_active ORDER BY id")
                    names = [r[0] for r in cur.fetchall()]
                res = {}
                for n in names:
                    try:
                        res[n] = asdict(datagovin_daily(conn, store, s.data_gov_in_api_key, n))
                    except Exception as e:  # noqa: BLE001 - one crop failing must not stop the rest
                        res[n] = {"status": "FAILED", "error": str(e)[:200]}
                print(json.dumps({k: {x: v.get(x) for x in ("status", "loaded", "rejected", "error")}
                                  for k, v in res.items()}, indent=2))
                return
            name = a.commodity.replace("_", " ").title()
            out = datagovin_daily(conn, store, s.data_gov_in_api_key, name)
        else:
            name = (a.commodity or "onion").replace("_", " ").title()
            out = datagovin_backfill(conn, store, s.data_gov_in_api_key, [(a.state, a.district)], name)
        print(json.dumps(asdict(out), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
