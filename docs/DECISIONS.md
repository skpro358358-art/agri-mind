# Architecture Decision Records

## ADR-001: Market scope
**Decision:** Cover all onion-reporting APMCs in India from Phase 1, in three tiers.
Tier 1 = Lasalgaon (+ Vinchur, Niphad sub-yards), Pimpalgaon Baswant, Satana, Pune, Solapur.
**Why:** User request. Tiering keeps QA and model tuning focused while coverage stays national.

## ADR-002: PostgreSQL + TimescaleDB as the single store
**Decision:** One Postgres with Timescale hypertables for prices, weather and forecasts.
**Why:** Relational joins (markets, users) and time-series in one place; compression keeps 10 years
of all-India data small. Cheap to run on one VPS.

## ADR-003: Prefect for pipelines, Celery not needed initially
**Decision:** Prefect 2 flows for ingestion/retrain/inference/notification scheduling.
**Why:** Built-in retries, run history UI and cron with timezones. Celery can be added for
high-volume notification fan-out if FCM batching isn't enough.

## ADR-004: Store every source separately, then reconcile
**Decision:** `mkt.market_prices` keeps one row per source; `mkt.v_prices_canonical` chooses the best.
**Why:** Auditability and the "never silently fabricate" rule.

## ADR-005: Arrivals stored in tonnes, prices in Rs/quintal
**Decision:** Match Agmarknet's native units; convert in the API/UI (1 tonne = 10 qtl).

## ADR-006: Cloud-agnostic Docker Compose (provisional)
**Decision:** Pending user input on hosting/budget. Everything runs in containers with S3-compatible
storage (MinIO), so moving to AWS Mumbai / GCP later is configuration only.

## Assumptions pending confirmation
- Free data sources only; LLM classifier off by default (`LLM_PROVIDER=none`).
- No fixed launch date.

## ADR-007: Don't scrape CAPTCHA-protected sources
**Decision:** Agmarknet 2.0 price/arrival reports require a CAPTCHA, so we don't automate them. We use data.gov.in
(the official open feed of the same data) for prices, MSAMB for Maharashtra arrivals, and we ask DMI for API access.
**Why:** A CAPTCHA signals the publisher doesn't want automated access. Getting around it risks being blocked and
undermines trust in the product.

## ADR-008: When a new market may be created automatically
**Decision:** A source row that carries state and district and has no close match (fuzzy < 0.75) creates a Tier 3
market (`AUTO_NEW`, visible in admin). Near matches (0.75–0.92) go to the review queue. Sources without a district
(MSAMB) never create markets.
**Why:** "All APMCs" means about 1,000+ onion markets. Hand-curating each one doesn't scale, but merging two
different towns (e.g. Chandgad and Chandwad) silently would corrupt data.

## ADR-009: Models use only reviewed policy events
**Decision:** `policy_features` ignores events with `is_reviewed = false` unless explicitly asked. Headline-classifier
output and dates entered from memory stay unreviewed until an admin checks them against a source.
**Why:** One wrong ban date would teach the model a false cause for a price spike.

## ADR-010: Weather forecasts keep their issue date
**Decision:** Forecast rows are keyed by (point, issued_on, obs_date). Features use only the forecast issued on day t.
**Why:** Backtests must see the forecast that existed then, not today's hindsight.

## ADR-011: LightGBM + simple baselines first; deep models only if they earn it
**Decision:** Champions come from persistence, seasonal naive and LightGBM quantile models. TFT/N-HiTS are deferred.
**Why:** On 2 CPU cores the full backtest takes about 4 minutes with LightGBM; deep models would take hours and need a GPU
to iterate. They join as challengers only if real backtests show a gap.

## ADR-012: Calibrated ranges and simplest-adequate champions
**Decision:** LightGBM ranges are conformally calibrated (CQR). A more complex model becomes champion only if it is ≥ 2%
better on pinball loss than the simpler one.
**Why:** Farmers act on the range and the direction. Overconfident bands or noise-level "wins" would mislead them.

## ADR-013: Account deletion erases immediately
**Decision:** `DELETE /v1/me` hard-deletes the user, and the cascade removes subscriptions, devices, alert rules,
alert events and notifications. No soft-delete grace period.
**Why:** Simplest way to honour withdrawal of consent under the DPDP Act 2023. Market data is not personal and is kept.

## ADR-014: Briefs and alerts use fixed templates
**Decision:** The 7 AM brief, alerts and OTP texts come from reviewed templates in en/hi/mr, not free LLM text.
**Why:** No invented reasons or numbers. The same templates can be registered for DLT (SMS) and WhatsApp approval.

## ADR-015: One commodity catalogue, codes read from the sources
`data/seed/commodities.csv` holds each crop's Agmarknet id, MSAMB code, HS codes and advisor defaults; everything
else reads it. Codes were taken from the live Agmarknet commodity list and the MSAMB dropdown (21 Dec 2026). Guessing
would have been wrong for several (e.g. Agmarknet garlic is 25, tomato 65). New crops start switched off.

## ADR-016: Export outlook stays simple and labelled
Monthly export volumes per destination are lumpy and policy-driven. A 3-month outlook = same month last year ×
recent year-on-year growth, with a band from past year-on-year changes, shown only with 15+ months of history and
labelled "simple estimate". A learned model can replace it once a backtest shows it beats this.

## ADR-017: Single-server operations without extra services
Production runs on one server: a small IST scheduler (`app.jobs`) instead of a Prefect server, tracked SQL
migrations (`app.core.migrate`) instead of initdb, local raw-payload storage unless S3 is configured, Caddy for HTTPS.
Fewer moving parts for a small team; Prefect wrappers remain for when the job count grows.
