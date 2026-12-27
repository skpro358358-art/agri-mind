"""Feature store v1: one row per (APMC group, date) with everything known at the end of that day.

APMC group = main yard + its sub-yards (e.g. Lasalgaon + Vinchur + Niphad).

NO-LEAKAGE RULES (enforced here and tested):
  * prices/arrivals: observations dated <= t
  * weather observations: obs_date <= t; weather forecasts: issued_on <= t (we use the one issued on t)
  * policy events: effective_from <= t, and only reviewed events by default
  * trade: month <= month(t) - 2 (Comtrade publishes with about a 2-month delay)
Targets (future prices/arrivals) are NOT stored here; Phase 3 builds them at training time.
"""
from __future__ import annotations

from datetime import date

import holidays
import numpy as np
import pandas as pd

FEATURE_SET = "v1"
MAJOR_FESTIVALS = ("diwali", "dussehra", "holi", "id-ul-fitr", "id-ul-zuha", "ganesh", "gudi padwa", "christmas")


# ------------------------------------------------------------------ prices & arrivals
def group_daily(prices: pd.DataFrame) -> pd.DataFrame:
    """prices: rows of mkt.v_prices_canonical joined with market info.
    Required columns: price_date, market_id, group_id, arrival_tonnes, modal_price, min_price, max_price.
    Returns one row per (group_id, date): total arrivals, arrival-weighted modal, min, max, main-yard flag."""
    p = prices.copy()
    p["price_date"] = pd.to_datetime(p["price_date"])
    for c in ("arrival_tonnes", "modal_price", "min_price", "max_price"):
        # an all-NULL column (e.g. no arrivals before MSAMB starts) comes back from the driver as objects
        p[c] = pd.to_numeric(p[c], errors="coerce").astype(float)
    p["w"] = p["arrival_tonnes"].fillna(0)
    p["pw"] = p["modal_price"] * p["w"]
    p["is_main"] = p["market_id"] == p["group_id"]
    g = p.groupby(["group_id", "price_date"])
    # Price = MAIN YARD only. Averaging whichever yards reported made the series jump whenever only a cheaper
    # sub-yard reported (Lasalgaon 21 Dec 2026: Vinchur alone, 1,750 vs main yard 1,950), and models learned
    # to forecast those artificial bounces (top features were day-of-week and days-since-report). Sub-yards
    # still count towards arrivals. Days without a main-yard report have no price and are bridged <= 3 days.
    m = p[p["is_main"]].groupby(["group_id", "price_date"])
    out = pd.DataFrame({
        "arrival_t": g["arrival_tonnes"].sum(min_count=1),
        "main_reported": g["is_main"].any().astype(float),
    })
    main = pd.DataFrame({
        "modal_w": m["pw"].sum() / m["w"].sum().replace(0, np.nan),
        "modal_mean": m["modal_price"].mean(),
        "min_price": m["min_price"].min(),
        "max_price": m["max_price"].max(),
    })
    out = out.join(main, how="left")
    out["modal"] = out["modal_w"].fillna(out["modal_mean"])   # sources without arrivals: plain mean
    return out.drop(columns=["modal_w", "modal_mean"]).reset_index()


