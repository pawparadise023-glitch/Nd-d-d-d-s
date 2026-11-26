"""Walk-forward optimisation and robustness checks.

Walk-forward: for each fold, choose parameters on the TRAIN window only, then
trade the next TEST window with them. Concatenating the test windows gives an
equity curve made exclusively of out-of-sample decisions.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import backtest as BT
from . import metrics as M
from .features import bars_per_year
from .strategies.rules import Strategy, risk_overlay


@dataclass
class WFResult:
    target: pd.Series          # OOS target exposure (NaN before first test bar)
    chosen: list[dict]         # params chosen per fold
    trials: int                # number of configurations evaluated (for deflated Sharpe)
    trial_sharpes: list[float]  # per-bar Sharpe of every trial on its train window


def score(df: pd.DataFrame, target: pd.Series, costs: BT.CostModel, band: float) -> tuple[float, float]:
    res = BT.run(df, target, costs, rebalance_band=band)
    r = res.returns
    bpy = bars_per_year(df.index)
    sr = M.sharpe(r, bpy)
    mdd = M.max_drawdown(res.equity)
    # Penalise deep drawdowns and configurations that barely trade (luck).
    n_tr = len(res.trades)
    penalty = 0.0 if n_tr >= 8 else (8 - n_tr) * 0.1
    return sr + 0.5 * mdd - penalty, float(r.mean() / r.std()) if r.std() > 0 else 0.0


def walk_forward(
    df: pd.DataFrame,
    strat: Strategy,
    train_bars: int,
    test_bars: int,
    costs: BT.CostModel,
    band: float = 0.10,
    risk: dict | None = None,
    start: int | None = None,
) -> WFResult:
    risk = risk or {}
    params = list(strat.param_sets())
    # Precompute full-history signals once per param set (indicators are causal,
    # so the value at t is identical whether or not later bars exist).
    sigs = {i: risk_overlay(df, strat.signal(df, **p), **risk) for i, p in enumerate(params)}
    target = pd.Series(np.nan, df.index)
    chosen, trial_srs = [], []
    t = start if start is not None else train_bars
    while t < len(df):
        tr = slice(max(0, t - train_bars), t)
        best, best_i = -np.inf, 0
        for i in sigs:
            s, raw_sr = score(df.iloc[tr], sigs[i].iloc[tr], costs, band)
            trial_srs.append(raw_sr)
            if s > best:
                best, best_i = s, i
        end = min(t + test_bars, len(df))
        target.iloc[t:end] = sigs[best_i].iloc[t:end].to_numpy()
        chosen.append({"from": df.index[t], **params[best_i]})
        t = end
    return WFResult(target, chosen, len(params), trial_srs)


def oos_backtest(df: pd.DataFrame, target: pd.Series, costs: BT.CostModel, band: float = 0.10):
    first = target.first_valid_index()
    d = df.loc[first:]
    return BT.run(d, target.loc[first:].fillna(0.0), costs, rebalance_band=band)


def bootstrap_returns(returns: pd.Series, block: int, n: int = 2000, seed: int = 0) -> dict:
    """Stationary block bootstrap of the OOS return stream: distribution of total
    return and max drawdown you could plausibly have seen instead."""
    rng = np.random.default_rng(seed)
    r = returns.to_numpy()
    L = len(r)
    tot, mdd = np.empty(n), np.empty(n)
    for k in range(n):
        idx = np.empty(L, dtype=int)
        i = 0
        while i < L:
            s = rng.integers(0, L)
            ln = min(block, L - i)
            idx[i:i + ln] = (np.arange(s, s + ln)) % L
            i += ln
        path = np.cumprod(1 + r[idx])
        tot[k] = path[-1] - 1
        mdd[k] = (path / np.maximum.accumulate(path) - 1).min()
    return {
        "p_loss": float((tot < 0).mean()),
        "ret_p05": float(np.percentile(tot, 5)),
        "ret_p50": float(np.percentile(tot, 50)),
        "ret_p95": float(np.percentile(tot, 95)),
        "mdd_p05": float(np.percentile(mdd, 5)),
        "mdd_p50": float(np.percentile(mdd, 50)),
    }
