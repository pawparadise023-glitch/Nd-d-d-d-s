"""Rule-based signal generators. Each returns a raw target exposure in [0, 1]
decided at bar close, using only information available at that close."""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

from .. import features as F


class Strategy:
    name = "base"
    grid: dict[str, list] = {}
    defaults: dict = {}

    def signal(self, df: pd.DataFrame, **p) -> pd.Series:
        raise NotImplementedError

    def param_sets(self):
        keys = list(self.grid)
        for vals in itertools.product(*(self.grid[k] for k in keys)):
            p = dict(zip(keys, vals))
            if self.valid(p):
                yield p

    def valid(self, p: dict) -> bool:
        return True


class TrendEMA(Strategy):
    """Long when the fast EMA is above the slow EMA and price is above a long
    regime filter. Classic time-series momentum, the most robust edge in crypto."""
    name = "trend"
    grid = {"fast": [10, 20, 40], "slow": [50, 100, 200], "regime": [200, 400]}
    defaults = {"fast": 20, "slow": 100, "regime": 400}

    def valid(self, p):
        return p["fast"] < p["slow"] <= p["regime"]

    def signal(self, df, fast=20, slow=100, regime=400):
        c = df["close"]
        on = (F.ema(c, fast) > F.ema(c, slow)) & (c > F.ema(c, regime))
        return on.astype(float)


class Breakout(Strategy):
    """Donchian channel breakout (turtle style): enter on an N-bar high,
    exit on an M-bar low."""
    name = "breakout"
    grid = {"entry": [20, 55, 100], "exit": [10, 20, 50]}
    defaults = {"entry": 55, "exit": 20}

    def valid(self, p):
        return p["exit"] < p["entry"]

    def signal(self, df, entry=55, exit=20):
        hi, _ = F.donchian(df, entry)
        _, lo = F.donchian(df, exit)
        c = df["close"].to_numpy()
        hi, lo = hi.to_numpy(), lo.to_numpy()
        pos = np.zeros(len(c))
        state = 0.0
        for t in range(len(c)):
            if state == 0 and not np.isnan(hi[t]) and c[t] > hi[t]:
                state = 1.0
            elif state == 1 and not np.isnan(lo[t]) and c[t] < lo[t]:
                state = 0.0
            pos[t] = state
        return pd.Series(pos, df.index)


class MeanReversion(Strategy):
    """Buy oversold dips only in a non-trending regime, sell on reversion to the mean."""
    name = "meanrev"
    grid = {"rsi_in": [20, 25, 30], "rsi_out": [50, 60], "adx_max": [20, 25]}
    defaults = {"rsi_in": 25, "rsi_out": 55, "adx_max": 25}

    def signal(self, df, rsi_in=25, rsi_out=55, adx_max=25, max_bars=48):
        r = F.rsi(df["close"], 14).to_numpy()
        a = F.adx(df, 14).to_numpy()
        lo, mid, _ = F.bollinger(df["close"], 20, 2.0)
        c, lo = df["close"].to_numpy(), lo.to_numpy()
        pos = np.zeros(len(c))
        state, held = 0.0, 0
        for t in range(len(c)):
            if state == 0:
                if r[t] < rsi_in and a[t] < adx_max and c[t] < lo[t]:
                    state, held = 1.0, 0
            else:
                held += 1
                if r[t] > rsi_out or held >= max_bars:
                    state = 0.0
            pos[t] = state
        return pd.Series(pos, df.index)


class TrendEnsemble(Strategy):
    """Average of several trend-following rules over different lookbacks.

    Rather than betting on one "optimal" lookback (which is mostly curve fitting),
    the position is the fraction of rules that are long. Lookbacks are expressed in
    days and scaled by `scale`. An optional BTC regime filter halves (or cuts) the
    position when bitcoin itself is below its long-term trend: SOL rarely holds up
    when BTC is in a downtrend.
    """
    name = "ensemble"
    grid = {"scale": [0.5, 1.0, 2.0], "btc_filter": [0.0, 0.5, 1.0]}
    defaults = {"scale": 1.0, "btc_filter": 0.5}
    EMA_PAIRS = [(8, 32), (16, 64), (32, 128)]
    DONCHIAN = [(20, 10), (55, 20), (100, 40)]

    def __init__(self, btc: pd.DataFrame | None = None):
        self.btc = btc

    def signal(self, df, scale=1.0, btc_filter=0.5):
        bpd = F.bars_per_year(df.index) / 365
        n = lambda days: max(2, int(round(days * scale * bpd)))
        c = df["close"]
        parts = []
        for f, s in self.EMA_PAIRS:
            parts.append((F.ema(c, n(f)) > F.ema(c, n(s))).astype(float).where(F.ema(c, n(s)).notna(), 0.0))
        for e, x in self.DONCHIAN:
            parts.append(Breakout().signal(df, entry=n(e), exit=n(x)))
        raw = pd.concat(parts, axis=1).mean(axis=1)
        if btc_filter and self.btc is not None:
            b = self.btc["close"].reindex(df.index).ffill()
            bear = b < F.ema(b, n(100))
            raw = raw * (1 - btc_filter * bear.astype(float))
        return raw


def risk_overlay(
    df: pd.DataFrame,
    raw: pd.Series,
    vol_target: float | None = 0.80,
    vol_days: float = 30,
    atr_mult: float | None = 3.0,
    cooldown_days: float = 3,
    step: float = 0.25,
) -> pd.Series:
    """Turn a raw signal into a risk-managed target exposure.

    * Volatility targeting: scale exposure down when realized volatility is above
      `vol_target` (annualized). Keeps risk roughly constant across regimes.
    * ATR trailing stop: exit if close falls `atr_mult` ATRs below the highest close
      since entry; stay out for `cooldown` bars.
    * Exposure is rounded to `step` increments to avoid tiny, fee-eating rebalances.
    """
    raw = raw.reindex(df.index).fillna(0.0).clip(0, 1)
    target = raw.copy()
    bpd = F.bars_per_year(df.index) / 365
    cooldown = int(round(cooldown_days * bpd))
    if vol_target:
        bpy = F.bars_per_year(df.index)
        rv = F.realized_vol(df["close"], max(10, int(vol_days * bpd)), bpy)
        scale = (vol_target / rv).clip(upper=1.0).fillna(0.0)
        target = target * scale
    if step:
        target = (np.floor(target / step + 1e-9) * step).where(raw > 0, 0.0)
        target = target.where(~((raw > 0) & (target == 0)), step)  # never fully zero a live signal
    if atr_mult:
        a = F.atr(df, 14).to_numpy()
        c = df["close"].to_numpy()
        tg = target.to_numpy().copy()
        peak, blocked_until, in_pos = 0.0, -1, False
        for t in range(len(c)):
            if t < blocked_until:
                tg[t] = 0.0
                in_pos = False
                continue
            if tg[t] > 0:
                if not in_pos:
                    in_pos, peak = True, c[t]
                peak = max(peak, c[t])
                if not np.isnan(a[t]) and c[t] < peak - atr_mult * a[t]:
                    tg[t] = 0.0
                    in_pos = False
                    blocked_until = t + 1 + cooldown
            else:
                in_pos = False
        target = pd.Series(tg, df.index)
    return target.clip(0, 1)


RULES = {s.name: s for s in (TrendEMA(), Breakout(), MeanReversion())}
