"""Paper trading engine — portfolio state & order execution."""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from . import config

logger = logging.getLogger("paper_trader")


# ── Portfolio helpers ──

def _default_portfolio() -> dict:
    return {
        "cash": config.INITIAL_CAPITAL,
        "positions": {},      # {ticker: {"shares": 0, "avg_cost": 0}}
        "trades": [],          # list of executed trade dicts
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "updated_at": datetime.now().isoformat(timespec="seconds"),
    }


def load_portfolio() -> dict:
    if config.PORTFOLIO_FILE.exists():
        with open(config.PORTFOLIO_FILE) as f:
            return json.load(f)
    return _default_portfolio()


def _save_portfolio(portfolio: dict):
    portfolio["updated_at"] = datetime.now().isoformat(timespec="seconds")
    config.PORTFOLIO_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(config.PORTFOLIO_FILE, "w") as f:
        json.dump(portfolio, f, indent=2)


# ── Portfolio metrics ──

def portfolio_value(portfolio: dict, prices: dict[str, float]) -> float:
    """Total portfolio value = cash + sum(position_market_values)."""
    total = portfolio["cash"]
    for ticker, pos in portfolio["positions"].items():
        px = prices.get(ticker)
        if px is not None:
            total += pos["shares"] * px
    return round(total, 2)


def position_value(portfolio: dict, ticker: str, prices: dict[str, float]) -> float:
    px = prices.get(ticker, 0)
    shares = portfolio["positions"].get(ticker, {}).get("shares", 0)
    return round(shares * px, 2)


def open_pnl(portfolio: dict, ticker: str, prices: dict[str, float]) -> float:
    """Unrealised P&L for a single position."""
    pos = portfolio["positions"].get(ticker)
    if not pos or pos["shares"] == 0:
        return 0.0
    px = prices.get(ticker, 0)
    cost = pos["shares"] * pos["avg_cost"]
    market = pos["shares"] * px
    return round(market - cost, 2)


def total_open_pnl(portfolio: dict, prices: dict[str, float]) -> float:
    return sum(open_pnl(portfolio, t, prices) for t in portfolio["positions"])


def total_realised_pnl(portfolio: dict) -> float:
    return sum(t["pnl"] for t in portfolio["trades"] if t.get("pnl"))


def total_return_pct(portfolio: dict, prices: dict[str, float]) -> float:
    val = portfolio_value(portfolio, prices)
    return round(((val - config.INITIAL_CAPITAL) / config.INITIAL_CAPITAL) * 100, 2)


def allocation(portfolio: dict, prices: dict[str, float]) -> dict[str, float]:
    """Return {ticker: pct_of_total_portfolio}."""
    total = portfolio_value(portfolio, prices)
    if total <= 0:
        return {}
    alloc = {}
    alloc["cash"] = round(portfolio["cash"] / total * 100, 1)
    for ticker in portfolio["positions"]:
        pv = position_value(portfolio, ticker, prices)
        if pv > 0:
            alloc[ticker] = round(pv / total * 100, 1)
    return alloc


# ── Order execution ──

def _lookup_asset_info(ticker: str):
    for short, atype, name, yf_ticker in config.ASSETS:
        if short == ticker:
            return atype, name, yf_ticker
    return None, None, None


def _fmt_shares(shares: float, atype: str = "crypto") -> str:
    """Format shares nicely: integer for stocks, decimals for crypto."""
    if atype == "crypto":
        if shares < 0.001:
            return f"{shares:.8f}"
        return f"{shares:.6f}"
    return str(int(shares))


def buy(portfolio: dict, ticker: str, price: float, reason: str = "") -> dict | None:
    """Execute a market buy order. Returns trade dict or None."""
    atype, name, _ = _lookup_asset_info(ticker)
    if atype is None:
        logger.warning("Unknown ticker: %s", ticker)
        return None

    # Calculate order size
    cash_available = portfolio["cash"]
    reserve = config.INITIAL_CAPITAL * config.CASH_RESERVE_PCT
    usable = max(0, cash_available - reserve)
    if usable <= 0:
        logger.info("  ⛔ Not enough cash to buy %s", ticker)
        return None

    dollars_to_spend = min(usable * config.ORDER_SIZE_PCT,
                           config.INITIAL_CAPITAL * config.MAX_POSITION_PCT)
    # Minimum order: stocks need ~1 share, crypto can be fractional
    min_cost = price if atype == "stock" else 10.0  # crypto min = $10
    if dollars_to_spend < min_cost:
        logger.info("  ⛔ Insufficient funds for %s at $%.2f (need $%.2f)",
                     ticker, price, min_cost)
        return None

    raw_shares = dollars_to_spend / price
    shares = round(raw_shares, 6) if atype == "crypto" else int(raw_shares)
    if shares <= 0:
        logger.info("  ⛔ Not enough to buy even 1 unit of %s at $%.2f", ticker, price)
        return None
    cost = round(shares * price, 2)

    # Update cash
    portfolio["cash"] = round(portfolio["cash"] - cost, 2)

    # Update position
    pos = portfolio["positions"].setdefault(ticker, {"shares": 0, "avg_cost": 0.0})
    total_cost = pos["avg_cost"] * pos["shares"] + cost
    pos["shares"] += shares
    pos["avg_cost"] = round(total_cost / pos["shares"], 2) if pos["shares"] else 0

    trade = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "ticker": ticker,
        "side": "BUY",
        "shares": shares,
        "price": round(price, 2),
        "value": cost,
        "pnl": 0,
        "reason": reason,
        "atype": atype,
    }
    portfolio["trades"].append(trade)
    _save_portfolio(portfolio)
    logger.info("  ✅ BUY %s %s @ $%.2f ($%.2f) — %s",
                _fmt_shares(shares, atype), ticker, price, cost, reason)
    return trade


def sell(portfolio: dict, ticker: str, price: float, reason: str = "") -> dict | None:
    """Execute a market sell order. Returns trade dict or None."""
    atype, name, _ = _lookup_asset_info(ticker)
    pos = portfolio["positions"].get(ticker)
    if not pos or pos["shares"] <= 0:
        logger.info("  ⛔ No position in %s to sell", ticker)
        return None

    shares = pos["shares"]
    proceeds = round(shares * price, 2)
    cost_basis = round(shares * pos["avg_cost"], 2)
    pnl = round(proceeds - cost_basis, 2)

    # Update cash
    portfolio["cash"] = round(portfolio["cash"] + proceeds, 2)

    # Remove position
    del portfolio["positions"][ticker]

    trade = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "ticker": ticker,
        "side": "SELL",
        "shares": shares,
        "price": round(price, 2),
        "value": proceeds,
        "pnl": pnl,
        "reason": reason,
        "atype": atype,
    }
    portfolio["trades"].append(trade)
    _save_portfolio(portfolio)
    logger.info("  ✅ SELL %s %s @ $%.2f ($%.2f) PnL: $%.2f — %s",
                _fmt_shares(shares), ticker, price, proceeds, pnl, reason)
    return trade


def close_all(portfolio: dict, prices: dict[str, float], reason: str = "Manual close"):
    """Close all open positions."""
    for ticker in list(portfolio["positions"].keys()):
        px = prices.get(ticker)
        if px:
            sell(portfolio, ticker, px, reason)
