"""
Signal Tracker & Feedback Engine
1. Records all signals with entry price at 9:30 AM
2. Checks results at end of trading window (11:00 AM / EOD)
3. Calculates win rate, avg R:R, best/worst strategies
4. Feeds learnings back into the scoring system

Database: Simple JSON file (no external DB needed)
"""

import json
import os
import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta
from typing import Optional

TRACKER_FILE = os.path.join(os.path.dirname(__file__), "signals", "trade_history.json")


def load_history():
    """Load trade history from JSON."""
    if os.path.exists(TRACKER_FILE):
        with open(TRACKER_FILE, "r") as f:
            return json.load(f)
    return {"trades": [], "stats": {}, "learnings": []}


def save_history(history):
    """Save trade history to JSON."""
    os.makedirs(os.path.dirname(TRACKER_FILE), exist_ok=True)
    with open(TRACKER_FILE, "w") as f:
        json.dump(history, f, indent=2, default=str)


def record_signals(signals):
    """Record today's signals for later evaluation."""
    history = load_history()
    today = datetime.now().strftime("%Y-%m-%d")

    for sig in signals:
        trade = {
            "date": today,
            "ticker": sig["ticker"],
            "signal": sig["signal"],
            "strategy": sig.get("strategy", "unknown"),
            "entry_price": sig["price"],
            "stop_loss": sig["stop_loss"],
            "target": sig["target"],
            "day_target": round(sig["price"] + sig["atr"], 2) if sig["signal"] == "BUY" else round(sig["price"] - sig["atr"], 2),
            "atr": sig["atr"],
            "rsi_at_entry": sig.get("rsi"),
            "reasons": sig.get("reasons", []),
            "risk_reward": sig.get("risk_reward"),
            # Results filled in later
            "result": None,
            "exit_price": None,
            "pnl_percent": None,
            "hit_target": None,
            "hit_stop": None,
            "max_favorable": None,  # Best price reached in our direction
            "max_adverse": None,    # Worst price reached against us
            "outcome_reason": None,
        }
        history["trades"].append(trade)

    save_history(history)
    print(f"  [📝] Recorded {len(signals)} signals for tracking")


def evaluate_signals():
    """
    Check how today's (or yesterday's) signals performed.
    Fetches actual intraday price data and evaluates each trade.
    """
    history = load_history()
    today = datetime.now().strftime("%Y-%m-%d")
    yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")

    # Find unresolved trades (from today or yesterday)
    pending = [t for t in history["trades"] if t["result"] is None and t["date"] in [today, yesterday]]

    if not pending:
        print("  [i] No pending trades to evaluate")
        return

    print(f"\n  📊 Evaluating {len(pending)} signal(s)...")

    for trade in pending:
        ticker = trade["ticker"]
        try:
            # Get intraday data for the trade date
            stock = yf.Ticker(ticker)
            # Fetch 1-day of 5-min data
            df = stock.history(period="2d", interval="5m")
            if df.empty:
                continue

            # Filter to only the trading window (9:30 AM - 11:00 AM on trade date)
            trade_date = trade["date"]
            entry_price = trade["entry_price"]
            stop_loss = trade["stop_loss"]
            target = trade["day_target"]  # Use day target, not swing target

            # Get the high and low during trading window
            # Since we can't perfectly filter by date with timezone issues,
            # use the most recent day's data
            day_high = df["High"].max()
            day_low = df["Low"].min()
            close_price = df["Close"].iloc[-1]

            if trade["signal"] == "BUY":
                max_favorable = day_high
                max_adverse = day_low
                hit_target = day_high >= target
                hit_stop = day_low <= stop_loss

                if hit_stop and hit_target:
                    # Both hit — check which came first (approximate: if stop is closer to open)
                    # Conservative: call it a loss
                    trade["result"] = "LOSS"
                    trade["exit_price"] = stop_loss
                elif hit_target:
                    trade["result"] = "WIN"
                    trade["exit_price"] = target
                elif hit_stop:
                    trade["result"] = "LOSS"
                    trade["exit_price"] = stop_loss
                else:
                    # Neither hit — closed at end of window
                    if close_price > entry_price:
                        trade["result"] = "WIN"
                    else:
                        trade["result"] = "LOSS"
                    trade["exit_price"] = round(close_price, 2)

                trade["pnl_percent"] = round(((trade["exit_price"] - entry_price) / entry_price) * 100, 2)
                trade["max_favorable"] = round(max_favorable, 2)
                trade["max_adverse"] = round(max_adverse, 2)

            else:  # SELL/SHORT
                max_favorable = day_low
                max_adverse = day_high
                hit_target = day_low <= target
                hit_stop = day_high >= stop_loss

                if hit_stop and hit_target:
                    trade["result"] = "LOSS"
                    trade["exit_price"] = stop_loss
                elif hit_target:
                    trade["result"] = "WIN"
                    trade["exit_price"] = target
                elif hit_stop:
                    trade["result"] = "LOSS"
                    trade["exit_price"] = stop_loss
                else:
                    if close_price < entry_price:
                        trade["result"] = "WIN"
                    else:
                        trade["result"] = "LOSS"
                    trade["exit_price"] = round(close_price, 2)

                trade["pnl_percent"] = round(((entry_price - trade["exit_price"]) / entry_price) * 100, 2)
                trade["max_favorable"] = round(max_favorable, 2)
                trade["max_adverse"] = round(max_adverse, 2)

            trade["hit_target"] = hit_target
            trade["hit_stop"] = hit_stop

            # Analyze WHY it worked or didn't
            trade["outcome_reason"] = analyze_outcome(trade)

            emoji = "✅" if trade["result"] == "WIN" else "❌"
            print(f"    {emoji} {ticker} ({trade['signal']}): {trade['result']} | P&L: {trade['pnl_percent']:+.1f}% | {trade['outcome_reason']}")

        except Exception as e:
            print(f"    [!] Error evaluating {ticker}: {e}")

    # Update stats
    history["stats"] = calculate_stats(history["trades"])
    history["learnings"] = generate_learnings(history["trades"])

    save_history(history)
    return history["stats"]


