# Seed data

- `onion_markets_priority.csv` lists Tier 1 and Tier 2 onion markets. Names are canonical
  display names. Source spellings are mapped through `ref.market_aliases` in Phase 1.
  Tier 3 (every other onion-reporting APMC in India) is discovered automatically from Agmarknet
  and data.gov.in. Coordinates are left blank on purpose: Phase 1 geocodes them from LGD/OSM and
  records where each one came from, rather than guessing.
- The list will be checked against Agmarknet's market master in Phase 1. Markets that don't
  match are flagged for review, not dropped.

## hort_estimates.csv
Government of India (Dept. of Agriculture & Farmers Welfare) area and production estimates of horticulture crops:
`final` for a finished crop year, `AE1`/`AE2`/`AE3` = first/second/third advance estimates (provisional) of the current
crop year (July–June). Area in lakh hectares, production in lakh tonnes; blank = not published in the cited source.
Add a row per crop/state each time the ministry releases new estimates (usually March, June, November); the app picks
the newest release of the newest crop year and compares it with the previous year's final figure.
