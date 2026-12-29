# Data-Source Inventory

Status legend: **P1** = needed in Phase 1, **P2** = Phase 2, **P6** = later.
Access: `API` (official API), `FILE` (bulk download), `WEB` (structured portal, scrape politely),
`MANUAL` (curated by admin). Every connector logs its runs in `raw.ingestion_runs`, keeps raw files,
and respects the site's robots and terms. Endpoints, terms and formats are **re-verified at the
start of each phase** because government portals change often.

## A. Mandi prices and arrivals (core)
| Source | What | Coverage | Access | Phase | Notes |
|---|---|---|---|---|---|
| **Agmarknet 2.0** (agmarknet.gov.in, API at api.agmarknet.gov.in/v1) | Daily price + arrivals (tonnes) | All-India, 4,367 mandis | Reference lists open; **price/arrival reports need CAPTCHA; market list needs login** | P1 (reference only) | Verified 20 Dec 2026. Not scraped. Request official API access from DMI. Onion = commodity id 23 |
| **data.gov.in** – "Variety-wise Daily Market Prices Data of Commodity" (resource 35985678-0d79-46b4-9ed6-6f13308a1d24) | Min/modal/max price, variety, grade. **No arrivals** | All-India, **2010 →**, updated daily | API (free key), GODL licence | P1 | **Main price-history source.** State+District filters mandatory. Needs `DATA_GOV_IN_API_KEY` |
| CEDA Ashoka Agmarknet mirror | Price + arrival (tonnes) | All-India 2000/2001 → Feb 2022 | FILE (bulk CSV) | P1 | Candidate for arrival history; confirm licence first |
| **MSAMB** (Maharashtra State Agricultural Marketing Board) | Daily prices **and arrivals (quintals)**, all APMCs and sub-yards, Marathi names | Maharashtra, rolling ~8 days | WEB (public HTML, no CAPTCHA) | P1 | **Built.** `DataGridBind?commodityCode=08035` (onion). Collected daily so Maharashtra arrival history builds up |
| **e-NAM** (enam.gov.in) | Trade-level prices for integrated mandis | e-NAM APMCs | WEB | P2 | Extra signal; partial coverage. |
| **NHRDF** (nhrdf.org) | Onion/garlic prices and arrivals at key markets, area/production | Onion focus | WEB/FILE | P1 | Good long-run onion series for Lasalgaon and others; used to validate history. |
| **Lasalgaon / Pimpalgaon APMC sites** | Daily auction summary | Single APMC | WEB | P2 | Only if reliably published; fallback for Tier 1. |
| **Dept. of Consumer Affairs – PMS** | Daily retail and wholesale prices in ~500 centres | All-India | WEB/FILE | P2 | Retail side and policy trigger signal. |

## B. Production, area and stocks
| Source | What | Access | Phase |
|---|---|---|---|
| NHB Horticulture Database | State-wise area/production/yield, monthly wholesale prices | FILE/WEB | P2 |
| Ministry of Agriculture (DA&FW) advance estimates | Season-wise horticulture estimates | FILE | P2 |
| NAFED / NCCF buffer stock announcements | Procurement and release volumes | MANUAL + news | P2 |
| Crop calendars (kharif, late kharif, rabi onion by state) | Sowing and harvest windows | MANUAL seed | P2 |

## C. Trade / export
| Source | What | Access | Phase |
|---|---|---|---|
| UN Comtrade (HS 070310 onions & shallots, etc.) | Monthly partner-wise qty/value | API (free tier, rate-limited) | P2 |
| UN Comtrade, yearly (HS 070310) | Every reporting country's exports to the World, and buyers of the top 15 exporters (Global tab, `ext.trade_annual`). Country names from `data/seed/comtrade_areas.csv` | Public preview API, no key; weekly refresh of the two latest years | P6 |
| APEDA AgriExchange | India export by country/product | WEB | P2 |
| DGCI&S | Official monthly trade | FILE (some paid) | P6 |
| ITC Trade Map | Competitor exporters (China, Egypt, Pakistan, Netherlands…) | Paid, or manual export | P6 |
| FAOSTAT | Production/trade, annual | API | P6 |
| USDA FAS GAIN reports | Country market reports | WEB | P6 |

## D. Weather and climate
| Source | What | Access | Phase |
|---|---|---|---|
| **Open-Meteo** (historical + forecast) | Daily temp, rain, humidity, soil moisture; 16-day forecast | API (free, non-commercial; commercial plan needed at launch) | P2 |
| NASA POWER | Long-run daily agro-met by lat/lon | API (free) | P2 |
| IMD | District rainfall, monsoon progress, warnings | WEB | P2 |
| NOAA CPC ONI | El Niño / La Niña index (monthly) | FILE | P2 |
| Sentinel-2 / MODIS NDVI (via Google Earth Engine or Copernicus) | Crop vigour in onion districts | API | P6 |

## E. Policy and news
| Source | What | Access | Phase |
|---|---|---|---|
| DGFT notifications | Export bans, MEP, export policy changes | WEB | P2 |
| CBIC / Ministry of Finance | Export duty notifications | WEB | P2 |
| PIB releases | Govt announcements (buffer stock, stock limits) | RSS/WEB | P2 |
| GDELT + Marathi/Hindi/English news RSS | News volume, sentiment, events | API/RSS | P2 |
| LLM event classifier | News → structured `ext.policy_events` (needs review) | Optional paid API | P2 |

## F. Macro and calendar
| Source | What | Access | Phase |
|---|---|---|---|
| RBI reference rates | USD/INR, plus BDT, LKR, MYR, AED via cross rates | WEB/FILE | P2 |
| PPAC | Diesel retail prices | WEB | P2 |
| MoSPI CPI | CPI food, vegetables | FILE | P2 |
| Festival calendar | Diwali, Navratri, Ganesh, Eid, Ramzan, etc. (regional) | MANUAL seed, yearly | P2 |
| Freight indices | Container/reefer rates | MANUAL or paid | P6 |

## Synthetic / sample data policy
- Development fixtures live in `data/sample/` and load with `is_synthetic = true`.
- The API returns `is_synthetic` on every series; the UI shows a "Sample data" badge.
- Production builds refuse to start if synthetic rows exist in production tables
  (startup check in Phase 4).

## Known risks
| Risk | Mitigation |
|---|---|
| Agmarknet layout/API changes, downtime | Raw-file archive, multiple sources (data.gov.in, MSAMB, NHRDF), connector contract tests |
| Market name inconsistencies | `ref.market_aliases` + admin review queue (see ARCHITECTURE §6) |
| Missing days, zero arrivals, unit errors (Rs/kg typed as Rs/qtl) | Validation rules: min ≤ modal ≤ max, robust z-score outliers, unit-scale heuristics; rows flagged, never silently fixed |
| Open-Meteo licence for commercial use | Budget for their commercial API tier or switch to NASA POWER + IMD |
| Comtrade free-tier rate limits | Monthly batch with caching |
