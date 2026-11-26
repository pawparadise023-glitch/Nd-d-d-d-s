"""Bar-by-bar spot backtester for a long-only SOL/USDC book.

Timing model (no look-ahead):
  * The strategy decides a target exposure at the CLOSE of bar t.
  * The order is filled at the OPEN of bar t+1, with costs.
  * Costs = swap fee + slippage/price impact + network fee, charged on traded notional.

Exposure is the fraction of equity held in SOL (0 = all USDC, 1 = all SOL).
No leverage, no shorting: that is what a spot swap on Jupiter allows.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class CostModel:
    fee_bps: float = 5.0        # aggregator/route fees (Jupiter SOL-USDC routes are a few bps)
    slippage_bps: float = 8.0   # price impact + slippage vs. reference price
    network_usd: float = 0.01   # base + priority fee per swap

    @property
    def rate(self) -> float:
        return (self.fee_bps + self.slippage_bps) / 1e4


@dataclass
class BacktestResult:
    equity: pd.Series
    exposure: pd.Series
    trades: pd.DataFrame
    fills: pd.DataFrame
    costs_paid: float
    initial: float
    cost_drag: float = 0.0  # sum of fee/equity at each fill (fraction of equity lost to costs)
    meta: dict = field(default_factory=dict)

    @property
    def returns(self) -> pd.Series:
        return self.equity.pct_change().fillna(0.0)


def run(
    df: pd.DataFrame,
    target: pd.Series,
    costs: CostModel | None = None,
    initial: float = 10_000.0,
    rebalance_band: float = 0.10,
    min_trade_usd: float | None = None,
) -> BacktestResult:
    """Simulate trading `target` (exposure decided at each bar close) on `df`."""
    costs = costs or CostModel()
    if min_trade_usd is None:
        min_trade_usd = max(1.0, 10 * costs.network_usd)
    target = target.reindex(df.index).fillna(0.0).clip(0.0, 1.0)
    o = df["open"].to_numpy()
    c = df["close"].to_numpy()
    tgt = target.to_numpy()
    n = len(df)

    cash, units = initial, 0.0
    eq = np.empty(n)
    expo = np.empty(n)
    fills = []
    trades = []
    open_trade = None
    total_cost = 0.0
    drag = 0.0

    for t in range(n):
        if t > 0:
            want = tgt[t - 1]
            value = cash + units * o[t]
            cur = units * o[t] / value if value > 0 else 0.0
            flat_to_long = units == 0 and want > 0
            long_to_flat = units > 0 and want == 0
            delta_usd = want * value - units * o[t]
            trade = flat_to_long or long_to_flat or abs(want - cur) > rebalance_band
            # Never place an order smaller than min_trade_usd (fees would exceed it).
            if delta_usd > 0 and min(delta_usd, cash - costs.network_usd) < min_trade_usd:
                trade = False
            if delta_usd < 0 and units * o[t] < min_trade_usd:
                trade = False  # dust: not worth selling
            elif delta_usd < 0 and -delta_usd < min_trade_usd and want > 0:
                trade = False
            if trade:
                if delta_usd > 0:  # buy SOL
                    spend = min(delta_usd, cash - costs.network_usd)
                    fee = spend * costs.rate + costs.network_usd
                    bought = (spend - spend * costs.rate) / o[t]
                    units += bought
                    cash -= spend + costs.network_usd
                    fill_units = bought
                else:              # sell SOL
                    sold = min(-delta_usd / o[t], units) if want > 0 else units
                    gross = sold * o[t]
                    fee = gross * costs.rate + costs.network_usd
                    units -= sold
                    if units * o[t] < 1e-6:
                        units = 0.0
                    cash += gross - fee
                    fill_units = -sold
                total_cost += fee
                drag += fee / value
                fills.append((df.index[t], o[t], fill_units, fee))
                if open_trade is None and units > 0:
                    open_trade = {"entry_time": df.index[t], "entry_price": o[t], "invested": 0.0, "returned": 0.0}
                if open_trade is not None:
                    if fill_units > 0:
                        open_trade["invested"] += spend + costs.network_usd
                    else:
                        open_trade["returned"] += gross - fee
                    if units == 0:
                        open_trade.update(exit_time=df.index[t], exit_price=o[t])
                        open_trade["pnl"] = open_trade["returned"] - open_trade["invested"]
                        open_trade["ret"] = open_trade["pnl"] / open_trade["invested"]
                        trades.append(open_trade)
                        open_trade = None
        eq[t] = cash + units * c[t]
        expo[t] = units * c[t] / eq[t] if eq[t] > 0 else 0.0

    if open_trade is not None:  # mark open trade at last close
        open_trade.update(exit_time=df.index[-1], exit_price=c[-1])
        open_trade["returned"] += units * c[-1] * (1 - costs.rate)
        open_trade["pnl"] = open_trade["returned"] - open_trade["invested"]
        open_trade["ret"] = open_trade["pnl"] / open_trade["invested"]
        open_trade["open"] = True
        trades.append(open_trade)

    tr = pd.DataFrame(trades)
    if len(tr):
        tr["bars"] = [(df.index.get_loc(x) - df.index.get_loc(e)) for e, x in zip(tr.entry_time, tr.exit_time)]
    return BacktestResult(
        equity=pd.Series(eq, df.index, name="equity"),
        exposure=pd.Series(expo, df.index, name="exposure"),
        trades=tr,
        fills=pd.DataFrame(fills, columns=["time", "price", "units", "fee"]),
        costs_paid=total_cost,
        initial=initial,
        cost_drag=drag,
    )
