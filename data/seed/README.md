# Seed data

- `onion_markets_priority.csv` lists Tier 1 and Tier 2 onion markets. Names are canonical
  display names. Source spellings are mapped through `ref.market_aliases` in Phase 1.
  Tier 3 (every other onion-reporting APMC in India) is discovered automatically from Agmarknet
  and data.gov.in. Coordinates are left blank on purpose: Phase 1 geocodes them from LGD/OSM and
  records where each one came from, rather than guessing.
- The list will be checked against Agmarknet's market master in Phase 1. Markets that don't
  match are flagged for review, not dropped.