def analyze_outcome(trade):
    """Determine why a trade won or lost."""
    if trade["result"] == "WIN":
        if trade["hit_target"]:
            return "Hit target — setup played out perfectly"
        else:
            return "Closed in profit before target (time exit)"
    else:
        if trade["hit_stop"]:
            # Analyze if it was a valid stop or too tight
            entry = trade["entry_price"]
            stop = trade["stop_loss"]
            max_fav = trade["max_favorable"]
            if trade["signal"] == "BUY":
                went_favorable = max_fav > entry * 1.005
            else:
                went_favorable = max_fav < entry * 0.995

            if went_favorable:
                return "Hit stop after initially moving in our favor — stop may be too tight"
            else:
                return "Went against us immediately — setup was wrong"
        else:
            return "Closed at a loss (time exit) — move was too slow"


def calculate_stats(trades):
    """Calculate overall and per-strategy performance stats."""
    resolved = [t for t in trades if t["result"] is not None]
    if not resolved:
        return {}

    wins = [t for t in resolved if t["result"] == "WIN"]
    losses = [t for t in resolved if t["result"] == "LOSS"]

    total = len(resolved)
    win_rate = round(len(wins) / total * 100, 1) if total > 0 else 0
    avg_win = round(sum(t["pnl_percent"] for t in wins) / len(wins), 2) if wins else 0
    avg_loss = round(sum(t["pnl_percent"] for t in losses) / len(losses), 2) if losses else 0

    # Expectancy: (win_rate * avg_win) - (loss_rate * avg_loss)
    expectancy = round((win_rate/100 * avg_win) + ((100-win_rate)/100 * avg_loss), 2)

    # Per-strategy breakdown
    strategies = {}
    for t in resolved:
        strat = t.get("strategy", "unknown")
        if strat not in strategies:
            strategies[strat] = {"wins": 0, "losses": 0, "pnl": []}
        if t["result"] == "WIN":
            strategies[strat]["wins"] += 1
        else:
            strategies[strat]["losses"] += 1
        strategies[strat]["pnl"].append(t["pnl_percent"])

    strat_stats = {}
    for strat, data in strategies.items():
        total_s = data["wins"] + data["losses"]
        strat_stats[strat] = {
            "win_rate": round(data["wins"] / total_s * 100, 1) if total_s > 0 else 0,
            "trades": total_s,
            "avg_pnl": round(sum(data["pnl"]) / len(data["pnl"]), 2) if data["pnl"] else 0,
        }

    # Per-ticker breakdown
    tickers = {}
    for t in resolved:
        tk = t["ticker"]
        if tk not in tickers:
            tickers[tk] = {"wins": 0, "losses": 0}
        if t["result"] == "WIN":
            tickers[tk]["wins"] += 1
        else:
            tickers[tk]["losses"] += 1

    stats = {
        "total_trades": total,
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": win_rate,
        "avg_win_pct": avg_win,
        "avg_loss_pct": avg_loss,
        "expectancy": expectancy,
        "best_strategy": max(strat_stats.items(), key=lambda x: x[1]["win_rate"])[0] if strat_stats else None,
        "worst_strategy": min(strat_stats.items(), key=lambda x: x[1]["win_rate"])[0] if strat_stats else None,
        "strategy_breakdown": strat_stats,
        "ticker_breakdown": tickers,
        "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }

    return stats


def generate_learnings(trades):
    """Generate actionable learnings from trade history."""
    resolved = [t for t in trades if t["result"] is not None]
    if len(resolved) < 5:
        return ["Not enough data yet (need 5+ trades for learnings)"]

    learnings = []

    # Check if stops are too tight
    stopped_out = [t for t in resolved if t["hit_stop"]]
    went_favorable_then_stopped = [t for t in stopped_out if "initially moving in our favor" in (t.get("outcome_reason") or "")]
    if len(went_favorable_then_stopped) > len(stopped_out) * 0.3:
        learnings.append("ADJUST: Stops may be too tight — 30%+ of losses went in our favor first. Consider widening stop by 0.5x ATR.")

    # Check strategy performance
    stats = calculate_stats(resolved)
    for strat, data in stats.get("strategy_breakdown", {}).items():
        if data["trades"] >= 3:
            if data["win_rate"] < 35:
                learnings.append(f"DISABLE: '{strat}' has only {data['win_rate']}% win rate over {data['trades']} trades. Consider disabling.")
            elif data["win_rate"] > 65:
                learnings.append(f"BOOST: '{strat}' has {data['win_rate']}% win rate! Prioritize these setups.")

    # Check if BUY or SELL signals are better
    buys = [t for t in resolved if t["signal"] == "BUY"]
    sells = [t for t in resolved if t["signal"] == "SELL"]
    if len(buys) >= 3 and len(sells) >= 3:
        buy_wr = sum(1 for t in buys if t["result"] == "WIN") / len(buys) * 100
        sell_wr = sum(1 for t in sells if t["result"] == "WIN") / len(sells) * 100
        if buy_wr > sell_wr + 15:
            learnings.append(f"BIAS: BUY signals ({buy_wr:.0f}%) outperform SELL signals ({sell_wr:.0f}%). Market may be in uptrend — favor longs.")
        elif sell_wr > buy_wr + 15:
            learnings.append(f"BIAS: SELL signals ({sell_wr:.0f}%) outperform BUY signals ({buy_wr:.0f}%). Market may be in downtrend — favor shorts.")

    # Check time-of-week patterns
    # (would need more data for this)

    if not learnings:
        learnings.append("Performance is balanced. Continue with current settings.")

    return learnings


def get_performance_report():
    """Generate a formatted performance report."""
    history = load_history()
    stats = history.get("stats", {})
    learnings = history.get("learnings", [])

    if not stats:
        return "No trade history yet. Run evaluate_signals() after market close."

    report = f"""
{'═' * 50}
📊 PERFORMANCE REPORT — {stats.get('last_updated', 'N/A')}
{'═' * 50}

Overall:
  Total Trades:  {stats['total_trades']}
  Win Rate:      {stats['win_rate']}%  ({stats['wins']}W / {stats['losses']}L)
  Avg Win:       +{stats['avg_win_pct']}%
  Avg Loss:      {stats['avg_loss_pct']}%
  Expectancy:    {stats['expectancy']}% per trade

Strategy Breakdown:
"""
    for strat, data in stats.get("strategy_breakdown", {}).items():
        report += f"  {strat}: {data['win_rate']}% WR ({data['trades']} trades, avg {data['avg_pnl']:+.1f}%)\n"

    report += f"""
Best Strategy:  {stats.get('best_strategy', 'N/A')}
Worst Strategy: {stats.get('worst_strategy', 'N/A')}

{'─' * 50}
🧠 LEARNINGS & ADJUSTMENTS:
"""
    for learning in learnings:
        report += f"  • {learning}\n"

    report += f"{'═' * 50}\n"
    return report


def get_strategy_adjustments():
    """
    Returns adjustments the agent should apply based on learnings.
    This is the FEEDBACK mechanism — it modifies signal generation.
    """
    history = load_history()
    resolved = [t for t in history["trades"] if t["result"] is not None]

    adjustments = {
        "disabled_strategies": [],   # Strategies to skip
        "boosted_strategies": [],    # Strategies to prioritize
        "stop_multiplier_adj": 0,    # Widen/tighten stops
        "favor_direction": None,     # "BUY" or "SELL" or None
        "avoid_tickers": [],         # Tickers that consistently fail
    }

    if len(resolved) < 5:
        return adjustments

    stats = calculate_stats(resolved)

    # Disable losing strategies
    for strat, data in stats.get("strategy_breakdown", {}).items():
        if data["trades"] >= 3 and data["win_rate"] < 30:
            adjustments["disabled_strategies"].append(strat)
        elif data["trades"] >= 3 and data["win_rate"] > 65:
            adjustments["boosted_strategies"].append(strat)

    # Adjust stops
    stopped_out = [t for t in resolved if t["hit_stop"]]
    went_favorable_first = [t for t in stopped_out if "too tight" in (t.get("outcome_reason") or "")]
    if len(went_favorable_first) > len(stopped_out) * 0.3:
        adjustments["stop_multiplier_adj"] = 0.5  # Widen by 0.5x ATR

    # Direction bias
    buys = [t for t in resolved if t["signal"] == "BUY"]
    sells = [t for t in resolved if t["signal"] == "SELL"]
    if len(buys) >= 3 and len(sells) >= 3:
        buy_wr = sum(1 for t in buys if t["result"] == "WIN") / len(buys) * 100
        sell_wr = sum(1 for t in sells if t["result"] == "WIN") / len(sells) * 100
        if buy_wr > sell_wr + 20:
            adjustments["favor_direction"] = "BUY"
        elif sell_wr > buy_wr + 20:
            adjustments["favor_direction"] = "SELL"

    # Avoid bad tickers
    for tk, data in stats.get("ticker_breakdown", {}).items():
        total = data["wins"] + data["losses"]
        if total >= 3 and data["wins"] / total < 0.25:
            adjustments["avoid_tickers"].append(tk)

    return adjustments
