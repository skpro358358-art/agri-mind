"""SYNTHETIC onion market history for testing the modelling pipeline. NOT REAL DATA.

Purpose: Phase 3 code (targets, models, backtests, explanations) needs years of history to exercise, and
the real 10-year backfill isn't loaded yet. This generator makes plausible-looking series with KNOWN
cause and effect, so tests can check the pipeline recovers what was put in (e.g. heavy rain -> price up
weeks later). Every row carries is_synthetic=True; nothing here may reach users or production tables.

Built-in effects (all made up, for testing only):
  * annual cycle: prices low in rabi harvest (Mar-May), high Sep-Nov; arrivals the reverse
  * persistent AR(1) noise in log price
  * policy (uses the REAL reviewed timeline): ban -> domestic price down, export duty -> price down
  * heavy rain in the catchment -> price up 2-6 weeks later, arrivals down
  * festival week -> small price bump; public holidays -> market closed (no row)
"""
from __future__ import annotations

from datetime import date

import holidays
import numpy as np
import pandas as pd

from app.features.build import policy_features


def generate(events: pd.DataFrame, start: date = date(2018, 1, 1), end: date = date(2026, 12, 19),
             groups: dict[int, dict] | None = None, seed: int = 7) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Returns (prices, weather_obs, catchments) in the same shapes the feature builder expects."""
    rng = np.random.default_rng(seed)
    groups = groups or {1: {"base": 1800, "arr": 1500, "points": ["SynA1", "SynA2"]},
                        2: {"base": 1700, "arr": 900, "points": ["SynB1"]},
                        3: {"base": 2000, "arr": 2200, "points": ["SynC1", "SynC2"]}}
    days = pd.date_range(start, end, freq="D")
    n = len(days)
    doy = days.dayofyear.values
    pol = policy_features(days, events)
    hol = holidays.India(years=range(start.year, end.year + 1), subdiv="MH")
    closed = np.array([d.date() in hol for d in days])
    festival = np.zeros(n)
    for d, name in hol.items():
        if any(k in name.lower() for k in ("diwali", "dussehra", "id-ul", "holi")):
            festival[(days >= pd.Timestamp(d) - pd.Timedelta(days=7)) & (days < pd.Timestamp(d))] = 1

    weather_rows, price_rows, catchments = [], [], {}
    for gid, g in groups.items():
        catchments[gid] = {p: 1.0 for p in g["points"]}
        rain = np.zeros(n)
        for p in g["points"]:
            monsoon = (doy >= 160) & (doy <= 275)
            r = np.where(monsoon, rng.gamma(0.6, 12, n), rng.gamma(0.08, 6, n))
            for _ in range(rng.integers(1, 3)):                      # a few unseasonal storms per series
                k = rng.integers(0, n)
                r[k:k + 3] += rng.uniform(70, 120)
            tmax = 31 + 6 * np.sin(2 * np.pi * (doy - 60) / 365.25) + rng.normal(0, 1.5, n)
            tmin = tmax - 12 + rng.normal(0, 1.2, n)
            weather_rows.append(pd.DataFrame({"point": p, "obs_date": days.date, "rain_mm": r.round(1),
                                              "tmax_c": tmax.round(1), "tmin_c": tmin.round(1),
                                              "rh_mean": np.clip(50 + 0.4 * r + rng.normal(0, 5, n), 20, 98).round()}))
            rain += r / len(g["points"])
        heavy = pd.Series((rain >= 64.5).astype(float), index=days)
        shock = heavy.rolling(28, min_periods=1).sum().shift(14).fillna(0).values   # effect 2-6 weeks later
        ar = np.zeros(n)
        for i in range(1, n):
            ar[i] = 0.985 * ar[i - 1] + rng.normal(0, 0.025)
        season = 0.22 * np.sin(2 * np.pi * (doy - 170) / 365.25)          # peak ~Oct, trough ~Apr
        logp = (np.log(g["base"]) + season + ar + 0.12 * shock + 0.03 * festival
                - 0.15 * pol["export_ban"].values - 0.003 * pol["export_duty_pct"].values)
        modal = np.exp(logp)
        arr_season = 1 + 0.35 * np.sin(2 * np.pi * (doy - 30) / 365.25)    # peak ~Apr
        arrivals = g["arr"] * arr_season * np.exp(-0.6 * (logp - logp.mean()) + rng.normal(0, 0.15, n))
        arrivals *= np.where(shock > 0, 0.85, 1.0)
        spread = rng.uniform(0.25, 0.45, n)
        df = pd.DataFrame({"price_date": days.date, "market_id": gid, "group_id": gid,
                           "arrival_tonnes": arrivals.round(1), "modal_price": modal.round(0),
                           "min_price": (modal * (1 - spread)).round(0), "max_price": (modal * (1 + spread / 2)).round(0),
                           "is_synthetic": True})
        price_rows.append(df[~closed])
    return pd.concat(price_rows, ignore_index=True), pd.concat(weather_rows, ignore_index=True), catchments
