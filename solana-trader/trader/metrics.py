"""Performance and statistical-significance metrics."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy import stats

from .features import bars_per_year


def max_drawdown(equity: pd.Series) -> float:
    peak = equity.cummax()
    return float((equity / peak - 1).min())


def sharpe(returns: pd.Series, bpy: float) -> float:
    sd = returns.std(ddof=1)
    return float(returns.mean() / sd * math.sqrt(bpy)) if sd > 0 else 0.0


def sortino(returns: pd.Series, bpy: float) -> float:
    downside = np.sqrt((np.minimum(returns, 0) ** 2).mean())
    return float(returns.mean() / downside * math.sqrt(bpy)) if downside > 0 else 0.0


def probabilistic_sharpe(returns: pd.Series, benchmark_sr: float = 0.0) -> float:
    """P(true per-bar Sharpe > benchmark) given sample length, skew and kurtosis
    (Bailey & Lopez de Prado, 2012)."""
    r = returns.dropna()
    n = len(r)
    if n < 30 or r.std() == 0:
        return float("nan")
    sr = r.mean() / r.std(ddof=1)
    sk = stats.skew(r)
    ku = stats.kurtosis(r, fisher=False)
    denom = math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr**2))
    return float(stats.norm.cdf((sr - benchmark_sr) * math.sqrt(n - 1) / denom))


def deflated_sharpe(returns: pd.Series, n_trials: int, trial_sr_std: float) -> float:
    """PSR against the Sharpe you would expect from the best of `n_trials`
    worthless strategies (Bailey & Lopez de Prado, 2014). Per-bar units."""
    if n_trials <= 1:
        return probabilistic_sharpe(returns)
    g = 0.5772156649
    z1 = stats.norm.ppf(1 - 1 / n_trials)
    z2 = stats.norm.ppf(1 - 1 / (n_trials * math.e))
    sr0 = trial_sr_std * ((1 - g) * z1 + g * z2)
    return probabilistic_sharpe(returns, sr0)


def summarize(equity: pd.Series, trades: pd.DataFrame | None = None, exposure: pd.Series | None = None,
              cost_drag: float = 0.0) -> dict:
    r = equity.pct_change().fillna(0.0)
    bpy = bars_per_year(equity.index)
    years = (equity.index[-1] - equity.index[0]) / pd.Timedelta(days=365)
    total = equity.iloc[-1] / equity.iloc[0] - 1
    cagr = (1 + total) ** (1 / years) - 1 if years > 0 and total > -1 else -1.0
    mdd = max_drawdown(equity)
    out = {
        "start": equity.index[0].strftime("%Y-%m-%d"),
        "end": equity.index[-1].strftime("%Y-%m-%d"),
        "total_return": total,
        "cagr": cagr,
        "vol": float(r.std() * math.sqrt(bpy)),
        "sharpe": sharpe(r, bpy),
        "sortino": sortino(r, bpy),
        "max_drawdown": mdd,
        "calmar": cagr / abs(mdd) if mdd < 0 else float("nan"),
        "psr": probabilistic_sharpe(r),
        "cost_per_year": cost_drag / years if years > 0 else 0.0,
    }
    if exposure is not None:
        out["time_in_market"] = float((exposure > 0.01).mean())
        out["avg_exposure"] = float(exposure.mean())
    if trades is not None and len(trades):
        wins = trades[trades.pnl > 0]
        losses = trades[trades.pnl <= 0]
        gl = -losses.pnl.sum()
        out.update(
            trades=int(len(trades)),
            win_rate=float(len(wins) / len(trades)),
            profit_factor=float(wins.pnl.sum() / gl) if gl > 0 else float("inf"),
            avg_trade=float(trades.ret.mean()),
            avg_win=float(wins.ret.mean()) if len(wins) else 0.0,
            avg_loss=float(losses.ret.mean()) if len(losses) else 0.0,
            avg_bars=float(trades.bars.mean()),
        )
    else:
        out.update(trades=0)
    return out


def buy_and_hold(df: pd.DataFrame, initial: float = 10_000.0, cost_rate: float = 0.0013) -> pd.Series:
    units = initial * (1 - cost_rate) / df["open"].iloc[0]
    eq = units * df["close"]
    eq.iloc[0] = initial * (1 - cost_rate) * df["close"].iloc[0] / df["open"].iloc[0]
    return pd.concat([pd.Series([initial], [df.index[0] - (df.index[1] - df.index[0])]), eq]).rename("equity")


def fmt(m: dict) -> str:
    pct = {"total_return", "cagr", "vol", "max_drawdown", "time_in_market", "avg_exposure",
           "win_rate", "cost_per_year", "avg_trade", "avg_win", "avg_loss", "psr"}
    lines = []
    for k, v in m.items():
        if isinstance(v, float) and k in pct:
            lines.append(f"  {k:<15} {v:>10.2%}")
        elif isinstance(v, float):
            lines.append(f"  {k:<15} {v:>10.2f}")
        else:
            lines.append(f"  {k:<15} {v!s:>10}")
    return "\n".join(lines)


def summarize_result(res) -> dict:
    return summarize(res.equity, res.trades, res.exposure, res.cost_drag)
