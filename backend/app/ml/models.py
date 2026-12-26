"""Forecast models. All predict log-ratio targets (see dataset.py) as quantiles P10/P50/P90.

* Persistence: tomorrow = today (price), arrivals = 7-day mean. Spread from training residuals.
* SeasonalNaive: apply last year's change over the same window (t-364 -> t-364+h).
* LGBMQuantile: one LightGBM model per quantile (direct multi-horizon: one set per horizon & target).
* XGBQuantile / CatQuantile: XGBoost (reg:quantileerror) and CatBoost (MultiQuantile) challengers, same features.
* Ensemble: the average of the three boosted models' quantiles (in log-ratio space), then calibrated like each.
All boosted models share the conformal calibration below, so their 80% ranges are comparable.
SARIMAX is benchmarked separately (app.ml.sarimax, weekly sample): it is one model per market, too slow to refit for
every day of a pooled backtest. A Temporal Fusion Transformer is not used: ~35 markets x 10 years of daily prices is
too little data for it to beat boosted trees, and it would not train on the free 2-core runners in time.
"""
from __future__ import annotations

import os

import lightgbm as lgb
import numpy as np
import pandas as pd

THREADS = int(os.getenv("ML_THREADS", "0")) or os.cpu_count() or 2      # all cores (GitHub runners have 4)

QUANTILES = (0.1, 0.5, 0.9)
LGB_PARAMS = {"n_estimators": 400, "learning_rate": 0.05, "num_leaves": 31, "min_child_samples": 40, "subsample": 0.8,
                  "subsample_freq": 1, "colsample_bytree": 0.8, "reg_lambda": 1.0, "num_threads": THREADS, "verbose": -1}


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


class _Calibrated:
    """Quantile model with optional conformal calibration (CQR, Romano et al. 2019).

    With cal_days > 0 the last `cal_days` of training dates are held out: the models train on the rest,
    and the held-out errors decide how much to widen P10/P90 so the 80% band really covers ~80%.
    Subclasses implement _fit(X, y) and _raw(X) -> (n, 3) log-ratio quantiles.
    """
    name = "base"

    def __init__(self, features: list[str], params: dict | None = None, cal_days: int = 0, coverage: float = 0.8):
        self.features = features
        self.params = params or {}
        self.models: dict = {}
        self.cal_days, self.coverage, self.q_hat = cal_days, coverage, 0.0

    def _X(self, X: pd.DataFrame) -> pd.DataFrame:
        Z = X[self.features].astype(float)
        if "group_id" in self.features:
            Z["group_id"] = X["group_id"].astype("category")
        return Z

    def _fit(self, X, y):
        raise NotImplementedError

    def _raw(self, X) -> np.ndarray:
        raise NotImplementedError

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


class LGBMQuantile(_Calibrated):
    """LightGBM, one model per quantile."""
    name = "lightgbm"

    def __init__(self, features, params=None, cal_days=0, coverage=0.8):
        super().__init__(features, {**LGB_PARAMS, **(params or {})}, cal_days, coverage)

    def _fit(self, X, y):
        for q in QUANTILES:
            self.models[q] = lgb.LGBMRegressor(objective="quantile", alpha=q, **self.params).fit(self._X(X), y)

    def _raw(self, X) -> np.ndarray:
        Z = self._X(X)
        return np.column_stack([self.models[q].predict(Z) for q in QUANTILES])

    def contributions(self, X: pd.DataFrame) -> pd.DataFrame:
        """SHAP values (TreeSHAP, built into LightGBM) of the P50 model, in log-ratio units. Last col = bias."""
        c = self.models[0.5].predict(self._X(X), pred_contrib=True)
        return pd.DataFrame(c, columns=[*self.features, "_bias"], index=X.index)

    def importance(self) -> pd.Series:
        m = self.models[0.5]
        return pd.Series(m.booster_.feature_importance("gain"), index=self.features).sort_values(ascending=False)


XGB_PARAMS = {"n_estimators": 400, "learning_rate": 0.05, "max_depth": 6, "min_child_weight": 20, "subsample": 0.8,
              "colsample_bytree": 0.8, "reg_lambda": 1.0, "n_jobs": THREADS, "tree_method": "hist"}


