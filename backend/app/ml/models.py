"""Forecast models. All predict log-ratio targets (see dataset.py) as quantiles P10/P50/P90.

* Persistence: tomorrow = today (price), arrivals = 7-day mean. Spread from training residuals.
* SeasonalNaive: apply last year's change over the same window (t-364 -> t-364+h).
* LGBMQuantile: one LightGBM model per quantile (direct multi-horizon: one set per horizon & target).
SARIMAX / Prophet / TFT baselines are intentionally not in the default backtest (see docs/PHASE3_REPORT.md).
"""
from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd

QUANTILES = (0.1, 0.5, 0.9)
LGB_PARAMS = {"n_estimators": 400, "learning_rate": 0.05, "num_leaves": 31, "min_child_samples": 40, "subsample": 0.8,
                  "subsample_freq": 1, "colsample_bytree": 0.8, "reg_lambda": 1.0, "num_threads": 2, "verbose": -1}


def _sorted(q: np.ndarray) -> np.ndarray:
    return np.sort(q, axis=1)  # no quantile crossing


class Persistence:
    name = "persistence"

    def fit(self, X: pd.DataFrame, y: pd.Series):
        self.res = np.quantile(y.dropna(), [0.1, 0.9]) if y.notna().any() else np.array([0.0, 0.0])
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        n = len(X)
        return _sorted(np.column_stack([np.full(n, self.res[0]), np.zeros(n), np.full(n, self.res[1])]))


class SeasonalNaive:
    """Needs a column `seasonal_y` = last year's log change over the same window (computed in backtest)."""
    name = "seasonal_naive"

    def fit(self, X, y):
        r = (y - X["seasonal_y"]).dropna()
        self.res = np.quantile(r, [0.1, 0.9]) if len(r) else np.array([0.0, 0.0])
        return self

    def predict(self, X):
        s = X["seasonal_y"].fillna(0).values
        return _sorted(np.column_stack([s + self.res[0], s, s + self.res[1]]))


class LGBMQuantile:
    """LightGBM quantile models with optional conformal calibration (CQR, Romano et al. 2019).

    With cal_days > 0 the last `cal_days` of training dates are held out: the models train on the rest,
    and the held-out errors decide how much to widen P10/P90 so the 80% band really covers ~80%.
    """
    name = "lightgbm"

    def __init__(self, features: list[str], params: dict | None = None, cal_days: int = 0, coverage: float = 0.8):
        self.features = features
        self.params = {**LGB_PARAMS, **(params or {})}
        self.models: dict[float, lgb.LGBMRegressor] = {}
        self.cal_days, self.coverage, self.q_hat = cal_days, coverage, 0.0

    def _X(self, X: pd.DataFrame) -> pd.DataFrame:
        Z = X[self.features].astype(float)
        if "group_id" in self.features:
            Z["group_id"] = X["group_id"].astype("category")
        return Z

    def _fit(self, X, y):
        for q in QUANTILES:
            self.models[q] = lgb.LGBMRegressor(objective="quantile", alpha=q, **self.params).fit(self._X(X), y)

    def _raw(self, X) -> np.ndarray:
        Z = self._X(X)
        return np.column_stack([self.models[q].predict(Z) for q in QUANTILES])

    def fit(self, X: pd.DataFrame, y: pd.Series):
        m = y.notna()
        X, y = X[m], y[m]
        if self.cal_days and "feature_date" in X:
            cut = X["feature_date"].max() - pd.Timedelta(days=self.cal_days)
            tr, cal = X["feature_date"] <= cut, X["feature_date"] > cut
            if tr.sum() > 200 and cal.sum() > 30:
                self._fit(X[tr], y[tr])
                r = self._raw(X[cal])
                scores = np.maximum(r[:, 0] - y[cal].values, y[cal].values - r[:, 2])
                n = len(scores)
                self.q_hat = float(np.quantile(scores, min(1.0, np.ceil((n + 1) * self.coverage) / n)))
                return self
        self._fit(X, y)
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        r = self._raw(X)
        r[:, 0] -= self.q_hat
        r[:, 2] += self.q_hat
        return _sorted(r)

    def contributions(self, X: pd.DataFrame) -> pd.DataFrame:
        """SHAP values (TreeSHAP, built into LightGBM) of the P50 model, in log-ratio units. Last col = bias."""
        c = self.models[0.5].predict(self._X(X), pred_contrib=True)
        return pd.DataFrame(c, columns=[*self.features, "_bias"], index=X.index)

    def importance(self) -> pd.Series:
        m = self.models[0.5]
        return pd.Series(m.booster_.feature_importance("gain"), index=self.features).sort_values(ascending=False)
