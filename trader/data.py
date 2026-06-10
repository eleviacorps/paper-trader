"""Market data fetching via yfinance."""

import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta
from . import config


def fetch_history(ticker: str, days: int | None = None) -> pd.DataFrame:
    """Fetch daily OHLCV data from Yahoo Finance."""
    lookback = days or config.DATA_LOOKBACK_DAYS
    start = (datetime.now() - timedelta(days=lookback)).strftime("%Y-%m-%d")
    end = datetime.now().strftime("%Y-%m-%d")

    df = yf.download(ticker, start=start, end=end, progress=False, auto_adjust=True)
    if df.empty:
        return df

    df.columns = [c[0].lower() for c in df.columns]  # flatten MultiIndex
    df.index = pd.to_datetime(df.index)
    return df


def fetch_current_price(ticker: str) -> float | None:
    """Get the latest price for a ticker."""
    t = yf.Ticker(ticker)
    try:
        fast = t.fast_info
        if fast and hasattr(fast, "last_price") and fast.last_price:
            return float(fast.last_price)
    except Exception:
        pass
    # fallback — grab last close from recent history
    df = fetch_history(ticker, days=5)
    if not df.empty:
        return float(df["close"].iloc[-1])
    return None


def fetch_all_prices() -> dict[str, float]:
    """Return {short_ticker -> latest_price} for all tracked assets."""
    prices = {}
    for short, atype, name, yf_ticker in config.ASSETS:
        px = fetch_current_price(yf_ticker)
        if px is not None:
            prices[short] = px
    return prices


def fetch_all_histories(days: int | None = None) -> dict[str, pd.DataFrame]:
    """Return {short_ticker -> DataFrame} of historical data."""
    histories = {}
    for short, atype, name, yf_ticker in config.ASSETS:
        df = fetch_history(yf_ticker, days)
        if not df.empty:
            histories[short] = df
    return histories
