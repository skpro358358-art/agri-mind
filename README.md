# Agri Mind

AI market intelligence for Indian mandis. Agri Mind forecasts daily **arrivals** and **modal prices**
(P10/P50/P90) for onion first, then other fruits and vegetables, at market, state and national level.
It adds explainable drivers, a 7:00 AM IST brief in the user's language, and export intelligence for
India's top 25 importing countries.

> Forecasts are probabilistic estimates, not guaranteed prices. Buy/sell/hold signals are decision
> support only, not financial advice.

## Status: Phase 6 (more crops, 7 languages, export markets, deployment)

| Phase | Scope | Status |
|---|---|---|
| 0 | Repo, architecture, data-source inventory, DB schema | Done |
| 1 | Onion ingestion (all-India APMCs, 10-yr history), cleaning | **Onion price backfill done for priority districts (358k market-days, 2001–2026)**; Tier 3 districts and other crops pending (docs/PHASE1_REPORT.md) |
| 2 | Weather, policy and trade connectors, feature store | **Code done and tested on real samples, bulk downloads pending** (see docs/PHASE2_REPORT.md) |
| 3 | Models, backtesting, explainability | **First real run done (onion, Tier 1–2): calibrated ranges and confidence, forecasts in the DB** (docs/PHASE3_REPORT.md, reports/*_real_onion.*) |
| 4 | API, 7 AM scheduler, notifications | **Done and tested end to end** (docs/PHASE4_REPORT.md) |
| 5 | Mobile app (Expo) and web admin (Next.js) | **Done; demo build available** (docs/PHASE5_REPORT.md) |
| 6 | More commodities, languages, export module, deployment | **Done** (docs/PHASE6_REPORT.md, docs/DEPLOYMENT.md) |

## Market scope (onion launch)
All APMCs in India that report onion are in scope. They are discovered from Agmarknet / data.gov.in
and seeded from `data/seed/onion_markets_priority.csv`:
- **Tier 1** (ingested first, deepest QA, model focus): Lasalgaon (+ Vinchur, Niphad sub-yards),
  Pimpalgaon Baswant, Satana, Pune (Gultekdi), Solapur.
- **Tier 2**: other major Maharashtra onion APMCs (Umrane, Yeola, Chandwad, Manmad, Kalwan, Devla,
  Nampur, Malegaon, Sinnar, Rahuri, Sangamner, Parner, Rahata, Junnar-Otur, Manchar, Lonand, Vashi…)
  and the main receiving and producing mandis in other states (Azadpur, Bengaluru, Indore, Mahuva,
  Kurnool, Alwar…).
- **Tier 3**: every other onion-reporting APMC, discovered automatically.

## Repo layout
```
docs/            Architecture, data-source inventory, schema notes, decisions (ADRs)
db/migrations/   SQL migrations (PostgreSQL 16 + TimescaleDB)
data/seed/       Reference seed data (markets, commodities, sources)
backend/         FastAPI app, connectors, pipelines (Python 3.11)
ml/              Feature engineering, models, backtests (Phase 3)
mobile/          React Native (Expo) app (Phase 5)
admin/           Next.js admin dashboard (Phase 5)
```

## Quick start (dev)
```bash
cp .env.example .env
docker compose up -d db redis minio
docker compose run --rm api python -m pytest   # or: cd backend && pip install -e .[dev] && pytest
docker compose up api                           # http://localhost:8000/health
```
The DB schema is applied on first start from `db/migrations/`.

Load data:
```bash
python -m app.pipeline.flows seed                      # states, markets, aliases, onion varieties
python -m app.pipeline.flows msamb-daily               # last ~8 days, all Maharashtra APMCs (prices + arrivals)
python -m app.pipeline.flows msamb-snapshot data/snapshots/msamb_onion_2026-12-20_subset.tsv   # offline, real data
python -m app.pipeline.flows datagovin-backfill --priority          # needs API key; all priority districts, resumable
python -m app.pipeline.flows datagovin-replay data/raw/datagovin    # reload saved pages after alias changes
```
Tests against a real Postgres: `TEST_DATABASE_ADMIN_URL=postgresql://postgres@localhost:5432/postgres pytest`.

See `docs/ARCHITECTURE.md` to get started.
