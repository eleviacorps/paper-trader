"""Report generation — human-readable trading summaries."""

import logging
from datetime import datetime

from . import config, engine

logger = logging.getLogger("paper_trader")


# ── Helper: colorise PnL ──

def _color(val: float, good_up: bool = True) -> str:
    """Return ANSI colour string for a number."""
    if val > 0:
        return f"\033[32m{val:+.2f}\033[0m" if good_up else f"\033[32m{val:.2f}\033[0m"
    if val < 0:
        return f"\033[31m{val:+.2f}\033[0m" if good_up else f"\033[31m{val:.2f}\033[0m"
    return f"{val:.2f}"


def _green(s: str) -> str:
    return f"\033[32m{s}\033[0m"


def _red(s: str) -> str:
    return f"\033[31m{s}\033[0m"


def _yellow(s: str) -> str:
    return f"\033[33m{s}\033[0m"


def _bold(s: str) -> str:
    return f"\033[1m{s}\033[0m"


def generate_report(portfolio: dict, prices: dict[str, float],
                    trades_executed: list[dict]) -> str:
    """Build a terminal-friendly trading report string."""
    val = engine.portfolio_value(portfolio, prices)
    start = config.INITIAL_CAPITAL
    ret_pct = engine.total_return_pct(portfolio, prices)
    cash = portfolio["cash"]
    alloc = engine.allocation(portfolio, prices)
    realised = engine.total_realised_pnl(portfolio)
    unrealised = engine.total_open_pnl(portfolio, prices)

    lines = []
    lines.append("")
    lines.append(_bold("╔══════════════════════════════════════════════╗"))
    lines.append(_bold("║         📊 PAPER TRADING REPORT             ║"))
    lines.append(_bold("╚══════════════════════════════════════════════╝"))
    lines.append(f"  Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")

    # ── Portfolio Summary ──
    lines.append(_bold("📈 Portfolio Summary"))
    lines.append(f"  Initial capital:  ${start:>8,.2f}")
    lines.append(f"  Current value:   ${val:>8,.2f}  ({_color(ret_pct)}%)")
    lines.append(f"  Cash:            ${cash:>8,.2f}  ({alloc.get('cash', 0):.1f}%)")
    lines.append(f"  Realised PnL:    {_color(realised)}")
    lines.append(f"  Unrealised PnL:  {_color(unrealised)}")
    lines.append("")

    # ── Positions ──
    if portfolio["positions"]:
        lines.append(_bold("💼 Open Positions"))
        for ticker, pos in sorted(portfolio["positions"].items()):
            px = prices.get(ticker, 0)
            mkt_val = round(pos["shares"] * px, 2)
            upnl = engine.open_pnl(portfolio, ticker, prices)
            pct_alloc = alloc.get(ticker, 0)
            asset_info = ""
            for short, atype, name, _ in config.ASSETS:
                if short == ticker:
                    asset_info = f" [{name}]"
                    break
            lines.append(f"  {_bold(ticker)}{asset_info}")
            lines.append(f"    Shares:    {pos['shares']}")
            lines.append(f"    Avg Cost:  ${pos['avg_cost']:<8,.2f}")
            lines.append(f"    Last:      ${px:<8,.2f}")
            lines.append(f"    Market:    ${mkt_val:<8,.2f}  ({pct_alloc:.1f}%)")
            lines.append(f"    Unrealised: {_color(upnl)}")
            lines.append("")
    else:
        lines.append(_bold("💼 Open Positions"))
        lines.append(_yellow("  No open positions.\n"))

    # ── Today's trades ──
    if trades_executed:
        lines.append(_bold("📋 Trades Executed This Run"))
        for t in trades_executed:
            side_col = _green("BUY") if t["side"] == "BUY" else _red("SELL")
            pnl_str = f"  PnL: {_color(t['pnl'])}" if t["side"] == "SELL" else ""
            lines.append(f"  {side_col} {t['shares']:>6} {t['ticker']} @ ${t['price']:<8,.2f} "
                         f"(${t['value']:<8,.2f}){pnl_str}")
            if t.get("reason"):
                lines.append(f"         └─ {t['reason']}")
            lines.append("")
    else:
        lines.append(_bold("📋 Trades Executed This Run"))
        lines.append(_yellow("  No trades this cycle.\n"))

    # ── Market Snapshot ──
    lines.append(_bold("🌍 Market Snapshot"))
    for short, atype, name, _ in config.ASSETS:
        px = prices.get(short)
        if px is not None:
            lines.append(f"  {short:>4} ({name:<14})  ${px:>9,.2f}")
    lines.append("")

    # ── Trade History (last 5) ──
    if portfolio["trades"]:
        lines.append(_bold("📜 Recent Trade History (last 5)"))
        for t in portfolio["trades"][-5:]:
            side_col = _green("BUY") if t["side"] == "BUY" else _red("SELL")
            ts = t["timestamp"][:16] if "T" in t["timestamp"] else t["timestamp"]
            pnl_frag = f"  PnL: {_color(t['pnl'])}" if t["side"] == "SELL" else ""
            lines.append(f"  [{ts}] {side_col} {t['shares']:>6} {t['ticker']} @ ${t['price']:<8,.2f} {pnl_frag}")
        lines.append("")

    # ── Strategy info ──
    lines.append(f"  Strategy: {_bold(config.DEFAULT_STRATEGY.upper())}  "
                 f"(fast SMA={config.SMA_FAST}, slow SMA={config.SMA_SLOW})")
    lines.append(f"  Assets: {', '.join(a[0] for a in config.ASSETS)}")
    lines.append("")

    return "\n".join(lines)
