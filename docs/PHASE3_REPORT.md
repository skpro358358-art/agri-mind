# Phase 3 Report: Models, backtesting, explanations

Status: **first real-data run done 21 Dec 2026** (onion, Tier 1–2 markets). Real results are in
`reports/*_real_onion.*` and summarised below. The synthetic section further down is kept as a pipeline check.
```bash
python -m app.ml.cli train-forecast --start 2016-02-01 --max-tier 2 --to-db                    # backtest + train (~16 min)
python -m app.ml.cli train-forecast --start 2016-02-01 --max-tier 2 --reuse-backtest --to-db   # train only (~2 min)
```

## Real results (onion, 21 Dec 2026)
Data: data.gov.in prices 2016 → 21 Dec 2026 plus MSAMB for the last 8 days, Open-Meteo weather (19 points),
UN Comtrade exports. 58 Tier 1–2 market groups (Tier 3 left out to keep the pooled model at ~15 min on 2 cores).
Backtest: 9 forecast dates, every 120 days from Jan 2024 to Sep 2026, ~45k scored forecasts per horizon.

| Horizon | Champion | Typical error (MAPE) | vs "no change" | 80% range covers | Direction right |
|---|---|---|---|---|---|
| 1 day | LightGBM | 6.9% | same point error, ranges 10% better | 85% | 63% |
| 7 days | **No change** (persistence) | 17.0% | LightGBM not better | 81% | 21% |
| 14 days | LightGBM | 22.0% | point error slightly worse (21.1%), ranges 3% better | 82% | 52% |
| 28 days | LightGBM | 25.6% | better (27.6%), ranges 10% better | 78% | 58% |

Plainly: onion prices are hard to forecast. The model's honest value is in **calibrated ranges** and in the
28-day view, not in beating "tomorrow = today" on the point forecast. This matches the guess written before the run.
**No arrival models:** data.gov.in has no arrival quantities, so arrival targets have no backtest and get no
model or forecast (they used to crash training). They come back once MSAMB history builds up or DMI access arrives.

### Two fixes the real data forced
1. **Group price = main yard only.** The group series used to average whichever yards reported that day, so on
   days when only a cheaper sub-yard reported (Lasalgaon on 21 Dec: Vinchur alone at ₹1,750 vs main yard ₹1,950)
   the "price" dropped and then bounced back. Forecasts started from the wrong base and predicted the bounce.
   Prices now come from the main yard only, carried forward ≤3 days. Sub-yards still count towards arrivals.
   Backtest accuracy barely changed, so the old series wasn't flattering the scores; the forecast base is now right.
2. **Confidence is checked against what happened.** The stated Up/Down/Stable confidence comes from the shape of
   the forecast range. Checked against the backtest:

   | Horizon | Stated 80–100% → actually right | Stated 40–60% → actually right |
   |---|---|---|
   | 1 day | 98% | 77% (under-confident) |
   | 14 days | 77% (over-confident) | 49% |
   | 28 days | 83% | 52% |

   The app now shows the **observed** rate (isotonic fit per horizon, `app/ml/reliability.py`,
   `reports/reliability_real_onion.json`). The stated value is kept as `raw_confidence`. Multi-day confidence is
   **capped at 85%**: 14-day calls stated ≥95% were right 92–94% of the time, but nearly all came from two
   episodes (late Dec 2024, Apr 2026) where every market moved together. Two episodes can't support "92%".

### Today's forecasts (Tier 1, base = last main-yard price)
| Market | Base | 14 days | 28 days |
|---|---|---|---|
| Lasalgaon | ₹1,950 | ₹2,362, Up 73% | ₹2,043, Up 48% (low confidence) |
| Pimpalgaon Baswant | ₹1,750 | ₹2,317, Up 85% (capped) | ₹1,822, Up 48% (low) |
| Satana | ₹1,838 | ₹2,118, Up 58% | ₹1,815, Stable (low) |
| Pune | ₹2,100 | ₹2,042, Stable (low) | ₹2,053, Stable (low) |
| Solapur | ₹1,650 | ₹1,811, Up 56% | ₹1,514, Down 53% |

The 14-day model expects a rebound after this month's fall (₹3,052 → ₹1,750 at Pimpalgaon). Its main driver is
"recent price trend". The 28-day view is much less sure. Treat these as the model's first real output, not a track record.

### Live scoring (track record)
Every published forecast is scored once its target date passes (`app/ml/score.py`, table `ml.forecast_scores`,
migration 006, daily job `score` at 05:50 IST, admin endpoint `GET /v1/admin/forecast-accuracy?days=90`).
Scoring uses the same rules as the training targets: the main yard's price on the target date or its last report
≤3 days before; a forecast waits until later prices exist, and is recorded as NO_ACTUAL after 7 days with no
report. Each score also records the "no change" error from the same base, so the report always answers
"did the model beat doing nothing?". Forecasts now store their base price and the uncalibrated confidence.

**Replay check (not a track record):** forecasts issued as of 23 Nov, 30 Nov and 7 Dec 2026, each model trained
only on data up to that date, scored on 21 Dec:

| Horizon | Scored | Error | "No change" error | 80% range covers | Direction right |
|---|---|---|---|---|---|
| 1 day | 138 | 4.4% | 4.5% | 92% | 59% (70%+ confidence calls: 92% of 25) |
| 7 days (no change) | 139 | 26.4% | 26.4% | **56%** | 11% |
| 14 days | 93 | 21.7% | 30.6% | 87% | 71% |

Three issue dates in one volatile stretch (prices rose sharply into mid-December), and the champion choice and
confidence calibration came from a backtest whose last window overlaps this period. So: the plumbing works, and the
7-day "no change" ranges were too narrow for a fast-moving market. That's worth watching in the live scores.

