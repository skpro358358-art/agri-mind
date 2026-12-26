# Model card: Agri Mind onion forecaster


**Intended use:** decision support for farmers, traders, FPOs and exporters. Daily modal price and arrival
forecasts for 1, 7, 14 and 28 days ahead, per APMC group (main yard + sub-yards), with P10/P50/P90 ranges,
an Up/Down/Stable call with a probability, and the main drivers.
**Not for:** guaranteed prices, financial advice, or automated trading.

**Data:** mandi prices (data.gov.in/Agmarknet, from 2010), arrivals and prices (MSAMB, Maharashtra), weather (Open-Meteo ERA5 +
forecasts, 19 catchment points), export policy timeline (reviewed events only), festivals (python-holidays),
exports (UN Comtrade, lagged 2 months). Trained until: 2026-12-26.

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
| price | 1 d | lightgbm | 85% | 63% |
| price | 3 d | persistence | 81% | 33% |
| price | 7 d | xgboost | 81% | 45% |
| price | 15 d | xgboost | 81% | 51% |
| price | 30 d | lightgbm | 77% | 57% |
| price | 60 d | xgboost | 71% | 62% |
| price | 90 d | lightgbm | 75% | 68% |

**Top features (first LightGBM price model, share of gain)**

- group_id: 28.7%
- dow: 21.5%
- days_since_report: 20.4%
- modal_vs_mean_28: 8.3%
- n_obs_28: 7.5%
- spread_ratio: 5.9%
- modal_chg_7: 1.7%
- modal_std_28: 1.6%
- doy_cos: 1.4%
- main_reported: 0.6%
- woy_cos: 0.5%
- modal_mean_7: 0.4%
