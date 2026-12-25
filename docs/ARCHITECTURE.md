# Agri Mind: Architecture (Phase 0)

## 1. Goals that shape the design
1. **Trustworthy data first.** Every number traces back to a source, an ingestion run and a raw
   file. Synthetic or sample data is flagged at row level (`is_synthetic`) and shown in the UI.
   Nothing is silently fabricated.
2. **All-India market coverage, tiered depth.** About 1,000+ onion-reporting APMCs, with 5 Tier-1
   markets where QA and model tuning go deepest.
3. **Cheap to run, easy to move.** It runs on one VPS with Docker Compose, and each piece maps
   1:1 to a managed service (RDS/Cloud SQL, ElastiCache, S3) if we scale later.
4. **Works for farmers on weak networks.** Small payloads, offline cache, SMS/WhatsApp fallback,
   Marathi/Hindi/English first.

## 2. System overview

```mermaid
flowchart LR
  subgraph Sources
    A[Agmarknet / data.gov.in / e-NAM / MSAMB]
    W[Open-Meteo / NASA POWER / IMD]
    T[UN Comtrade / APEDA / DGCI&S]
    P[DGFT / PIB / CBIC / GDELT news]
    M[RBI FX / PPAC diesel / CPI]
  end
  subgraph Ingestion["Ingestion (Prefect flows)"]
    C[Connectors<br/>retry · rate-limit · cache]
    R[(Object storage<br/>raw files, immutable)]
    Q[Validation<br/>Great Expectations]
  end
  subgraph Store["PostgreSQL 16 + TimescaleDB"]
    REF[ref.* markets, commodities]
    MKT[mkt.market_prices hypertable]
    EXT[ext.* weather, trade, policy, macro]
    FS[ml.features_daily]
    FC[ml.forecasts]
    APP[app.* users, subs, notifications]
  end
  subgraph ML["ML (Phase 3)"]
    TR[Train / backtest<br/>LightGBM · SARIMAX · TFT]
    MLF[MLflow registry]
    SH[SHAP drivers + LLM summary]
  end
  API[FastAPI + Redis cache]
  N[7 AM scheduler<br/>FCM · SMS · WhatsApp]
  MOB[Expo app]
  ADM[Next.js admin]

  A & W & T & P & M --> C --> R --> Q --> MKT & EXT
  Q --> REF
  MKT & EXT --> FS --> TR --> MLF --> FC
  TR --> SH --> FC
  FC & MKT & APP --> API --> MOB & ADM
  FC & APP --> N --> MOB
```

## 3. Components

| Component | Tech | Responsibility |
|---|---|---|
| Connectors | Python, `httpx`, `tenacity` | One class per source behind a common `Connector` interface (`backend/app/connectors/base.py`): fetch → save raw → parse → validate → upsert. Every run is logged in `raw.ingestion_runs`. |
| Raw store | MinIO (S3 API) | Immutable raw responses (`source/yyyy/mm/dd/run_id.ext`), so we can re-parse without re-scraping. |
| Orchestration | Prefect 2 | Daily ingestion (prices ~19:00–23:00 IST as markets report, plus a catch-up run at 05:30), weekly retrain, 06:30 forecast build, 07:00 notifications. Picked over Celery beat for observability and retries (ADR-003). |
| Database | PostgreSQL 16 + TimescaleDB | Time-series hypertables with compression after 90 days; relational reference data; per-user data. |
| Cache | Redis | API response cache, rate limiting, OTP throttling, Prefect/worker queue. |
| ML | LightGBM, statsmodels, Prophet, PyTorch Forecasting, SHAP, MLflow | Separate arrival and price models per horizon (1/7/14/28 d), hierarchical reconciliation market → state → national. |
| API | FastAPI | REST + gzip, ETags for offline sync, OTP auth with JWT, roles Farmer/Trader/Exporter/Admin. |
| Notifications | FCM, with optional Twilio SMS / WhatsApp Business | Timezone-aware 07:00 brief, alerts, quiet hours. |
| Clients | Expo (React Native), Next.js | Farmer app (offline-first, large fonts, voice), admin dashboard. |
| Observability | structlog JSON logs, Sentry, Prometheus/Grafana (optional) | Source-health page in admin, driven by `raw.ingestion_runs`. |

## 4. Data flow and timing (IST)
| Time | Job |
|---|---|
| 18:00–23:30 (every 30 min) | Pull today's mandi reports (Agmarknet/data.gov.in, MSAMB for Maharashtra). Upsert, tracking late rows. |
| 23:45 | Weather forecast pull (Open-Meteo), news/policy scan. |
| 05:30 | Catch-up pull for late reports, validate, build `ml.features_daily`. |
| 06:15 | Inference: forecasts for all active market × commodity pairs, plus SHAP drivers. |
| 06:45 | Generate localized briefs (template first, LLM paraphrase optional). |
| 07:00 | Send per-user brief at 07:00 in the user's timezone (default Asia/Kolkata). |
| Sun 02:00 | Weekly retrain, backtest, champion/challenger promotion. |

Note: mandis report for the *same day*, often late in the evening. The 7 AM brief uses
"latest available" (usually yesterday) and labels the date clearly.

## 5. Multi-source reconciliation
The same market-day can come from several sources (Agmarknet, data.gov.in, MSAMB, e-NAM). All of
them land in `mkt.market_prices` keyed by `source_id`. `mkt.v_prices_canonical` picks one row per
(market, commodity, variety, grade, date) by source priority (configured in `ref.data_sources.priority`)
and quality flags. Disagreements beyond a threshold raise data-quality alerts.

## 6. Market identity (the hard part for "all APMCs")
Market names vary across sources ("Lasalgaon", "Lasalgaon(Vinchur)", "LASALGAON-NIPHAD",
"Pimpalgaon Baswant(Saykheda)"). Plan:
- `ref.markets` holds one canonical row per APMC **and** per sub-yard (`parent_market_id`).
- `ref.market_aliases` maps every source spelling (source_id, raw_name, raw_state, raw_district)
  to a market. Near matches go to a review queue in admin, with fuzzy suggestions. Rows with
  state + district and no close match create a Tier-3 market, logged as `AUTO_NEW` (ADR-008).
- Lat/long per market for weather catchments and transport-cost features.

## 7. Security and privacy (DPDP Act 2023)
- Phone numbers stored in E.164 and encrypted at rest (pgcrypto, key from env). A lookup hash is
  used for login.
- Consent timestamp and purpose stored, plus an account-deletion endpoint (hard delete of PII
  within 30 days).
- No secrets in code; `.env` locally, a secret manager in prod. Rate limits on OTP and API.

## 8. Deployment (default: Docker Compose on one VPS)
- Dev/prod parity through `docker-compose.yml`. Prod adds Caddy (TLS), nightly `pg_dump` to
  object storage, and Sentry.
- Starting size: 4 vCPU / 16 GB / 200 GB SSD is enough for all-India onion plus 10-year history
  (~25–40 M price rows, compressed).
- Scale path: managed Postgres + Timescale, separate GPU-less training box for weekly retrains.

## 9. Open questions for review
1. Hosting and budget (assumed: cloud-agnostic Docker, low-cost VPS).
2. Paid data access (assumed: free sources only; LLM news classifier optional and off by default).
3. Launch date (assumed: none, so phases run in order).
4. Should the 7 AM brief also go by WhatsApp at launch? Approved WhatsApp templates and a Business
   account take a few weeks to set up.
