# Model card: Agri Mind onion forecaster


**Intended use:** decision support for farmers, traders, FPOs and exporters. Daily modal price and arrival
forecasts for 1, 7, 14 and 28 days ahead, per APMC group (main yard + sub-yards), with P10/P50/P90 ranges,
an Up/Down/Stable call with a probability, and the main drivers.
**Not for:** guaranteed prices, financial advice, or automated trading.

**Data:** mandi prices (data.gov.in/Agmarknet, from 2010), arrivals and prices (MSAMB, Maharashtra), weather (Open-Meteo ERA5 +
forecasts, 19 catchment points), export policy timeline (reviewed events only), festivals (python-holidays),
exports (UN Comtrade, lagged 2 months). Trained until: 2026-12-21.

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
| price | 7 d | persistence | 81% | 21% |
| price | 14 d | lightgbm | 82% | 52% |
| price | 28 d | lightgbm | 78% | 58% |

**Top features (first LightGBM price model, share of gain)**

- group_id: 31.3%
- dow: 23.3%
- days_since_report: 20.6%
- n_obs_28: 8.3%
- modal_vs_mean_28: 5.4%
- spread_ratio: 4.3%
- modal_chg_7: 2.5%
- modal_std_28: 1.0%
- doy_cos: 0.8%
- main_reported: 0.6%
- modal_mean_7: 0.4%
- month: 0.3%
