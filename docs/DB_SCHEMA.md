# Database Schema Notes

The full DDL is in `db/migrations/001_init.sql`.

| Schema | Tables | Purpose |
|---|---|---|
| `ref` | states, districts, markets, market_aliases, commodities, varieties, countries, calendar_events, data_sources | Reference and master data, admin-editable |
| `raw` | ingestion_runs, raw_files, rejected_rows | Audit trail: every loaded row links to a run and a raw file |
| `mkt` | market_prices (hypertable), v_prices_canonical (view) | Daily price/arrival, one row per source |
| `ext` | weather_points, market_catchments, weather_daily, trade_flows, policy_events, news_items, macro_series | External drivers |
| `ml` | features_daily, model_versions, forecasts | Feature store, model registry mirror, P10/P50/P90 forecasts with drivers |
| `app` | users, devices, subscriptions, notification_prefs, alert_rules, notifications | Users and messaging |

## Key choices
- **Market hierarchy:** state → district → market, with sub-yards linked by `parent_market_id`
  (e.g. Vinchur and Niphad → Lasalgaon). Aggregates can include or exclude sub-yards.
- **NULL ≠ 0:** an unreported arrival is NULL, never 0.
- **Weather forecast vintages:** `issued_on` keeps what was known on each day, so backtests use
  only past information (no look-ahead leakage).
- **Forecast levels:** market/state/national rows in one hypertable, enabling hierarchical
  reconciliation checks.

## `mkt.market_prices.quality_flags` bitmask
| Bit | Value | Meaning |
|---|---|---|
| 0 | 1 | Rejected (excluded from canonical view) |
| 1 | 2 | Price order violated (min > modal or modal > max) and auto-swapped |
| 2 | 4 | Outlier: robust z > 4 vs 28-day market median |
| 3 | 8 | Suspected unit error (Rs/kg entered as Rs/qtl) |
| 4 | 16 | Arrival missing |
| 5 | 32 | Late report (loaded > 24 h after price_date) |
| 6 | 64 | Conflicts with another source by > 10% |
| 7 | 128 | Imputed (never sent to users as an observed value) |
| 8 | 256 | Several same-day reports merged (arrivals summed, modal weighted by arrivals) |