def _series_features(df: pd.DataFrame, end: pd.Timestamp) -> pd.DataFrame:
    """df: one group's daily rows. Returns features on a continuous daily calendar up to `end`."""
    s = df.set_index("price_date").sort_index()
    idx = pd.date_range(s.index.min(), end, freq="D")
    s = s.reindex(idx)
    modal, arr = s["modal"], s["arrival_t"]
    f = pd.DataFrame(index=idx)
    ff3 = modal.ffill(limit=3)                       # bridge closures/holidays, never more than 3 days
    f["modal_last"] = modal.ffill(limit=7)
    for k in (1, 7, 14, 28):
        f[f"modal_lag_{k}"] = ff3.shift(k)
    f["modal_mean_7"] = modal.rolling("7D", min_periods=3).mean()
    f["modal_mean_28"] = modal.rolling("28D", min_periods=10).mean()
    f["modal_std_28"] = modal.rolling("28D", min_periods=10).std()
    f["modal_chg_7"] = f["modal_last"] / f["modal_lag_7"] - 1
    f["modal_chg_28"] = f["modal_last"] / f["modal_lag_28"] - 1
    f["modal_vs_mean_28"] = f["modal_last"] / f["modal_mean_28"] - 1
    f["spread_ratio"] = ((s["max_price"] - s["min_price"]) / modal).ffill(limit=3)
    f["arrival_last"] = arr.ffill(limit=3)
    f["arrival_sum_7"] = arr.rolling("7D", min_periods=1).sum()
    f["arrival_sum_28"] = arr.rolling("28D", min_periods=1).sum()
    f["arrival_surge"] = arr.rolling("7D", min_periods=3).mean() / arr.rolling("28D", min_periods=10).mean()
    f["arrival_yoy_28"] = f["arrival_sum_28"] / f["arrival_sum_28"].shift(365)
    f["n_obs_28"] = modal.notna().astype(float).rolling("28D").sum()
    last_obs = pd.Series(np.where(modal.notna(), np.arange(len(idx)), np.nan), index=idx).ffill()
    f["days_since_report"] = np.arange(len(idx)) - last_obs
    f["main_reported"] = s["main_reported"].fillna(0.0)
    return f


# ------------------------------------------------------------------ calendar
def calendar_features(dates: pd.DatetimeIndex, subdiv: str | None = "MH") -> pd.DataFrame:
    years = range(dates.min().year - 1, dates.max().year + 2)
    hol = holidays.India(years=years, subdiv=subdiv) if subdiv else holidays.India(years=years)
    majors = sorted(pd.Timestamp(d) for d, n in hol.items() if any(k in n.lower() for k in MAJOR_FESTIVALS))
    majors_arr = np.array(majors, dtype="datetime64[ns]")
    f = pd.DataFrame(index=dates)
    doy, woy = dates.dayofyear.values, dates.isocalendar().week.values.astype(float)
    f["dow"] = dates.dayofweek
    f["month"] = dates.month
    f["doy_sin"], f["doy_cos"] = np.sin(2 * np.pi * doy / 365.25), np.cos(2 * np.pi * doy / 365.25)
    f["woy_sin"], f["woy_cos"] = np.sin(2 * np.pi * woy / 52.18), np.cos(2 * np.pi * woy / 52.18)
    m = dates.month
    f["season_kharif_arrivals"] = m.isin([10, 11, 12]).astype(float)       # Oct-Dec
    f["season_late_kharif"] = m.isin([1, 2]).astype(float)                 # Jan-Feb
    f["season_rabi_harvest"] = m.isin([3, 4, 5]).astype(float)             # Mar-May
    f["season_rabi_storage"] = m.isin([6, 7, 8, 9]).astype(float)          # Jun-Sep (stored rabi released)
    pos = np.searchsorted(majors_arr, dates.values)
    nxt = np.array([majors_arr[i] if i < len(majors_arr) else np.datetime64("NaT", "ns") for i in pos])
    prv_pos = np.searchsorted(majors_arr, dates.values, side="right") - 1
    prv = np.array([majors_arr[i] if i >= 0 else np.datetime64("NaT", "ns") for i in prv_pos])
    f["days_to_festival"] = np.clip((nxt - dates.values) / np.timedelta64(1, "D"), 0, 90)
    f["days_since_festival"] = np.clip((dates.values - prv) / np.timedelta64(1, "D"), 0, 90)
    f["festival_within_7d"] = (f["days_to_festival"] <= 7).astype(float)
    f["is_public_holiday"] = [float(d.date() in hol) for d in dates]
    return f


