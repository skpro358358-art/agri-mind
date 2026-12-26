"""SARIMAX benchmark against the pooled models, on the same forecasts.

SARIMAX is one model per market: log price ~ ARIMA(1,1,1) with yearly seasonality as Fourier terms (exogenous sin/cos
of the day of the year, K=2; a seasonal ARIMA with a 365-day period is not practical on daily data). It is fitted at
each backtest origin on the 3 years before it, then rolled forward with fixed parameters to forecast from every 7th
day of the test window (refitting for every day of every market would take hours on 2 cores).

The other methods' forecasts for exactly those (market, day, horizon) rows are taken from the saved backtest
predictions, so all methods are scored on the same rows. Output: reports/sarimax_benchmark_<tag>.csv and .md.

  python -m app.ml.sarimax --commodity onion --max-tier 2
"""
from __future__ import annotations

import argparse
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from app.ml.evaluate import metrics

Z80 = 1.2815515655446004          # P10/P90 of a normal distribution
TRAIN_YEARS = 3
EVERY_DAYS = 7


def _fourier(idx: pd.DatetimeIndex, k: int = 2) -> np.ndarray:
    d = 2 * np.pi * idx.dayofyear.values / 365.25
    return np.column_stack([f(j * d) for j in range(1, k + 1) for f in (np.sin, np.cos)])


def group_forecasts(s: pd.Series, origin: pd.Timestamp, step_days: int, horizons: list[int]) -> list[dict]:
    """s: daily log price (NaN on missing days) for one market. Rows for each EVERY_DAYS-th test day."""
    from statsmodels.tsa.statespace.sarimax import SARIMAX
    train = s[(s.index < origin) & (s.index >= origin - pd.Timedelta(days=365 * TRAIN_YEARS))]
    if train.notna().sum() < 365:
        return []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            res = SARIMAX(train, exog=_fourier(train.index), order=(1, 1, 1), trend="n").fit(disp=False, maxiter=50)
        except (ValueError, np.linalg.LinAlgError):
            return []
        out = []
        hmax = max(horizons)
        for t in pd.date_range(origin, origin + pd.Timedelta(days=step_days - 1), freq=f"{EVERY_DAYS}D"):
            hist = s[(s.index >= train.index[0]) & (s.index <= t)]
            if t not in hist.index or np.isnan(hist.loc[t]):
                continue
            try:
                r = res.apply(hist, exog=_fourier(hist.index))
                fut = pd.date_range(t + pd.Timedelta(days=1), periods=hmax, freq="D")
                f = r.get_forecast(steps=hmax, exog=_fourier(fut))
            except (ValueError, np.linalg.LinAlgError):
                continue
            mu, sd = np.asarray(f.predicted_mean), np.sqrt(np.asarray(f.var_pred_mean))
            for h in horizons:
                m, v = mu[h - 1], sd[h - 1]
                out.append({"feature_date": t, "horizon": h, "p10": float(np.exp(m - Z80 * v)),
                            "p50": float(np.exp(m)), "p90": float(np.exp(m + Z80 * v))})
    return out


def benchmark(df: pd.DataFrame, pred: pd.DataFrame, horizons: list[int], step_days: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """df: dataset with group_id, feature_date, modal_last. pred: saved backtest predictions (price rows)."""
    pred = pred[pred["target"] == "price"].copy()
    pred["feature_date"] = pd.to_datetime(pred["feature_date"])
    origins = sorted(pd.to_datetime(pred["origin"]).unique())
    rows = []
    for gid, g in df.groupby("group_id"):
        s = np.log(g.set_index("feature_date")["modal_last"].astype(float)).sort_index()
        s = s.reindex(pd.date_range(s.index.min(), s.index.max(), freq="D"))
        for o in origins:
            for r in group_forecasts(s, pd.Timestamp(o), step_days, horizons):
                rows.append({**r, "group_id": gid, "origin": o})
    sx = pd.DataFrame(rows)
    if sx.empty:
        return sx, pd.DataFrame()
    key = ["group_id", "feature_date", "horizon"]
    same = pred.merge(sx[key].drop_duplicates(), on=key)                # every method on the SARIMAX rows only
    ref = same[same["model"] == "persistence"][[*key, "base", "actual"]]
    sx = sx.merge(ref, on=key).assign(model="sarimax", target="price")
    both = pd.concat([same, sx[same.columns.intersection(sx.columns)]], ignore_index=True)
    return both, metrics(both)


def main(argv=None):
    from datetime import date

    from app.core.timeutil import today_ist
    from app.ml.cli import ROOT, db_dataset
    ap = argparse.ArgumentParser()
    ap.add_argument("--commodity", default="onion")
    ap.add_argument("--max-tier", type=int, default=None)
    ap.add_argument("--start", default="2016-02-01")
    ap.add_argument("--step", type=int, default=120)
    ap.add_argument("--out", default=str(ROOT / "reports"))
    a = ap.parse_args(argv)
    out, tag = Path(a.out), f"real_{a.commodity}"
    pf = out / f"backtest_predictions_{tag}.csv.gz"
    if not pf.exists():
        print(json.dumps({"skipped": "run the backtest first", "missing": str(pf)}))
        return
    pred = pd.read_csv(pf)
    df, _ = db_dataset(date.fromisoformat(a.start), today_ist(), a.commodity, a.max_tier)
    horizons = sorted(int(h) for h in pred.loc[pred["target"] == "price", "horizon"].unique())
    _, m = benchmark(df, pred, horizons, a.step)
    if m.empty:
        print(json.dumps({"skipped": "no SARIMAX forecasts"}))
        return
    m.to_csv(out / f"sarimax_benchmark_{tag}.csv", index=False)
    (out / f"sarimax_benchmark_{tag}.md").write_text(
        f"# SARIMAX benchmark ({a.commodity})\n\nAll methods scored on the same forecasts: every {EVERY_DAYS}th day of each "
        f"backtest window, every market. SARIMAX(1,1,1) on log price with yearly Fourier terms, fitted on the "
        f"{TRAIN_YEARS} years before each origin.\n\n" + m.round(2).to_markdown(index=False) + "\n")
    print(json.dumps({"rows": int(m["n"].sum()), "report": str(out / f"sarimax_benchmark_{tag}.md")}))


if __name__ == "__main__":
    main()
