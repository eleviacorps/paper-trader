"""Trading strategies — generate buy/sell signals from price data."""

import logging
import pandas as pd
import numpy as np

from . import config

logger = logging.getLogger("paper_trader")


def sma_crossover_signal(df: pd.DataFrame) -> str:
    """SMA Crossover: fast SMA (10) vs slow SMA (30).
    Returns 'BUY', 'SELL', or 'HOLD'.
    """
    close = df["close"]
    fast = close.rolling(config.SMA_FAST).mean()
    slow = close.rolling(config.SMA_SLOW).mean()

    if len(fast) < 2 or len(slow) < 2:
        return "HOLD"

    prev_fast = fast.iloc[-2]
    prev_slow = slow.iloc[-2]
    curr_fast = fast.iloc[-1]
    curr_slow = slow.iloc[-1]

    # Golden cross — fast crosses above slow
    if prev_fast <= prev_slow and curr_fast > curr_slow:
        return "BUY"
    # Death cross — fast crosses below slow
    if prev_fast >= prev_slow and curr_fast < curr_slow:
        return "SELL"

    return "HOLD"


def rsi_signal(df: pd.DataFrame, period: int = 14,
               oversold: int = 30, overbought: int = 70) -> str:
    """RSI Mean Reversion. Returns 'BUY', 'SELL', or 'HOLD'."""
    close = df["close"]
    delta = close.diff()

    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.rolling(period).mean()
    avg_loss = loss.rolling(period).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))

    curr_rsi = rsi.iloc[-1]

    if pd.isna(curr_rsi):
        return "HOLD"

    if curr_rsi < oversold:
        return "BUY"
    if curr_rsi > overbought:
        return "SELL"
    return "HOLD"


def momentum_signal(df: pd.DataFrame, lookback: int = 10) -> str:
    """Momentum: if recent return > threshold, it's trending up — BUY.
    If negative momentum, SELL. HOLD otherwise.
    """
    close = df["close"]
    if len(close) < lookback + 1:
        return "HOLD"

    ret = (close.iloc[-1] - close.iloc[-lookback]) / close.iloc[-lookback]

    if ret > 0.03:   # 3%+ gain → momentum up
        return "BUY"
    if ret < -0.03:  # 3%+ loss → momentum down
        return "SELL"
    return "HOLD"


def bollinger_band_signal(df: pd.DataFrame, period: int = 20, std: float = 2.0) -> str:
    """Bollinger Band bounce: price below lower band → BUY, above upper → SELL."""
    close = df["close"]
    sma = close.rolling(period).mean()
    sd = close.rolling(period).std()

    lower = sma - std * sd
    upper = sma + std * sd
    price = close.iloc[-1]

    if price < lower.iloc[-1]:
        return "BUY"
    if price > upper.iloc[-1]:
        return "SELL"
    return "HOLD"


STRATEGIES = {
    "sma_crossover": sma_crossover_signal,
    "rsi": rsi_signal,
    "momentum": momentum_signal,
    "bollinger": bollinger_band_signal,
}


def get_signal(strategy_name: str, df: pd.DataFrame) -> str:
    """Dispatch to the named strategy."""
    fn = STRATEGIES.get(strategy_name)
    if fn is None:
        logger.warning("Unknown strategy '%s', falling back to HOLD", strategy_name)
        return "HOLD"
    return fn(df)
