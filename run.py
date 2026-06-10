#!/usr/bin/env python3
"""
Paper Trading Runner — entry point for Hermes-driven trading.

Usage:
    python run.py                          # Full trading cycle
    python run.py --report                 # Just status report, no trades
    python run.py --reset                  # Reset portfolio to $10k
    python run.py --strategy rsi           # Use RSI strategy
    python run.py --backtest               # Backtest on historical data
    python run.py --backtest --strategy sma_crossover
"""

import argparse
import logging
import sys
from datetime import datetime, timedelta

import trader.config as config
from trader import engine, data, reporter, strategies

logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger("paper_trader")


def trading_cycle(strategy: str = ""):
    """Fetch data → generate signals → execute trades → report."""
    strategy = strategy or config.DEFAULT_STRATEGY
    logger.info("")
    logger.info("╔══════════════════════════════════════╗")
    logger.info("║     🔄 PAPER TRADING CYCLE           ║")
    logger.info("╚══════════════════════════════════════╝")
    logger.info(f"  Strategy: {strategy}")

    portfolio = engine.load_portfolio()
    prices = data.fetch_all_prices()
    histories = data.fetch_all_histories()

    missing = [k for k, v in prices.items() if v is None]
    if missing:
        logger.warning(f"  ⚠ Could not fetch prices for: {missing}")

    trades_made = []

    for short, atype, name, yf_ticker in config.ASSETS:
        df = histories.get(short)
        if df is None or df.empty:
            continue

        signal = strategies.get_signal(strategy, df)
        price = prices.get(short)

        if price is None:
            continue

        logger.info(f"\n  {short:>4} ({name}) — ${price:>9,.2f} → Signal: {signal}")

        has_position = short in portfolio["positions"]

        if signal == "BUY" and not has_position:
            trade = engine.buy(portfolio, short, price, reason=f"{strategy} → BUY signal")
            if trade:
                trades_made.append(trade)

        elif signal == "SELL" and has_position:
            trade = engine.sell(portfolio, short, price, reason=f"{strategy} → SELL signal")
            if trade:
                trades_made.append(trade)

        elif signal == "SELL" and not has_position:
            logger.info(f"         └─ No position to sell")

        elif signal == "BUY" and has_position:
            logger.info(f"         └─ Already holding")

        else:
            logger.info(f"         └─ Holding")

    report = reporter.generate_report(portfolio, prices, trades_made)
    logger.info(report)
    return portfolio, prices, trades_made


def backtest(strategy: str = "", days: int = 180):
    """Walk forward through historical data and simulate trading."""
    strategy = strategy or config.DEFAULT_STRATEGY
    logger.info("")
    logger.info("╔══════════════════════════════════════╗")
    logger.info(f"║     📜 BACKTEST: {strategy.upper():>16}   ║")
    logger.info(f"║     Period: {days} days                    ║")
    logger.info("╚══════════════════════════════════════╝")

    histories = data.fetch_all_histories(days=days)
    results = {}  # {ticker: {'buy_hold_return': %, 'strategy_return': %, 'trades': n}}

    for short, atype, name, yf_ticker in config.ASSETS:
        df = histories.get(short)
        if df is None or df.empty or len(df) < 50:
            logger.warning(f"  ⚠ Not enough data for {short}, skipping backtest")
            continue

        # Simulate walking through each day
        cash = 10_000.0
        position = 0.0
        trades = 0
        max_position_size = cash * config.MAX_POSITION_PCT

        for i in range(config.DATA_LOOKBACK_DAYS, len(df)):
            window = df.iloc[:i + 1]
            signal = strategies.get_signal(strategy, window)
            price = float(window["close"].iloc[-1])

            if signal == "BUY" and position == 0:
                # Enter position
                dollars = min(cash * config.ORDER_SIZE_PCT, max_position_size)
                shares = dollars / price
                if atype != "crypto":
                    shares = int(shares)
                cost = round(shares * price, 2)
                if shares > 0:
                    cash -= cost
                    position += shares
                    trades += 1

            elif signal == "SELL" and position > 0:
                # Exit position
                proceeds = round(position * price, 2)
                cash += proceeds
                position = 0
                trades += 1

        # Final value
        final_price = float(df["close"].iloc[-1])
        final_value = cash + (position * final_price)
        strategy_return = round((final_value / 10_000.0 - 1) * 100, 2)

        # Buy & hold return
        start_price = float(df["close"].iloc[config.DATA_LOOKBACK_DAYS])
        end_price = float(df["close"].iloc[-1])
        buy_hold_return = round((end_price / start_price - 1) * 100, 2)

        results[short] = {
            "strategy_return": strategy_return,
            "buy_hold_return": buy_hold_return,
            "trades": trades,
            "final_value": round(final_value, 2),
            "start_price": round(start_price, 2),
            "end_price": round(end_price, 2),
        }

        diff = strategy_return - buy_hold_return
        diff_str = f"\033[32m+{diff:.2f}%\033[0m" if diff > 0 else f"\033[31m{diff:.2f}%\033[0m" if diff < 0 else f"{diff:.2f}%"
        logger.info(
            f"  {short:>4} ({name:<14})  "
            f"Strategy: {strategy_return:>6.2f}%  "
            f"Buy&Hold: {buy_hold_return:>6.2f}%  "
            f"α={diff_str}  "
            f"Trades: {trades}"
        )

    logger.info("")
    return results


def show_report():
    """Just show current portfolio state without trading."""
    portfolio = engine.load_portfolio()
    prices = data.fetch_all_prices()
    report = reporter.generate_report(portfolio, prices, [])
    logger.info(report)


def reset_portfolio():
    """Wipe portfolio and start fresh."""
    import json
    portfolio = {
        "cash": config.INITIAL_CAPITAL,
        "positions": {},
        "trades": [],
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "updated_at": datetime.now().isoformat(timespec="seconds"),
    }
    with open(config.PORTFOLIO_FILE, "w") as f:
        json.dump(portfolio, f, indent=2)
    logger.info(f"✅ Portfolio reset to ${config.INITIAL_CAPITAL:,.2f}")


def main():
    parser = argparse.ArgumentParser(description="Paper Trading Runner")
    parser.add_argument("--report", action="store_true", help="Just show report, no trading")
    parser.add_argument("--reset", action="store_true", help="Reset portfolio to initial capital")
    parser.add_argument("--backtest", action="store_true", help="Run historical backtest")
    parser.add_argument("--days", type=int, default=180,
                        help="Days of history for backtest (default: 180)")
    parser.add_argument("--strategy", type=str, default=config.DEFAULT_STRATEGY,
                        choices=list(strategies.STRATEGIES.keys()),
                        help="Trading strategy to use")
    args = parser.parse_args()

    if args.reset:
        reset_portfolio()
    elif args.backtest:
        backtest(args.strategy, args.days)
    elif args.report:
        show_report()
    else:
        trading_cycle(args.strategy)


if __name__ == "__main__":
    main()
