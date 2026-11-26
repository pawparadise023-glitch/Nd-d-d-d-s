import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def make_ohlc(n=600, seed=0, freq="1D", drift=0.0005, vol=0.04, start=100.0):
    rng = np.random.default_rng(seed)
    r = rng.normal(drift, vol, n)
    close = start * np.exp(np.cumsum(r))
    open_ = np.concatenate([[start], close[:-1]]) * np.exp(rng.normal(0, vol / 5, n))
    high = np.maximum(open_, close) * np.exp(np.abs(rng.normal(0, vol / 3, n)))
    low = np.minimum(open_, close) * np.exp(-np.abs(rng.normal(0, vol / 3, n)))
    idx = pd.date_range("2021-01-01", periods=n, freq=freq, tz="UTC")
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close,
                         "volume": rng.uniform(1e6, 2e6, n)}, idx)


@pytest.fixture
def ohlc():
    return make_ohlc()


@pytest.fixture
def btc():
    return make_ohlc(seed=1, start=30000)
