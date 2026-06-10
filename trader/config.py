"""Trading configuration."""

from pathlib import Path

# ── Portfolio ──
INITIAL_CAPITAL = 10_000.0  # $10k virtual paper money
PORTFOLIO_FILE = Path(__file__).parent.parent / "portfolio.json"

# ── Assets tracked ──
# Each entry: (ticker, asset_type, name, yfinance_symbol)
ASSETS = [
    ("SPY",   "stock", "S&P 500 ETF",      "SPY"),
    ("QQQ",   "stock", "Nasdaq 100 ETF",    "QQQ"),
    ("BTC",   "crypto", "Bitcoin",          "BTC-USD"),
    ("ETH",   "crypto", "Ethereum",         "ETH-USD"),
    ("GLD",   "stock", "Gold ETF",          "GLD"),
]

# ── Risk / Sizing ──
MAX_POSITION_PCT = 0.25       # max 25% of portfolio in one asset
CASH_RESERVE_PCT = 0.10       # keep at least 10% cash
ORDER_SIZE_PCT = 0.20         # use 20% of available cash per order

# ── Strategy defaults ──
DEFAULT_STRATEGY = "sma_crossover"
SMA_FAST = 10
SMA_SLOW = 30

DATA_LOOKBACK_DAYS = 90  # fetch 90 days of history for indicators
