# Phase 2 Report: Weather, policy, trade, calendar, and the feature store

Status: code complete and tested end to end on real Postgres with real sample data. The bulk downloads
(10 years of weather and trade) run on your server, or here once the domains are allowed.

## Sources (checked live on 20 Dec 2026)
| Data | Source | Access | Notes |
|---|---|---|---|
| Weather history | Open-Meteo archive (ERA5) | Free API, many points per call | About 5-day delay; days not yet available are skipped, never filled. **Commercial use needs a paid Open-Meteo plan** (or NASA POWER + IMD) |
| Weather forecast | Open-Meteo forecast | Free API | 16 days. Each forecast is stored with its **issue date**, so backtests only see what was known then |
| Weather points | Open-Meteo geocoding | Free | 19 points around the Tier 1 markets, **each checked against its district**. The geocoder's first answer was wrong for "Deola" (picked Beed) and "Shirur" (picked Nashik district); both fixed |
| Exports | UN Comtrade (HS 070310) | Public preview endpoint, no key | June 2025: India → World 100,191 t, USD 27.4 M (≈ USD 273/t). Top buyers: Sri Lanka, Malaysia, UAE, Nepal |
| Policy | Curated timeline + headline classifier | Manual, with sources | 10 reviewed events 2023–2026, each with an official/news source. 2 earlier bans (2019, 2020) entered from memory and marked **unreviewed**: the models ignore them until checked |
| Festivals/holidays | `holidays` Python library (India + Maharashtra) | Package | Diwali, Dussehra, Holi, both Eids, Ganesh Chaturthi, Gudi Padwa, etc. for every year. Nothing typed in by hand |

### Policy timeline used by the models
| From | To | Event |
|---|---|---|
| 19 Aug 2023 | 31 Dec 2023 | 40% export duty |
| 29 Oct 2023 | 31 Dec 2023 | MEP USD 800/t |
| 8 Dec 2023 | 3 May 2024 | Export ban |
| 4 May 2024 | 12 Sep 2024 | 40% duty + MEP USD 550/t |
| 13 Sep 2024 | 31 Mar 2025 | 20% duty, MEP scrapped |
| 1 Apr 2025 | — | Duty withdrawn (Notification 19/2025-Customs) |
| 15 May 2026 | — | Buffer procurement starts (target 2 LMT) |
| 4 Jul 2026 | — | Buffer procurement price raised to Rs 2,125/qtl |
| 26 Aug 2026 | (120-day window) | Buffer release begins |

There was **no export ban in 2026**. Exporters asked the government not to impose one after the spring
hailstorms and heatwave, and none followed.

## Feature store v1 (`app/features/build.py`)
One row per **APMC group** (main yard + sub-yards) per day, about 60 features, stored as JSON in `ml.features_daily`:
- **Price:** latest modal (arrival-weighted across sub-yards), lags 1/7/14/28 days, 7- and 28-day means,
  28-day volatility, 7- and 28-day change, distance from the 28-day mean, min–max spread.
- **Arrivals:** latest, 7- and 28-day totals, surge ratio (7-day vs 28-day average), year-on-year.
- **Data quality:** whether the main yard reported, days since the last report, observations in the last 28 days.
- **Calendar:** day of week, season (kharif arrivals, late kharif, rabi harvest, rabi storage), days to/since
  a major festival, public holiday.
- **Policy:** export ban, duty %, MEP, days since the last policy change, buffer release active,
  procurement price.
- **Weather (catchment average):** rain over 7/14/28 days, rainy days, heavy-rain days (≥ 64.5 mm, IMD),
  mean max/min temperature, humidity, heat days (≥ 40 °C), cold days (≤ 8 °C), rain anomaly vs earlier years,
  **7-day forecast rain and max temperature**.
- **Exports:** India → World tonnage, USD per tonne, and year-on-year, **lagged 2 months** to match
  Comtrade's publication delay.

### Guarding against "peeking into the future"
Every feature for day *t* uses only data available by the end of day *t*. One test builds features
from data up to 17 Dec, then from data up to 20 Dec, and checks that the features for days up to 17 Dec
are identical.

### Missing values
A missing value stays missing (null), never a guess. Examples: the 7-day lag when that day wasn't reported,
and the rain anomaly when there are fewer than 3 years of history.

## Real-data check (Lasalgaon group, 19 Dec 2026)
Modal ₹1,928/qtl (Lasalgaon + Niphad + Vinchur, weighted by arrivals), arrivals 2,471 t, no rain in 28 days,
7-day mean max temperature ≈ 28.5 °C, forecast dry for the next 7 days, export duty 0%, buffer release
still active, procurement price ₹2,125.

## To run the bulk downloads
```bash
python -m app.pipeline.flows seed-phase2
python -m app.pipeline.flows weather-archive --start 2016-01-01 --end 2026-12-15
python -m app.pipeline.flows comtrade --start 2016-01 --end 2026-10
python -m app.pipeline.flows weather-forecast          # daily, ~23:45 IST
python -m app.pipeline.flows features --start 2016-02-01 --end 2026-12-19
```

## Still open (carried to later phases)
- Weather catchment weights are equal for now. Weight them by each taluka's onion area in Phase 3.
- Macro series (USD/INR, diesel, CPI) and NDVI: interfaces are planned, but the sources are blocked here. Add in Phase 3 if backtests show value.
- Weather points so far cover only the 5 Tier 1 markets plus Umrane, Yeola and Chandwad. Other-state markets need catchments before forecasts there.
- Verify the 2019/2020 ban dates against DGFT notifications, then mark them reviewed.