# ------------------------------------------------------------------ policy
def policy_features(dates: pd.DatetimeIndex, events: pd.DataFrame, include_unreviewed: bool = False) -> pd.DataFrame:
    """events columns: event_type, effective_from, effective_to, value, unit, is_reviewed (India, onion)."""
    cols = ["event_type", "effective_from", "effective_to", "value", "unit", "is_reviewed"]
    e = events.reindex(columns=cols).copy() if not set(cols) <= set(events.columns) else events.copy()  # no rows -> no columns
    if not include_unreviewed:
        # numpy mask: with pandas 3 an empty object Series used as a filter drops the columns (no events for garlic)
        e = e[e["is_reviewed"].fillna(False).astype(bool).to_numpy()]
    e["effective_from"] = pd.to_datetime(e["effective_from"])
    e["effective_to"] = pd.to_datetime(e["effective_to"])
    f = pd.DataFrame(index=dates, data={"export_ban": 0.0, "export_duty_pct": 0.0, "mep_usd": 0.0,
                                        "buffer_release_active": 0.0, "buffer_release_lmt": 0.0,
                                        "procurement_price": np.nan})
    change_points: list[pd.Timestamp] = []
    for _, r in e.iterrows():
        start, end = r["effective_from"], r["effective_to"]
        active = (dates >= start) & ((dates <= end) if pd.notna(end) else True)
        t = r["event_type"]
        if t == "EXPORT_BAN":
            f.loc[active, "export_ban"] = 1.0
        elif t == "EXPORT_DUTY":
            f.loc[active, "export_duty_pct"] = r["value"]
        elif t == "MEP":
            f.loc[active, "mep_usd"] = r["value"]
        elif t == "BUFFER_RELEASE":
            win = (dates >= start) & (dates <= start + pd.Timedelta(days=120))
            f.loc[win, "buffer_release_active"] = 1.0
            # buffer size behind the release, lakh tonnes; a top-up release adds to what is already being released
            if pd.notna(r["value"]):
                f.loc[win, "buffer_release_lmt"] += float(r["value"]) / 1e5
        elif t == "OTHER" and r["unit"] == "INR_PER_QTL":
            f.loc[dates >= start, "procurement_price"] = r["value"]
        if t in ("EXPORT_BAN", "EXPORT_DUTY", "MEP"):
            change_points.append(start)
            if pd.notna(end):
                change_points.append(end + pd.Timedelta(days=1))
    cps = np.array(sorted(change_points), dtype="datetime64[ns]")
    if len(cps):
        i = np.searchsorted(cps, dates.values, side="right") - 1
        last = np.array([cps[j] if j >= 0 else np.datetime64("NaT", "ns") for j in i])
        f["days_since_policy_change"] = np.clip((dates.values - last) / np.timedelta64(1, "D"), 0, 365)
    else:
        f["days_since_policy_change"] = 365.0
    return f


# ------------------------------------------------------------------ weather
WEATHER_VARS = ["rain_mm", "tmax_c", "tmin_c", "rh_mean"]


def weather_features(dates: pd.DatetimeIndex, obs: pd.DataFrame, weights: dict[str, float],
                     forecasts: pd.DataFrame | None = None) -> pd.DataFrame:
    """obs: point, obs_date, rain_mm, tmax_c, tmin_c, rh_mean (observations only).
    weights: {point_name: weight} for this market's catchment (points missing from obs are ignored)."""
    f = pd.DataFrame(index=dates)
    o = obs[obs["point"].isin(weights)].copy()
    if o.empty:
        return f
    o["obs_date"] = pd.to_datetime(o["obs_date"])
    o["w"] = o["point"].map(weights)
    agg = {}
    for v in WEATHER_VARS:
        sub = o.dropna(subset=[v])
        agg[v] = (sub[v] * sub["w"]).groupby(sub["obs_date"]).sum() / sub.groupby("obs_date")["w"].sum()
    d = pd.DataFrame(agg).reindex(pd.date_range(min(o["obs_date"].min(), dates.min()), dates.max(), freq="D"))
    f["rain_sum_7"] = d["rain_mm"].rolling("7D", min_periods=5).sum()
    f["rain_sum_14"] = d["rain_mm"].rolling("14D", min_periods=10).sum()
    f["rain_sum_28"] = d["rain_mm"].rolling("28D", min_periods=20).sum()
    f["rain_days_14"] = (d["rain_mm"] >= 2.5).astype(float).where(d["rain_mm"].notna()).rolling("14D", min_periods=10).sum()
    f["heavy_rain_days_28"] = (d["rain_mm"] >= 64.5).astype(float).where(d["rain_mm"].notna()).rolling("28D", min_periods=20).sum()
    f["tmax_mean_7"] = d["tmax_c"].rolling("7D", min_periods=5).mean()
    f["tmin_mean_7"] = d["tmin_c"].rolling("7D", min_periods=5).mean()
    f["rh_mean_7"] = d["rh_mean"].rolling("7D", min_periods=5).mean()
    f["heat_days_14"] = (d["tmax_c"] >= 40).astype(float).where(d["tmax_c"].notna()).rolling("14D", min_periods=10).sum()
    f["cold_days_14"] = (d["tmin_c"] <= 8).astype(float).where(d["tmin_c"].notna()).rolling("14D", min_periods=10).sum()
    # anomaly vs. same calendar window in earlier years (needs >= 3 years of history, else NaN)
    r28 = d["rain_mm"].rolling("28D", min_periods=20).sum()
    clim = r28.groupby(r28.index.dayofyear).transform(lambda x: x.shift(1).expanding(min_periods=3).mean())
    f["rain_anom_28"] = (r28 - clim).reindex(dates)
    f = f.reindex(dates)
    if forecasts is not None and not forecasts.empty:
        fc = forecasts[forecasts["point"].isin(weights)].copy()
        fc["obs_date"], fc["issued_on"] = pd.to_datetime(fc["obs_date"]), pd.to_datetime(fc["issued_on"])
        fc["w"] = fc["point"].map(weights)
        rows = {}
        for t in dates:
            x = fc[(fc["issued_on"] == t) & (fc["obs_date"] > t) & (fc["obs_date"] <= t + pd.Timedelta(days=7))]
            if x.empty:
                continue
            daily = x.groupby("obs_date").apply(
                lambda g: pd.Series({"rain": np.average(g["rain_mm"], weights=g["w"]),
                                     "tmax": np.average(g["tmax_c"], weights=g["w"])}), include_groups=False)
            rows[t] = {"fc_rain_sum_7": daily["rain"].sum(), "fc_tmax_mean_7": daily["tmax"].mean()}
        f = f.join(pd.DataFrame.from_dict(rows, orient="index"))
    return f