### Schedule change
The 06:00 forecast job used to run the full backtest every morning (~15 min per crop for Tier 1–2, much longer for
all markets). Now: backtest **weekly** (Sundays 01:30, `backtest:<crop>`), and the daily job retrains on the latest
data with the saved champions and calibration (`--reuse-backtest`, ~2 min). If no saved backtest exists yet, the
daily job runs it once. Both use `--max-tier 2`.

### Also fixed
- The app served each market's newest forecast however old it was, so a market whose main yard stopped reporting
  (Malegaon: last main-yard report 2020) would show an outdated forecast indefinitely. The API now serves nothing
  older than 3 days, and a re-run replaces that day's set instead of leaving rows from an earlier run.
- An all-empty arrivals column (any period before MSAMB data) came back from the database as objects and broke
  target building. Numeric columns are now converted explicitly.
- The scoring job dates "today" in IST; on a UTC server `date.today()` is still yesterday at 05:50 IST.

### Open items
- **Day-of-week and days-since-report are top features** for the 1-day model. That's mostly "is tomorrow a
  trading day" (closed days carry the price forward), which is legitimate but says nothing about supply and demand.
- The 14-day champion wins on range quality (pinball) while its point forecast is slightly worse than "no change".
  The champion rule only looks at pinball; consider requiring point error not to get worse too.
- Once a few weeks of live scores exist, feed them into the confidence calibration alongside the backtest.
- Tier 3 markets and other crops: same commands with `--max-tier 3` / `--commodity tomato` once backfilled.

## What was built (`backend/app/ml/`)
| Piece | What it does |
|---|---|
| `dataset.py` | Targets for 1/7/14/28 days ahead as log-ratios (works across markets of any size). No target if the future value is missing |
| `models.py` | **Persistence** ("tomorrow = today"), **seasonal naive** (last year's change), **LightGBM quantile** P10/P50/P90: one global model across markets, direct per horizon |
| Conformal calibration (CQR) | Holds out the last 120 days of training, measures how wrong the P10–P90 band was, and widens it to match. **Fixed under-coverage of 49–72% → 79–81%** |
| `evaluate.py` | Rolling-origin backtest: each origin trains only on rows whose target date is before it. Reports MAE, MAPE, sMAPE, pinball loss, 80% coverage and direction accuracy per horizon |
| `champion.py` | Per target and horizon: start from the simplest well-calibrated model, and switch only if a more complex one is **≥ 2% better**. The same rule governs weekly champion/challenger promotion |
| `direction.py` | Up/Down/Stable (±3%) from the P50, with confidence = the probability of that outcome. Below 50% the app is told to say "low confidence" |
| `explain.py` | TreeSHAP values (built into LightGBM), grouped into 9 drivers (rain & weather, arrivals, export policy, buffer stock, festivals, season…) with % impact. Summaries in **English, Hindi and Marathi** from fixed templates, so they can't invent reasons |
| `reconcile.py` | Market → state → national. Arrivals add up; prices are weighted by forecast arrivals |
| `drift.py` | PSI drift check of recent features vs the training period |
| `registry.py` | Saves models with version info, registers them in `ml.model_versions`, writes `ml.forecasts` (with summaries, model used, low-confidence flag). MLflow logging when configured |
| `report.py`, `cli.py` | Backtest report + model card (synthetic runs carry a warning banner on every page) |

## What the synthetic run showed (pipeline checks)
Full run: 9 origins (2024–2026), 4 horizons, 3 market groups, about 3.75 min on 2 CPU cores.
- **Calibration works:** LightGBM's 80% band covers 79–81% for every target and horizon.
- **Explanations work:** the generator raises prices 2–6 weeks after heavy rain. The 28-day model puts rain
  features (rain anomaly, 14/28-day rain) among its top drivers, and a test checks this.
- **Champion rule works:** for 1- and 7-day prices LightGBM gained only 0.3% and 1.4% over persistence, so
  **persistence stays champion** there. LightGBM wins at 14/28-day prices and all arrival horizons.
- **The direction label is consistent:** the first version labelled a "no change" forecast as "Up" (37%)
  because the range was lopsided. Fixed: it now says "Stable, 26% confidence, low confidence".

Sample output (synthetic group, 28 days):
> 1 कांदा: 28 दिवसांत सर्वसाधारण दर सुमारे ₹1,489/क्विंटल अपेक्षित (₹1,430–₹1,837). कल: घट, खात्री 82%.
> मुख्य कारणे: हंगामी चक्र (-9%), आवक (-5%), उत्पादन भागातील पाऊस व हवामान (-3%). हा अंदाज आहे, हमीभाव नाही.

## Deliberately not done (and why)
- **TFT / N-HiTS deep models:** these need a GPU or many CPU hours per backtest. Add them as challengers only if real
  backtests show LightGBM leaving accuracy on the table (ADR-011).
- **SARIMAX / Prophet baselines:** Prophet needs a separate compiler toolchain, and SARIMAX per market × origin
  is slow. Persistence and seasonal naive are the stronger honest baselines for daily mandi data. Either can be
  added as a model class later.
- **Real accuracy figures:** blocked on the backfill (Phase 1/2 network access + data.gov.in key).

## What to expect on real data (an informed guess, not a promise)
Expect bigger errors than in the synthetic run, especially around policy announcements and unseasonal-rain
shocks, which can't be predicted before they happen. Expect 1-day price forecasts to be close to
"tomorrow = today". The useful signal should be in 14–28-day prices and in arrivals.
