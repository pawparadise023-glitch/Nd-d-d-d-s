import numpy as np
import pandas as pd
import pytest

from tests.conftest import make_ohlc
from trader import backtest as BT
from trader import metrics as M

FREE = BT.CostModel(0, 0, 0)


def test_flat_target_keeps_cash(ohlc):
    res = BT.run(ohlc, pd.Series(0.0, ohlc.index), initial=1000)
    assert np.allclose(res.equity, 1000)
    assert res.trades.empty and res.costs_paid == 0


def test_full_target_matches_buy_and_hold_without_costs(ohlc):
    res = BT.run(ohlc, pd.Series(1.0, ohlc.index), FREE, initial=1000)
    # decided at close of bar 0, filled at open of bar 1
    expected = 1000 * ohlc["close"].iloc[1:] / ohlc["open"].iloc[1]
    assert np.allclose(res.equity.iloc[1:], expected)
    assert res.equity.iloc[0] == 1000


def test_execution_is_next_bar_open():
    df = make_ohlc(10)
    df.loc[df.index[5], ["open", "high", "low", "close"]] = [100, 200, 100, 200]  # +100% bar
    df.loc[df.index[6], ["open", "high", "low", "close"]] = [200, 200, 200, 200]
    tgt = pd.Series(0.0, df.index)
    tgt.iloc[5] = 1.0  # decided at close of the jump bar: must NOT earn the jump
    res = BT.run(df, tgt, FREE, initial=1000)
    assert res.equity.iloc[5] == pytest.approx(1000)
    assert res.fills.time.iloc[0] == df.index[6]
    assert res.fills.price.iloc[0] == 200


def test_round_trip_costs():
    df = make_ohlc(6)
    for c in ("open", "high", "low", "close"):
        df[c] = 100.0
    tgt = pd.Series([1, 0, 0, 0, 0, 0], df.index, dtype=float)
    costs = BT.CostModel(fee_bps=10, slippage_bps=0, network_usd=0)
    res = BT.run(df, tgt, costs, initial=1000)
    assert res.equity.iloc[-1] == pytest.approx(1000 * (1 - 0.001) ** 2)
    assert len(res.trades) == 1
    assert res.trades.pnl.iloc[0] == pytest.approx(res.equity.iloc[-1] - 1000)


def test_rebalance_band_prevents_churn(ohlc):
    noisy = pd.Series(0.5 + 0.04 * np.sin(np.arange(len(ohlc))), ohlc.index)
    banded = BT.run(ohlc, noisy, rebalance_band=0.10)
    every_bar = BT.run(ohlc, noisy, rebalance_band=0.0)
    assert len(banded.fills) < len(every_bar.fills) / 10


def test_equity_never_negative_and_exposure_bounded(ohlc):
    rng = np.random.default_rng(3)
    tgt = pd.Series(rng.choice([0, 0.25, 0.5, 1.0], len(ohlc)), ohlc.index)
    res = BT.run(ohlc, tgt, BT.CostModel(50, 50, 1.0), initial=500)
    assert (res.equity > 0).all()
    assert res.exposure.between(0, 1 + 1e-9).all()


def test_max_drawdown_and_sharpe():
    eq = pd.Series([100, 120, 90, 130, 65], pd.date_range("2024", periods=5, tz="UTC"))
    assert M.max_drawdown(eq) == pytest.approx(65 / 130 - 1)
    assert M.sharpe(pd.Series([0.0] * 10), 365) == 0.0


def test_psr_high_for_clearly_positive_returns():
    r = pd.Series(np.random.default_rng(0).normal(0.0015, 0.01, 500))
    assert M.probabilistic_sharpe(r) > 0.95
    assert M.deflated_sharpe(r, 100, 0.05) < M.probabilistic_sharpe(r)


def test_many_random_books_stay_solvent():
    for seed in range(20):
        df = make_ohlc(300, seed=seed, vol=0.08)
        rng = np.random.default_rng(seed)
        tgt = pd.Series(rng.choice([0, 0.25, 0.5, 1.0], len(df)), df.index)
        res = BT.run(df, tgt, BT.CostModel(100, 100, 2.0), initial=200)
        assert (res.equity > 0).all()


def test_engine_matches_closed_form_without_costs():
    """Independent check: with no costs and no band, value at each open follows
    V(t+1) = V(t) * (1 + w(t-1) * (open(t+1)/open(t) - 1))."""
    df = make_ohlc(200, seed=11)
    rng = np.random.default_rng(11)
    w = pd.Series(rng.uniform(0, 1, len(df)), df.index)
    res = BT.run(df, w, FREE, initial=1000, rebalance_band=0.0, min_trade_usd=0.0)
    o, c, wv = df.open.to_numpy(), df.close.to_numpy(), w.to_numpy()
    V = 1000.0
    for t in range(1, len(df)):
        close_val = V * (1 + wv[t - 1] * (c[t] / o[t] - 1))
        assert res.equity.iloc[t] == pytest.approx(close_val, rel=1e-9)
        if t + 1 < len(df):
            V = V * (1 + wv[t - 1] * (o[t + 1] / o[t] - 1))