# ------------------------------------------------------------------ trade
def trade_features(dates: pd.DatetimeIndex, trade: pd.DataFrame, publication_lag_months: int = 2) -> pd.DataFrame:
    """trade: period_month, qty_kg, value_usd for India -> World exports."""
    f = pd.DataFrame(index=dates)
    if trade.empty:
        return f
    t = trade.copy()
    t["period_month"] = pd.to_datetime(t["period_month"])
    t = t.set_index("period_month").sort_index()
    t["unit_usd_t"] = t["value_usd"] / (t["qty_kg"] / 1000)
    t["qty_yoy"] = t["qty_kg"] / t["qty_kg"].shift(12, freq="MS").reindex(t.index)
    avail = (dates.to_period("M") - publication_lag_months).to_timestamp()
    look = t.reindex(avail)  # exact (lagged) month only; missing month -> NaN, never carried forward
    f["export_qty_t"] = (look["qty_kg"] / 1000).values
    f["export_unit_usd_t"] = look["unit_usd_t"].values
    f["export_qty_yoy"] = look["qty_yoy"].values
    return f


# ------------------------------------------------------------------ government buffer
def buffer_features(dates: pd.DatetimeIndex, buffer: pd.DataFrame | None) -> pd.DataFrame:
    """buffer_procured_lmt: actual PSF procurement reported so far in the buffer season that contains each date
    (seasons start 1 April), lakh tonnes. Only figures dated on or before the day are used (no look-ahead).
    buffer columns: season, as_of, quantity_t (PROCUREMENT rows with status 'actual'; agencies on the same date add)."""
    f = pd.DataFrame(index=dates, data={"buffer_procured_lmt": 0.0})
    if buffer is None or buffer.empty:
        return f
    b = buffer.copy()
    b["as_of"] = pd.to_datetime(b["as_of"])
    tot = b.groupby(["season", "as_of"])["quantity_t"].sum().reset_index().sort_values("as_of")
    season = np.where(dates.month >= 4, dates.year, dates.year - 1)
    labels = [f"{y}-{str(y + 1)[-2:]}" for y in season]
    for lab in set(labels):
        rows = tot[tot["season"] == lab]
        if rows.empty:
            continue
        mask = np.array([x == lab for x in labels])
        idx = np.searchsorted(rows["as_of"].values, dates.values[mask], side="right") - 1
        vals = np.where(idx >= 0, rows["quantity_t"].values[np.clip(idx, 0, None)] / 1e5, 0.0)
        f.loc[mask, "buffer_procured_lmt"] = vals
    return f


