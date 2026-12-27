"""Backtest report + model card (Markdown). Synthetic runs carry a banner on every page."""
from __future__ import annotations

from datetime import UTC, datetime

import pandas as pd

BANNER = ("> ⚠️ **SYNTHETIC DATA.** These numbers come from generated test data with known, made-up effects. "
          "They show that the pipeline works. They say **nothing** about real forecast accuracy.\n")


def _table(df: pd.DataFrame, cols: list[str], fmt: dict) -> str:
    head = "| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n"
    body = ""
    for r in df[cols].itertuples(index=False):
        body += "| " + " | ".join(fmt.get(c, "{}").format(v) for c, v in zip(cols, r)) + " |\n"
    return head + body


def backtest_report(metrics: pd.DataFrame, skill: pd.DataFrame, champions: pd.DataFrame, info: dict,
                    synthetic: bool) -> str:
    fmt = {"MAPE": "{:.1f}", "sMAPE": "{:.1f}", "MAE": "{:,.0f}", "pinball": "{:,.1f}", "coverage_80": "{:.0f}%",
           "direction_acc": "{:.0f}%", "pinball_skill_%": "{:+.1f}%", "n": "{:,}"}
    s = "# Backtest report\n\n" + (BANNER if synthetic else "")
    if "first_origin" in info:
        s += (f"\nGenerated {datetime.now(UTC):%Y-%m-%d %H:%M} UTC · origins {info['first_origin']} → "
              f"{info['last_origin']} every {info['step_days']} days · horizons {list(info['horizons'])} days · "
              f"{info['n_groups']} market groups\n\n")
    else:
        s += f"\nGenerated {datetime.now(UTC):%Y-%m-%d %H:%M} UTC · {', '.join(f'{k}: {v}' for k, v in info.items())}\n\n"
    cols = ["target", "horizon", "champion", "pinball", "coverage_80", "direction_acc"]
    gate = [c for c in ("model_tested", "baseline", "gain_pct", "gain_lo", "gain_hi", "served_by_rule") if c in champions]
    s += "## Champion per target and horizon\n\n" + _table(champions, cols + gate, fmt)
    if gate:
        s += ("\nServed only if WAPE is at least 2% lower than the best baseline and the lower end of the 90% range "
              "of that gain (bootstrap over forecast date x market blocks) is above zero; otherwise the baseline "
              "is served (served_by_rule = baseline).\n")
    s += "\n## LightGBM skill vs 'tomorrow = today' (pinball loss, higher is better)\n\n" + _table(
        skill, ["target", "horizon", "pinball_skill_%"], fmt)
    s += "\n## All models\n\n" + _table(
        metrics, ["target", "horizon", "model", "n", "MAPE", "sMAPE", "pinball", "coverage_80", "direction_acc"], fmt)
    s += ("\nMetric guide: MAPE/sMAPE = typical % error of the P50; pinball = quality of the whole P10–P90 range "
          "(lower is better); coverage_80 = how often the actual fell inside P10–P90 (target ≈ 80%); "
          "direction_acc = Up/Down/Stable (±3%) called correctly.\n")
    return s


def model_card(champions: pd.DataFrame, importance: pd.Series | None, info: dict, synthetic: bool) -> str:
    s = "# Model card: Agri Mind onion forecaster\n\n" + (BANNER if synthetic else "")
    s += f"""
**Intended use:** decision support for farmers, traders, FPOs and exporters. Daily modal price and arrival
forecasts for 1, 7, 14 and 28 days ahead, per APMC group (main yard + sub-yards), with P10/P50/P90 ranges,
an Up/Down/Stable call with a probability, and the main drivers.
**Not for:** guaranteed prices, financial advice, or automated trading.

**Data:** mandi prices (data.gov.in/Agmarknet, from 2010), arrivals and prices (MSAMB, Maharashtra), weather (Open-Meteo ERA5 +
forecasts, 19 catchment points), export policy timeline (reviewed events only), festivals (python-holidays),
exports (UN Comtrade, lagged 2 months). Trained until: {info.get('trained_until', 'n/a')}.

**Method:** per target and horizon, the champion is chosen from persistence, seasonal-naive and LightGBM quantile
regression (direct multi-horizon, one global model across markets) by rolling-origin backtest. LightGBM ranges are
conformally calibrated (CQR) so the 80% band covers ~80%. Drivers come from TreeSHAP values of the model actually used.

**Known limitations**
- Short-horizon prices behave close to a random walk; expect little gain over "tomorrow = today" at 1 day.
- Policy shocks (bans, duty changes) can't be predicted before they're announced. The model reacts after.
- Markets with missing main-yard reports or no weather catchment get wider ranges and lower confidence.
- Arrival history outside Maharashtra is incomplete until DMI API access or the bulk files are obtained.

**Champions**

"""
    s += "| target | horizon | model | coverage | direction acc. |\n|---|---|---|---|---|\n"
    for r in champions.itertuples():
        s += f"| {r.target} | {r.horizon} d | {r.champion} | {r.coverage_80:.0f}% | {r.direction_acc:.0f}% |\n"
    if importance is not None:
        s += "\n**Top features (first LightGBM price model, share of gain)**\n\n"
        for f, v in importance.head(12).items():
            s += f"- {f}: {v / importance.sum() * 100:.1f}%\n"
    return s
