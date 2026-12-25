# Model card: Agri Mind onion forecaster

> ⚠️ **SYNTHETIC DATA.** These numbers come from generated test data with known, made-up effects. They show that the pipeline works. They say **nothing** about real forecast accuracy.

**Intended use:** decision support for farmers, traders, FPOs and exporters. Daily modal price and arrival
forecasts for 1, 7, 14 and 28 days ahead, per APMC group (main yard + sub-yards), with P10/P50/P90 ranges,
an Up/Down/Stable call with a probability, and the main drivers.
**Not for:** guaranteed prices, financial advice, or automated trading.

**Data:** mandi prices (data.gov.in/Agmarknet, from 2010), arrivals and prices (MSAMB, Maharashtra), weather (Open-Meteo ERA5 +
forecasts, 19 catchment points), export policy timeline (reviewed events only), festivals (python-holidays),
exports (UN Comtrade, lagged 2 months). Trained until: 2026-12-19.

**Method:** per target and horizon, the champion is chosen from persistence, seasonal-naive and LightGBM quantile
regression (direct multi-horizon, one global model across markets) by rolling-origin backtest. LightGBM ranges are
conformally calibrated (CQR) so the 80% band covers ~80%. Drivers come from TreeSHAP values of the model actually used.

**Known limitations**
- Short-horizon prices behave close to a random walk; expect little gain over "tomorrow = today" at 1 day.
- Policy shocks (bans, duty changes) can't be predicted before they're announced. The model reacts after.
- Markets with missing main-yard reports or no weather catchment get wider ranges and lower confidence.
- Arrival history outside Maharashtra is incomplete until DMI API access or the bulk files are obtained.

**Champions**

| target | horizon | model | coverage | direction acc. |
|---|---|---|---|---|
| arrival | 1 d | lightgbm | 81% | 53% |
| arrival | 7 d | lightgbm | 79% | 55% |
| arrival | 14 d | lightgbm | 81% | 61% |
| arrival | 28 d | lightgbm | 80% | 70% |
| price | 1 d | persistence | 80% | 76% |
| price | 7 d | persistence | 80% | 32% |
| price | 14 d | lightgbm | 81% | 48% |
| price | 28 d | lightgbm | 81% | 57% |

**Top features (first LightGBM price model, share of gain)**

- arrival_yoy_28: 6.4%
- rain_anom_28: 5.0%
- days_since_policy_change: 4.8%
- arrival_sum_28: 4.7%
- modal_std_28: 4.3%
- rain_sum_28: 4.0%
- modal_mean_28: 3.8%
- doy_cos: 3.7%
- days_to_festival: 3.5%
- rain_sum_14: 3.4%
- days_since_festival: 3.4%
- modal_last: 3.4%