# ------------------------------------------------------------------ production estimates
# When a release has no published date, assume a late one so the model never sees a figure before it existed:
# advance estimates by the end of these months of the crop year's second calendar year, finals a year after the AE3.
ASSUMED_RELEASE = {"AE1": (3, 31), "AE2": (6, 30), "AE3": (12, 31), "final": (18, 30)}


def release_dates(est: pd.DataFrame) -> pd.Series:
    def one(r):
        if pd.notna(r["release_date"]) and str(r["release_date"]).strip():
            return pd.Timestamp(r["release_date"])
        y2 = int(str(r["crop_year"])[:4]) + 1
        m, d = ASSUMED_RELEASE.get(r["release"], (18, 30))
        return pd.Timestamp(y2 + (m - 1) // 12, (m - 1) % 12 + 1, d)
    return est.apply(one, axis=1)


def production_features(dates: pd.DatetimeIndex, est: pd.DataFrame | None) -> pd.DataFrame:
    """prod_estimate_yoy: for the latest crop year with an estimate already released on each date, its latest released
    all-India production / the previous crop year's latest released figure - 1. NaN when either is not yet known."""
    f = pd.DataFrame(index=dates, data={"prod_estimate_yoy": np.nan})
    if est is None or est.empty:
        return f
    e = est.copy()
    e["released"] = release_dates(e)
    e["y"] = e["crop_year"].str[:4].astype(int)
    e = e.sort_values("released")
    vals = []
    for d in dates:
        k = e[e["released"] <= d]
        if k.empty:
            vals.append(np.nan)
            continue
        latest = k.groupby("y").tail(1).set_index("y")["production_lakh_t"].astype(float)
        y = latest.index.max()
        vals.append(latest[y] / latest[y - 1] - 1 if (y - 1) in latest.index and latest[y - 1] > 0 else np.nan)
    f["prod_estimate_yoy"] = vals
    return f


# ------------------------------------------------------------------ assemble
def build(prices: pd.DataFrame, end: date, events: pd.DataFrame, weather_obs: pd.DataFrame | None = None,
          catchments: dict[int, dict[str, float]] | None = None, weather_fc: pd.DataFrame | None = None,
          trade: pd.DataFrame | None = None, subdiv: str | None = "MH",
          buffer: pd.DataFrame | None = None, production: pd.DataFrame | None = None,
          buffer_accounts: tuple[pd.DataFrame, pd.DataFrame] | None = None) -> pd.DataFrame:
    """Returns long DataFrame: group_id, feature_date, <features...>.
    buffer_accounts: (procurement rows, stock movement rows) for the government stock account (app.est.stock_g)."""
    end_ts = pd.Timestamp(end)
    daily = group_daily(prices)
    frames = []
    prod = None                        # same for every market: computed once over the whole date range
    if production is not None and not daily.empty:
        span = pd.date_range(pd.to_datetime(daily["price_date"]).min(), end_ts, freq="D")
        prod = production_features(span, production)
    left = None
    if buffer_accounts is not None and not daily.empty and len(buffer_accounts[0]):
        # government buffer reported balance (procured - released - lost reported so far in the season), lakh t;
        # the same for every market, computed once. Starts switched off (app.ml.dataset.DISABLED_FEATURES).
        from app.est.stock_g import balance_on
        span = pd.date_range(pd.to_datetime(daily["price_date"]).min(), end_ts, freq="D")
        left = (balance_on(*buffer_accounts, span) / 1e5).rename("buffer_left_lmt").to_frame()
    for gid, g in daily.groupby("group_id"):
        f = _series_features(g, end_ts)
        dates = f.index
        f = f.join(calendar_features(dates, subdiv)).join(policy_features(dates, events))
        if buffer is not None:
            f = f.join(buffer_features(dates, buffer))
        if prod is not None:
            f = f.join(prod.reindex(dates))
        if left is not None:
            f = f.join(left.reindex(dates))
        if weather_obs is not None and catchments and gid in catchments:
            f = f.join(weather_features(dates, weather_obs, catchments[gid], weather_fc))
        if trade is not None:
            f = f.join(trade_features(dates, trade))
        f.insert(0, "group_id", gid)
        frames.append(f.rename_axis("feature_date").reset_index())
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
