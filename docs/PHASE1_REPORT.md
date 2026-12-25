# Phase 1 Report: Onion price and arrival ingestion

Status: code complete and tested against real data. **data.gov.in onion backfill done 21 Dec 2026** for the 38
district names in `data/seed/datagovin_districts.csv` (see "Backfill results" below).

## What the sources actually offer (checked live on 20 Dec 2026)

| Source | Prices | Arrivals | History | Automated access | Verdict |
|---|---|---|---|---|---|
| **data.gov.in** "Variety-wise Daily Market Prices" (resource `35985678-…`) | ✅ min/modal/max | ❌ none | 2010 → today (Nashik onion alone: 72,613 rows) | ✅ official API, free key, GODL licence | **Main source for 10-year price history, all India** |
| **MSAMB** (msamb.com) | ✅ | ✅ quintals | Rolling last ~8 days only | ✅ public HTML, no CAPTCHA | **Daily prices and arrivals for all Maharashtra APMCs and sub-yards** |
| **Agmarknet 2.0** (agmarknet.gov.in, new since Nov 2025) | ✅ | ✅ | Long | ❌ reports need a **CAPTCHA** per request; market list needs login | **Not scraped.** Open reference lists only (states/districts/LGD, commodities/varieties) |
| CEDA Ashoka Agmarknet mirror | ✅ | ✅ tonnes | 2000/2001 → Feb 2022 | Bulk CSV download | Candidate for **arrival history**. Licence must be confirmed first |

### The arrival-history gap
data.gov.in gives 10+ years of prices but no arrival quantities. MSAMB has arrivals but only about 8 days back.
Plan, in order of preference:
1. **Ask DMI for official Agmarknet API access.** The Chief Data Officer listed on data.gov.in for this
   dataset is at the Directorate of Marketing & Inspection, Faridabad. Agmarknet 2.0 has an internal
   API-config feature, so access for registered partners looks possible.
2. **CEDA bulk files** for arrivals 2001–Feb 2022, once the licence is confirmed.
3. **Collect MSAMB every day from now on.** Arrival history for Maharashtra builds up automatically.
4. Gap from Mar 2022 to today for non-Maharashtra arrivals: get it from (1), or mark it as missing.
   Never estimate it silently. Phase 3 models can use price history alone where arrivals are missing.

## What was built
- `connectors/msamb.py`: parser for the real HTML. Converts Marathi variety names (लाल→Red, उन्हाळी→Unhali,
  पोळ→Pole, …) and quintals to tonnes, and rejects rows reported in pieces (नग).
- `connectors/datagovin.py`: paginated API client. Handles the mandatory state/district filters, keeps the key
  out of logs and raw archives, and accepts a single-day filter for daily top-ups.
- `connectors/agmarknet_ref.py`: open reference endpoints only. Documents why price reports are not scraped.
- `pipeline/clean.py`: validation, plus merging of same-day duplicate rows (e.g. Kopargaon reports twice):
  arrivals summed, modal weighted by arrivals, row flagged.
- `pipeline/markets.py`: market-name matching. Source alias → exact name → fuzzy match within the same
  state (≥ 0.92) → admin review queue. data.gov.in rows that carry a state and district and have no close
  match create a new Tier 3 market (logged as `AUTO_NEW`). MSAMB rows, which have no district, never do.
- `pipeline/load.py` + `flows.py`: reference seeding, run tracking, raw-file archive, idempotent upserts, and a CLI.
- Seeds: 37 states with spelling variants (Keralam, Uttrakhand, Pondicherry…), 70 priority markets, and
  94 MSAMB Marathi → canonical market mappings, sub-yards linked to their parent APMC.
- TimescaleDB is now optional in the migration, so the schema also runs on plain Postgres for tests.

## Verified on real data
The real MSAMB snapshot (`data/snapshots/msamb_onion_2026-12-20_subset.tsv`, 123 rows, 13–20 Dec 2026) loaded
into Postgres 16 with **0 unmatched markets**. 120 rows loaded, 2 rejected (Shevgaon, units in pieces),
and 1 duplicate merged (Kopargaon). Reloading changes nothing.

Red onion, latest week (arrival-weighted modal, Rs/qtl, main yard + sub-yards):

| APMC | 14 Dec | 19 Dec | Arrivals 19 Dec (qtl) |
|---|---|---|---|
| Lasalgaon | 2,231 | 1,928 | 24,712 |
| Pimpalgaon Baswant (Pole) | 2,250 | 1,850 | 21,189 |
| Satana | 1,995 | 1,840 (18 Dec) | 8,450 (18 Dec) |
| Solapur | 1,900 | 1,650 | 41,919 |

## Data-quality findings to carry into Phase 3
- **Missing main-yard days:** Pune main yard didn't report on 18–19 Dec; only sub-yards did. Rolled-up totals
  must check that the main yard reported, or the market looks like it collapsed.
- Agmarknet's Tamil name for onion (பூண்டு) is actually "garlic". We keep our own translated names.
- Names differ by source: "Chandvad" (data.gov.in) = Chandwad. Ahmednagar is now "Ahilyanagar" and
  Aurangabad is "Chattrapati Sambhajinagar" in Agmarknet. All handled through aliases.

## Backfill results (21 Dec 2026)

Onion, data.gov.in, every district holding a Tier 1 or Tier 2 market (38 district names, old and new):

