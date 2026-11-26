"""The trading system: ONE function that turns market data into a target
exposure. The backtester and the live bot both call it, so what is tested is
exactly what trades.

Design (frozen on 2026-05-26 data, before the hold-out period was evaluated):
  1. Signal  - TrendEnsemble: 3 EMA-crossover rules + 3 Donchian breakouts on
               daily bars (lookbacks 8 to 128 days). Position = share of rules long.
  2. Regime  - if BTC closes below its 100-day EMA, the position goes to zero.
  3. Risk    - volatility targeting (cut exposure when SOL's 30-day realized vol
               exceeds 90%/yr), catastrophe trailing stop at 6 ATR, exposure
               rounded to 25% steps, rebalance only when off target by > 10%.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import pandas as pd

from .strategies.rules import TrendEnsemble, risk_overlay


@dataclass(frozen=True)
class SystemConfig:
    scale: float = 1.0          # multiplies every lookback
    btc_filter: float = 1.0     # 1 = flat when BTC below trend, 0.5 = half size, 0 = off
    vol_target: float | None = 0.90
    vol_days: float = 30
    atr_mult: float | None = 6.0
    cooldown_days: float = 3
    step: float = 0.25
    rebalance_band: float = 0.10
    max_exposure: float = 1.0   # cap on the fraction of the book held in SOL

    def as_dict(self):
        return asdict(self)


def target_exposure(sol: pd.DataFrame, btc: pd.DataFrame | None, cfg: SystemConfig = SystemConfig()) -> pd.Series:
    """Target SOL exposure (0..1) decided at the close of each bar of `sol`."""
    raw = TrendEnsemble(btc).signal(sol, scale=cfg.scale, btc_filter=cfg.btc_filter if btc is not None else 0.0)
    tgt = risk_overlay(
        sol, raw,
        vol_target=cfg.vol_target, vol_days=cfg.vol_days,
        atr_mult=cfg.atr_mult, cooldown_days=cfg.cooldown_days, step=cfg.step,
    )
    return (tgt * cfg.max_exposure).clip(0, 1)