class XGBQuantile(_Calibrated):
    """XGBoost, one model for all three quantiles (reg:quantileerror)."""
    name = "xgboost"

    def __init__(self, features, params=None, cal_days=0, coverage=0.8):
        super().__init__(features, {**XGB_PARAMS, **(params or {})}, cal_days, coverage)

    def _X(self, X: pd.DataFrame) -> pd.DataFrame:
        """Markets as a categorical with the training set's categories: one first seen later becomes 'missing'
        (XGBoost refuses unseen categories)."""
        Z = X[self.features].astype(float)
        if "group_id" in self.features:
            cats = getattr(self, "cats", None)
            Z["group_id"] = pd.Categorical(X["group_id"], categories=cats) if cats is not None else X["group_id"].astype("category")
        return Z

    def _fit(self, X, y):
        import xgboost as xgb
        if "group_id" in self.features:
            self.cats = sorted(pd.unique(X["group_id"]))
        self.models["all"] = xgb.XGBRegressor(objective="reg:quantileerror", quantile_alpha=np.array(QUANTILES),
                                              enable_categorical=True, **self.params).fit(self._X(X), y)

    def _raw(self, X) -> np.ndarray:
        return np.asarray(self.models["all"].predict(self._X(X))).reshape(len(X), len(QUANTILES))

    def contributions(self, X: pd.DataFrame) -> pd.DataFrame:
        """SHAP values of the P50 output (TreeSHAP built into XGBoost)."""
        import xgboost as xgb
        c = self.models["all"].get_booster().predict(xgb.DMatrix(self._X(X), enable_categorical=True), pred_contribs=True)
        c = c[:, 1, :] if c.ndim == 3 else c
        return pd.DataFrame(c, columns=[*self.features, "_bias"], index=X.index)


CAT_PARAMS = {"iterations": 500, "learning_rate": 0.08, "depth": 6, "thread_count": THREADS, "verbose": 0,
              "allow_writing_files": False}


class CatQuantile(_Calibrated):
    """CatBoost, one model for all three quantiles (MultiQuantile); markets as a categorical feature."""
    name = "catboost"

    def __init__(self, features, params=None, cal_days=0, coverage=0.8):
        super().__init__(features, {**CAT_PARAMS, **(params or {})}, cal_days, coverage)

    def _X(self, X: pd.DataFrame) -> pd.DataFrame:
        Z = X[self.features].astype(float)
        if "group_id" in self.features:
            Z["group_id"] = X["group_id"].astype(int).astype(str)
        return Z

    def _fit(self, X, y):
        from catboost import CatBoostRegressor
        cats = ["group_id"] if "group_id" in self.features else []
        loss = "MultiQuantile:alpha=" + ",".join(str(q) for q in QUANTILES)
        self.models["all"] = CatBoostRegressor(loss_function=loss, cat_features=cats, **self.params).fit(self._X(X), y)

    def _raw(self, X) -> np.ndarray:
        return np.asarray(self.models["all"].predict(self._X(X))).reshape(len(X), len(QUANTILES))

    def contributions(self, X: pd.DataFrame) -> pd.DataFrame:
        """SHAP values of the P50 output (CatBoost ShapValues)."""
        from catboost import Pool
        Z = self._X(X)
        c = np.asarray(self.models["all"].get_feature_importance(
            Pool(Z, cat_features=["group_id"] if "group_id" in self.features else []), type="ShapValues"))
        c = c[:, 1, :] if c.ndim == 3 else c
        return pd.DataFrame(c, columns=[*self.features, "_bias"], index=X.index)


class Ensemble(_Calibrated):
    """Average of LightGBM, XGBoost and CatBoost quantiles (log-ratio space), with its own calibration."""
    name = "ensemble"

    def __init__(self, features, params=None, cal_days=0, coverage=0.8):
        super().__init__(features, params, cal_days, coverage)
        self.members = [LGBMQuantile(features), XGBQuantile(features), CatQuantile(features)]

    def _fit(self, X, y):
        for m in self.members:
            m._fit(X, y)

    def _raw(self, X) -> np.ndarray:
        return np.mean([m._raw(X) for m in self.members], axis=0)

    def contributions(self, X: pd.DataFrame) -> pd.DataFrame:
        """Average of the members' SHAP values (each explains its own P50; the ensemble P50 is their mean)."""
        return sum(m.contributions(X) for m in self.members) / len(self.members)

    @classmethod
    def from_members(cls, members: list, X: pd.DataFrame, y: pd.Series, cal_days: int, coverage: float = 0.8):
        """Ensemble of already-fitted calibrated members (as in the backtest: no extra training). The members were
        trained on the same rows before the calibration window, so that window is still unseen by all of them."""
        e = cls(members[0].features, cal_days=cal_days, coverage=coverage)
        e.members = members
        m = y.notna()
        X, y = X[m], y[m]
        if cal_days and "feature_date" in X:
            cut = X["feature_date"].max() - pd.Timedelta(days=cal_days)
            cal = X["feature_date"] > cut
            if (~cal).sum() > 200 and cal.sum() > 30:
                r = e._raw(X[cal])
                scores = np.maximum(r[:, 0] - y[cal].values, y[cal].values - r[:, 2])
                n = len(scores)
                e.q_hat = float(np.quantile(scores, min(1.0, np.ceil((n + 1) * coverage) / n)))
        return e


def make(name: str, features: list[str], cal_days: int = 0, lgb_params: dict | None = None):
    """Model by champion name (the backtest and the daily forecast use the same constructors)."""
    if name == "persistence":
        return Persistence()
    if name == "seasonal_naive":
        return SeasonalNaive()
    cls = {"lightgbm": LGBMQuantile, "xgboost": XGBQuantile, "catboost": CatQuantile, "ensemble": Ensemble}[name]
    return cls(features, lgb_params if name == "lightgbm" else None, cal_days=cal_days)
