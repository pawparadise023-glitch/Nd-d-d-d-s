"""Historical market data (Yahoo Finance) with a local CSV cache.

Every frame returned here is indexed by UTC timestamps (bar open time) and has
the columns open, high, low, close, volume. Incomplete bars (the bar that is
still forming) are dropped so that nothing downstream ever sees a price that
did not exist yet at decision time.
"""
from __future__ import annotations

import time
from pathlib import Path

import pandas as pd
import requests

YAHOO_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
_HEADERS = {"User-Agent": "Mozilla/5.0 (solana-trader research client)"}

_INTERVAL_SECONDS = {"1h": 3600, "1d": 86400}


def _download(symbol: str, interval: str, params: dict) -> pd.DataFrame:
    last_err: Exception | None = None
    for attempt in range(4):
        try:
            r = requests.get(
                YAHOO_URL.format(symbol=symbol),
                params={"interval": interval, **params},
                headers=_HEADERS,
                timeout=30,
            )
            r.raise_for_status()
            res = r.json()["chart"]["result"][0]
            q = res["indicators"]["quote"][0]
            df = pd.DataFrame(
                {k: q[k] for k in ("open", "high", "low", "close", "volume")},
                index=pd.to_datetime(res["timestamp"], unit="s", utc=True),
            )
            return df
        except Exception as e:  # network hiccup, rate limit...
            last_err = e
            time.sleep(2**attempt)
    raise RuntimeError(f"Yahoo download failed for {symbol} {interval}: {last_err}")


def clean(df: pd.DataFrame, interval: str) -> pd.DataFrame:
    df = df[~df.index.duplicated(keep="last")].sort_index()
    df = df.dropna(subset=["open", "high", "low", "close"])
    df = df[(df[["open", "high", "low", "close"]] > 0).all(axis=1)]
    # Repair inconsistent OHLC rows (rare provider glitches).
    df["high"] = df[["open", "high", "low", "close"]].max(axis=1)
    df["low"] = df[["open", "high", "low", "close"]].min(axis=1)
    df["volume"] = df["volume"].fillna(0.0)
    # Drop the bar that is still forming.
    step = pd.Timedelta(seconds=_INTERVAL_SECONDS[interval])
    now = pd.Timestamp.now(tz="UTC")
    df = df[df.index + step <= now]
    if interval == "1d":
        df.index = df.index.normalize()
        df = df[~df.index.duplicated(keep="last")]
    else:
        df.index = df.index.floor("1h")
        df = df[~df.index.duplicated(keep="last")]
    return df.astype(float)


def fetch(symbol: str = "SOL-USD", interval: str = "1h") -> pd.DataFrame:
    """Download the longest history Yahoo provides for the interval."""
    if interval == "1h":
        raw = _download(symbol, interval, {"range": "730d"})
    elif interval == "1d":
        raw = _download(symbol, interval, {"period1": 1_400_000_000, "period2": int(time.time())})
    else:
        raise ValueError(f"unsupported interval {interval}")
    return clean(raw, interval)


def load(symbol: str = "SOL-USD", interval: str = "1h", refresh: bool = False) -> pd.DataFrame:
    """Load from cache, merging in fresh data when possible (cache keeps growing)."""
    DATA_DIR.mkdir(exist_ok=True)
    path = DATA_DIR / f"{symbol}_{interval}.csv"
    cached = None
    if path.exists():
        cached = pd.read_csv(path, index_col=0, parse_dates=True)
        cached.index = pd.to_datetime(cached.index, utc=True)
    if cached is None or refresh:
        try:
            fresh = fetch(symbol, interval)
            df = fresh if cached is None else pd.concat([cached, fresh])
            df = clean(df, interval)
            df.to_csv(path)
            return df
        except RuntimeError:
            if cached is None:
                raise
    return cached


def resample(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    """Aggregate to a coarser timeframe (e.g. '4h'). Incomplete last bucket dropped."""
    out = df.resample(rule, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    )
    counts = df["close"].resample(rule, label="left", closed="left").count()
    expected = pd.Timedelta(rule) / (df.index[1] - df.index[0])
    out = out[counts >= max(1, int(expected * 0.75))]
    if len(out) and counts.iloc[-1] < expected:
        out = out.iloc[:-1]
    return out.dropna()