| | |
|---|---|
| Rows fetched | 423,997 (matches the API's `total` for every district) |
| Rows stored | 358,403 market-days across 258 markets (300,515 from 2010 on; the feed goes back to 2001) |
| Rejected | 11 (7 with min > max, 4 above Rs 1,00,000/qtl, e.g. Kalvan 23 Dec 2024 = 917,588,483) |
| Unmatched markets | 0. 110 new Tier 3 markets were created automatically (`AUTO_NEW`) |
| Date range | 2001-01-10 → 2026-12-20 |

The gap between fetched and stored is same-day merging (several variety/grade reports for one market-day)
and old/new market names landing on the same market. Where old and new names overlap, the prices were
checked to be identical first (Bangalore/Bengaluru 157 days, Hubli (Amaragol)/Hubballi 24, Bijapur/Vijayapura 20).

By state: Maharashtra 194,125 rows (141 markets), Madhya Pradesh 44,101, Karnataka 26,704, Gujarat 25,718,
Delhi 19,578, Telangana 15,894, Andhra Pradesh 9,956, Rajasthan 9,549, Uttar Pradesh 5,198, West Bengal 4,122,
Bihar 3,376, Tamil Nadu 82 (Chennai stops in 2014).

Tier 1 coverage: every Tier 1 market has data from 2010 to 19–20 Dec 2026, about 150–270 trading days a year in
this feed (Vinchur, Pune-Moshi and Pune-Manjri start in 2020). Niphad has 1 day in 2014.

**Cross-check:** for 14–20 Dec 2026, data.gov.in modal prices match the MSAMB snapshot to the rupee for Lasalgaon,
Pimpalgaon Baswant, Satana, Pune, Moshi and Manjri. Niphad 15 Dec (2,700 vs 2,200) and Saykheda 17 Dec
(1,960.5 vs 1,941) differ, most likely a different variety row.

### What the backfill found, and what changed
- **District renames split history.** data.gov.in keeps old rows under the old district name and recent rows under
  the new one: Ahmednagar/Ahilyanagar (28,440 vs 2,354 rows), Sholapur/Solapur (12,871 vs 867),
  Bangalore/Bengaluru, Bijapur/Vijayapura. Delhi is State `NCT of Delhi`. Vashi is district `Mumbai`, market
  `Mumbai`. Both names are now in `data/seed/datagovin_districts.csv`, and `markets.canonical_district()` maps old
  names to new on load so markets don't split across two districts.
- **Tier 1 names didn't match.** `Kalvan`, `Pimpalgaon`, `Lasalgaon(Niphad)`, `Lasalgaon(Vinchur)`,
  `Pimpalgaon Baswant(Saykheda)`, `Sinner` fell between the fuzzy thresholds and went to review (about 24k
  rows), or were created as duplicate markets. 79 data.gov.in aliases added to `market_aliases.csv`, including the
  MP and Rajasthan `(F&V)` yards. Those yards report different prices from the town's grain yard on the same day
  (Indore: 136 overlapping days, all different), so they are sub-yards, not merged.
- **Two cleaning gaps.** A row with min > max (Delhi 2008: max 0) passed validation and then broke the whole
  district's load on the database check. One feed typo was 917 million Rs/qtl and overflowed the column. Both
  are now rejected with a reason. Prices are never swapped or guessed.
- **The server can be very slow** (about 3 KB/s on 21 Dec afternoon), and 1,000-row JSON pages hit the 60 s
  timeout and retried for ever. The connector now uses `format=csv` (about 1/6 the bytes, same fields) with a
  180 s timeout. It got through about 2,800 rows a minute at the slowest and far more when the server recovered.

### MSAMB fix (21 Dec)
MSAMB's `DataGridBind` began returning 200 with an empty body, and the daily run reported SUCCESS with 0 rows.
The site's own page still calls the same URL, but the server now requires the price page as `Referer`
(no cookie or XHR header needed; our bot user agent is fine). The connector sends it, and an empty body now
raises `EmptyResponseError` so the run is marked FAILED instead of silently loading nothing. 13 Marathi
aliases added (Shrirampur, Dindori, Ghoti, Sinnar sub-yards, Islampur, Pandharpur, Panvel, Ratnagiri…).
Live run 21 Dec: onion 455 rows with arrivals for 14–21 Dec (3 rejected: Shevgaon in pieces), tomato 290,
potato 182, garlic 90, all markets matched. Arrival history builds up from here at ~8 days per pull.

### Still open
- 110 `AUTO_NEW` markets need a look in the admin review screen. Mostly real smaller APMCs and private markets
  (Pattikonda, Kamthi, Karad…). `Kada` vs `Kada(Ashti)` and `Shahdara` vs the Gazipur F&V market were left
  separate on purpose.
- Only priority districts are done. Tier 3 (every other onion district in India) is still to come.
- Other crops (tomato, potato, garlic) are not backfilled yet: `--commodity tomato --priority`.

## To run the backfill
```bash
export DATA_GOV_IN_API_KEY=...            # in .env, never in chat or code
python -m app.pipeline.flows seed
python -m app.pipeline.flows datagovin-backfill --priority                    # onion, all priority districts
python -m app.pipeline.flows datagovin-backfill --priority --commodity tomato
python -m app.pipeline.flows datagovin-replay data/raw/datagovin              # reload saved pages, no network
```
**Skip the download on your server:** unpack `datagovin_raw_onion_2026-12-21.tar.gz` into `backend/data/raw/` and
run `seed` then `datagovin-replay data/raw/datagovin`. That loads the same 358k rows in about 3 minutes, needs no
network, and works on TimescaleDB (it goes through the normal loader). Then run `--priority` to top up anything
newer; districts already loaded are skipped. (The `.dump` file is a plain-Postgres copy for local inspection.)

`--priority` runs one committed run per district and skips districts already loaded, so it can be
interrupted and restarted. After adding aliases, `datagovin-replay` reloads the saved raw pages without
fetching again.
