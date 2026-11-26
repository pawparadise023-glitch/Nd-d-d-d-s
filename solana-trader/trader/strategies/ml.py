"""Machine-learning signal: gradient-boosted trees predicting whether the
forward return over `horizon` bars beats trading costs.

Leakage controls:
  * features are causal (only past bars),
  * the label of bar t uses close[t+horizon], so the last `horizon` training rows
    before any prediction point are purged (their label would peek into the test set),
  * the model is only ever applied to bars strictly after its training window.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

from .. import features as F


def make_features(df: pd.DataFrame, btc: pd.DataFrame | None = None) -> pd.DataFrame:
    c = df["close"]
    lr = np.log(c).diff()
    a = F.atr(df, 14)
    X = pd.DataFrame(index=df.index)
    for n in (1, 3, 6, 12, 24, 48, 96, 168):
        X[f"ret_{n}"] = np.log(c / c.shift(n))
    for n in (24, 96):
        X[f"vol_{n}"] = lr.rolling(n).std()
    X["vol_ratio"] = X["vol_24"] / X["vol_96"]
    X["rsi14"] = F.rsi(c, 14)
    X["rsi48"] = F.rsi(c, 48)
    X["adx"] = F.adx(df, 14)
    for n in (20, 50, 200):
        X[f"dist_ema{n}"] = (c - F.ema(c, n)) / a
    lo, mid, hi = F.bollinger(c, 20)
    X["bb_pos"] = (c - lo) / (hi - lo)
    X["range_pos"] = (c - df["low"].rolling(48).min()) / (df["high"].rolling(48).max() - df["low"].rolling(48).min())
    v = np.log1p(df["volume"])
    X["vol_z"] = (v - v.rolling(168).mean()) / v.rolling(168).std()
    X["body"] = (c - df["open"]) / a
    if (df.index[1] - df.index[0]) < pd.Timedelta(days=1):
        h = df.index.hour
        X["hour_sin"], X["hour_cos"] = np.sin(2 * np.pi * h / 24), np.cos(2 * np.pi * h / 24)
    if btc is not None:
        bc = btc["close"].reindex(df.index).ffill()
        for n in (6, 24, 96):
            X[f"btc_ret_{n}"] = np.log(bc / bc.shift(n))
        X["rel_24"] = X["ret_24"] - X["btc_ret_24"]
    return X.replace([np.inf, -np.inf], np.nan)


def make_labels(df: pd.DataFrame, horizon: int, cost: float) -> pd.Series:
    fwd = np.log(df["close"].shift(-horizon) / df["close"])
    y = (fwd > 2 * cost).astype(float)
    return y.where(fwd.notna())


class MLModel:
    def __init__(self, horizon: int = 24, cost: float = 0.0013, seed: int = 7):
        self.horizon, self.cost, self.seed = horizon, cost, seed
        self.model = None
        self.columns: list[str] = []

    def _new(self):
        return HistGradientBoostingClassifier(
            max_depth=3, learning_rate=0.04, max_iter=250, min_samples_leaf=150,
            l2_regularization=1.0, max_features=0.7, early_stopping=False,
            random_state=self.seed,
        )

    def fit(self, X: pd.DataFrame, y: pd.Series):
        m = X.notna().all(axis=1) & y.notna()
        self.columns = list(X.columns)
        self.model = self._new().fit(X[m].to_numpy(), y[m].to_numpy())
        return self

    def predict_proba(self, X: pd.DataFrame) -> pd.Series:
        Xv = X[self.columns]
        ok = Xv.notna().all(axis=1)
        p = pd.Series(np.nan, X.index)
        if ok.any():
            p[ok] = self.model.predict_proba(Xv[ok].to_numpy())[:, 1]
        return p


def walk_forward_proba(
    df: pd.DataFrame,
    X: pd.DataFrame,
    y: pd.Series,
    start: int,
    retrain_every: int,
    train_window: int | None,
    horizon: int,
    cost: float,
) -> pd.Series:
    """Out-of-sample probabilities for every bar from `start` on."""
    proba = pd.Series(np.nan, df.index)
    t = start
    while t < len(df):
        end = min(t + retrain_every, len(df))
        train_end = t - horizon  # purge: labels of these rows look past t
        train_start = 0 if train_window is None else max(0, train_end - train_window)
        model = MLModel(horizon, cost).fit(X.iloc[train_start:train_end], y.iloc[train_start:train_end])
        proba.iloc[t:end] = model.predict_proba(X.iloc[t:end]).to_numpy()
        t = end
    return proba


def proba_to_signal(proba: pd.Series, enter: float = 0.55, exit: float = 0.45) -> pd.Series:
    """Hysteresis: go long above `enter`, go flat below `exit`; size grows with confidence."""
    p = proba.to_numpy()
    out = np.zeros(len(p))
    on = False
    for t, v in enumerate(p):
        if np.isnan(v):
            on = False
        elif not on and v > enter:
            on = True
        elif on and v < exit:
            on = False
        out[t] = min(1.0, 0.5 + (v - 0.5) * 5) if on else 0.0
    return pd.Series(out, proba.index).clip(0, 1)
