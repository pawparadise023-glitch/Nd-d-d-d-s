"""The single most important property: a decision at time t must not change
when bars after t are added, removed or altered."""
import numpy as np
import pandas as pd
import pytest

from tests.conftest import make_ohlc
from trader import features as F
from trader.strategies import ml
from trader.strategies.rules import RULES, TrendEnsemble, risk_overlay
from trader.system import SystemConfig, target_exposure

CUTS = [200, 333, 450, 599]


@pytest.mark.parametrize("cut", CUTS)
def test_system_target_is_causal(ohlc, btc, cut):
    full = target_exposure(ohlc, btc)
    part = target_exposure(ohlc.iloc[:cut], btc.iloc[:cut])
    pd.testing.assert_series_equal(full.iloc[:cut], part, check_names=False)


def test_system_target_ignores_altered_future(ohlc, btc):
    base = target_exposure(ohlc, btc)
    shocked = ohlc.copy()
    shocked.iloc[400:] *= 3.0
    alt = target_exposure(shocked, btc)
    pd.testing.assert_series_equal(base.iloc[:400], alt.iloc[:400], check_names=False)


@pytest.mark.parametrize("name", list(RULES))
def test_rules_are_causal(ohlc, name):
    s = RULES[name]
    full = risk_overlay(ohlc, s.signal(ohlc, **s.defaults))
    part = risk_overlay(ohlc.iloc[:350], s.signal(ohlc.iloc[:350], **s.defaults))
    pd.testing.assert_series_equal(full.iloc[:350], part, check_names=False)


def test_ml_features_are_causal(ohlc, btc):
    full = ml.make_features(ohlc, btc)
    part = ml.make_features(ohlc.iloc[:300], btc.iloc[:300])
    pd.testing.assert_frame_equal(full.iloc[:300], part)


def test_ml_walk_forward_purges_label_overlap(ohlc, monkeypatch):
    seen = []
    orig = ml.MLModel.fit

    def spy(self, X, y):
        seen.append(X.index[-1])
        return orig(self, X, y)

    monkeypatch.setattr(ml.MLModel, "fit", spy)
    X = ml.make_features(ohlc)
    y = ml.make_labels(ohlc, 10, 0.001)
    p = ml.walk_forward_proba(ohlc, X, y, start=300, retrain_every=100, train_window=None, horizon=10, cost=0.001)
    assert p.iloc[:300].isna().all()
    starts = [300, 400, 500]
    for last_train, t in zip(seen, starts):
        # the label of the last training row must be known before the first prediction bar
        assert ohlc.index.get_loc(last_train) + 10 < t


def test_donchian_excludes_current_bar(ohlc):
    hi, lo = F.donchian(ohlc, 20)
    assert (hi.iloc[20:] == ohlc["high"].rolling(20).max().shift(1).iloc[20:]).all()


def test_indicators_ranges(ohlc):
    r = F.rsi(ohlc["close"]).dropna()
    assert r.between(0, 100).all()
    assert (F.atr(ohlc).dropna() > 0).all()


def test_ensemble_signal_in_unit_interval(ohlc, btc):
    s = TrendEnsemble(btc).signal(ohlc)
    assert s.between(0, 1).all()


def test_btc_filter_zeroes_position_in_btc_downtrend(ohlc):
    falling_btc = make_ohlc(len(ohlc), seed=5, drift=-0.01, vol=0.01, start=60000)
    s = TrendEnsemble(falling_btc).signal(ohlc, btc_filter=1.0)
    assert s.iloc[150:].max() == 0
