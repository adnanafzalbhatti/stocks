"""
Backtesting Engine
Replays historical data through all strategies and reports performance.
Usage:
    python backtest.py                  # Backtest last 3 months
    python backtest.py --days 60        # Backtest last 60 days
    python backtest.py --ticker TSLA    # Backtest single ticker
"""

import sys
import os
import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta
from typing import List, Dict
from config import WATCHLIST
from indicators import compute_indicators, analyze_stock, get_market_trend, _market_trend_cache


def fetch_daily_data(ticker: str, days: int = 90) -> pd.DataFrame:
    """Fetch daily OHLCV data for backtesting."""
    try:
        stock = yf.Ticker(ticker)
        df = stock.history(period=f"{days}d", interval="1d")
        if df.empty or len(df) < 30:
            return pd.DataFrame()
        return df
    except Exception:
        return pd.DataFrame()


def simulate_intraday_outcome(df: pd.DataFrame, signal: dict, bar_idx: int) -> dict:
    """
    Simulate what would happen the NEXT day after a signal.
    Uses next day's OHLC to check if target/stop would be hit.
    """
    if bar_idx + 1 >= len(df):
        return {"result": None, "reason": "No next-day data"}

    next_day = df.iloc[bar_idx + 1]
    entry = signal["price"]
    target = signal["target"]
    stop = signal["stop_loss"]

    if signal["signal"] == "BUY":
        # Check stop first (conservative)
        if next_day["Low"] <= stop:
            exit_price = stop
            hit_stop = True
            hit_target = False
        elif next_day["High"] >= target:
            exit_price = target
            hit_target = True
            hit_stop = False
        else:
            # Time exit — close at end of day close
            exit_price = next_day["Close"]
            hit_target = False
            hit_stop = False

        pnl_pct = ((exit_price - entry) / entry) * 100
    else:  # SELL
        if next_day["High"] >= stop:
            exit_price = stop
            hit_stop = True
            hit_target = False
        elif next_day["Low"] <= target:
            exit_price = target
            hit_target = True
            hit_stop = False
        else:
            exit_price = next_day["Close"]
            hit_target = False
            hit_stop = False

        pnl_pct = ((entry - exit_price) / entry) * 100

    result = "WIN" if pnl_pct > 0 else "LOSS"

    return {
        "result": result,
        "exit_price": round(exit_price, 2),
        "pnl_pct": round(pnl_pct, 2),
        "hit_target": hit_target,
        "hit_stop": hit_stop,
        "reason": (
            "Hit target" if hit_target else
            "Hit stop" if hit_stop else
            f"Time exit ({pnl_pct:+.1f}%)"
        ),
    }


def run_backtest(tickers: List[str] = None, days: int = 90, apply_filters: bool = True) -> Dict:
    """
    Run backtest across all tickers and strategies.
    Walks through each day, generates signals, checks next-day outcome.
    If apply_filters=True, uses auto-tuning disabled strategies/avoided tickers.
    """
    if tickers is None:
        tickers = WATCHLIST

    # Load auto-tuning filters
    disabled_strategies = []
    avoid_tickers = []
    if apply_filters:
        try:
            from daily_report import get_active_adjustments
            adj = get_active_adjustments()
            disabled_strategies = adj.get("disabled_strategies", [])
            avoid_tickers = adj.get("avoid_tickers", [])
            tickers = [t for t in tickers if t not in avoid_tickers]
            print(f"  🧠 Filters: disabled {disabled_strategies}")
            print(f"  🧠 Avoided tickers: {avoid_tickers}")
        except Exception:
            pass

    print(f"\n{'='*60}")
    print(f"  📊 BACKTESTING ENGINE")
    print(f"  Tickers: {len(tickers)} | Period: {days} days")
    print(f"  Filters: {'ON' if apply_filters else 'OFF'}")
    print(f"{'='*60}\n")

    all_trades = []
    total_signals = 0
    MAX_SIGNALS_PER_DAY = 5  # Match live agent's cap

    # Step 1: Collect all signals per ticker per day
    ticker_data = {}
    for ticker in tickers:
        print(f"  [{ticker}] ", end="")
        df = fetch_daily_data(ticker, days + 30)
        if df.empty:
            print("no data")
            continue

        df = compute_indicators(df)
        if len(df) < 30:
            print("insufficient data")
            continue

        ticker_data[ticker] = df
        print("✓")

    # Step 2: Walk through each day, collect signals from ALL tickers, pick top 5
    # Get the union of all trading dates
    all_dates = set()
    for df in ticker_data.values():
        for i in range(30, len(df) - 1):
            all_dates.add(df.index[i].strftime("%Y-%m-%d"))
    all_dates = sorted(all_dates)

    print(f"\n  Simulating {len(all_dates)} trading days, max {MAX_SIGNALS_PER_DAY} signals/day...\n")

    for date_str in all_dates:
        _market_trend_cache.clear()
        day_signals = []

        for ticker, df in ticker_data.items():
            # Find this date in the ticker's data
            date_indices = [i for i in range(30, len(df) - 1)
                           if df.index[i].strftime("%Y-%m-%d") == date_str]
            if not date_indices:
                continue
            i = date_indices[0]

            df_slice = df.iloc[:i+1].copy()
            signal = analyze_stock(df_slice, ticker)

            if signal:
                if apply_filters and any(s in signal.get("strategy", "") for s in disabled_strategies):
                    continue
                day_signals.append((signal, i, ticker, df))

        # Sort by score (highest first) and take top N — same as live agent
        day_signals.sort(key=lambda x: x[0].get("score", 0), reverse=True)
        day_signals = day_signals[:MAX_SIGNALS_PER_DAY]

        for signal, i, ticker, df in day_signals:
            outcome = simulate_intraday_outcome(df, signal, i)
            if outcome["result"]:
                trade = {
                    "date": date_str,
                    "ticker": ticker,
                    "signal": signal["signal"],
                    "strategy": signal.get("strategy", "unknown"),
                    "entry": signal["price"],
                    "target": signal["target"],
                    "stop": signal["stop_loss"],
                    "exit": outcome["exit_price"],
                    "pnl_pct": outcome["pnl_pct"],
                    "result": outcome["result"],
                    "hit_target": outcome["hit_target"],
                    "hit_stop": outcome["hit_stop"],
                    "reason": outcome["reason"],
                    "rsi": signal.get("rsi"),
                    "adx": signal.get("adx"),
                    "rr": signal.get("risk_reward"),
                    "score": signal.get("score"),
                }
                all_trades.append(trade)
                total_signals += 1

    print(f"  Total: {total_signals} trades over {len(all_dates)} days "
          f"(avg {total_signals/len(all_dates):.1f}/day)")

    return analyze_backtest_results(all_trades)

    return analyze_backtest_results(all_trades)


def analyze_backtest_results(trades: List[Dict]) -> Dict:
    """Analyze and report backtest results."""
    if not trades:
        print("\n  No trades generated. Try adjusting parameters.")
        return {}

    df = pd.DataFrame(trades)
    wins = df[df["result"] == "WIN"]
    losses = df[df["result"] == "LOSS"]

    total = len(df)
    win_count = len(wins)
    loss_count = len(losses)
    win_rate = (win_count / total * 100) if total > 0 else 0

    avg_win = wins["pnl_pct"].mean() if len(wins) > 0 else 0
    avg_loss = losses["pnl_pct"].mean() if len(losses) > 0 else 0

    gross_profit = wins["pnl_pct"].sum() if len(wins) > 0 else 0
    gross_loss = abs(losses["pnl_pct"].sum()) if len(losses) > 0 else 0
    profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else float('inf')

    expectancy = df["pnl_pct"].mean()
    total_return = df["pnl_pct"].sum()

    # Sharpe-like ratio (return / std dev)
    if df["pnl_pct"].std() > 0:
        sharpe = (df["pnl_pct"].mean() / df["pnl_pct"].std()) * np.sqrt(252)
    else:
        sharpe = 0

    # Max drawdown
    cumulative = df["pnl_pct"].cumsum()
    peak = cumulative.cummax()
    drawdown = cumulative - peak
    max_drawdown = drawdown.min()

    # Strategy breakdown
    strat_stats = {}
    for strat in df["strategy"].unique():
        strat_df = df[df["strategy"] == strat]
        s_wins = strat_df[strat_df["result"] == "WIN"]
        s_total = len(strat_df)
        strat_stats[strat] = {
            "trades": s_total,
            "win_rate": round(len(s_wins) / s_total * 100, 1) if s_total > 0 else 0,
            "avg_pnl": round(strat_df["pnl_pct"].mean(), 2),
            "profit_factor": round(
                s_wins["pnl_pct"].sum() / abs(strat_df[strat_df["result"] == "LOSS"]["pnl_pct"].sum())
                if strat_df[strat_df["result"] == "LOSS"]["pnl_pct"].sum() != 0 else float('inf'),
                2
            ),
            "total_pnl": round(strat_df["pnl_pct"].sum(), 2),
        }

    # Ticker breakdown (top 5 best/worst)
    ticker_pnl = df.groupby("ticker")["pnl_pct"].agg(["sum", "count", "mean"]).round(2)
    ticker_pnl.columns = ["total_pnl", "trades", "avg_pnl"]
    ticker_pnl = ticker_pnl.sort_values("total_pnl", ascending=False)

    # Print report
    report = f"""
{'═'*60}
📊 BACKTEST RESULTS
{'═'*60}

📈 OVERALL PERFORMANCE:
  Total Trades:   {total}
  Win Rate:       {win_rate:.1f}% ({win_count}W / {loss_count}L)
  Avg Win:        +{avg_win:.2f}%
  Avg Loss:       {avg_loss:.2f}%
  Profit Factor:  {profit_factor:.2f}
  Expectancy:     {expectancy:+.2f}% per trade
  Total Return:   {total_return:+.1f}%
  Sharpe Ratio:   {sharpe:.2f}
  Max Drawdown:   {max_drawdown:.1f}%

{'─'*60}
📋 STRATEGY BREAKDOWN:
"""
    for strat, data in sorted(strat_stats.items(), key=lambda x: x[1]["profit_factor"], reverse=True):
        status = "✅" if data["win_rate"] >= 55 else "⚠️" if data["win_rate"] >= 40 else "❌"
        report += f"  {status} {strat}\n"
        report += f"     WR: {data['win_rate']}% | Trades: {data['trades']} | PF: {data['profit_factor']} | Total: {data['total_pnl']:+.1f}%\n"

    report += f"""
{'─'*60}
🏆 TOP 5 TICKERS:
"""
    for ticker, row in ticker_pnl.head(5).iterrows():
        report += f"  🟢 {ticker}: {row['total_pnl']:+.1f}% ({int(row['trades'])} trades, avg {row['avg_pnl']:+.2f}%)\n"

    report += f"""
💀 BOTTOM 5 TICKERS:
"""
    for ticker, row in ticker_pnl.tail(5).iterrows():
        report += f"  🔴 {ticker}: {row['total_pnl']:+.1f}% ({int(row['trades'])} trades, avg {row['avg_pnl']:+.2f}%)\n"

    # Target hit analysis
    target_hits = df["hit_target"].sum()
    stop_hits = df["hit_stop"].sum()
    time_exits = total - target_hits - stop_hits
    report += f"""
{'─'*60}
🎯 EXIT ANALYSIS:
  Target Hit:  {target_hits} ({target_hits/total*100:.0f}%)
  Stop Hit:    {stop_hits} ({stop_hits/total*100:.0f}%)
  Time Exit:   {time_exits} ({time_exits/total*100:.0f}%)

{'═'*60}
"""

    print(report)

    # Save backtest data to files
    try:
        import json
        os.makedirs("signals", exist_ok=True)

        # Save all trades (detailed)
        trades_file = os.path.join("signals", "stock_backtest_trades.json")
        with open(trades_file, "w") as f:
            json.dump(trades, f, indent=2)
        print(f"  [✓] Trade data saved to {trades_file} ({len(trades)} trades)")

        # Append summary to backtest history log
        history_file = os.path.join("signals", "stock_backtest_history.json")
        history = []
        if os.path.exists(history_file):
            with open(history_file, "r") as f:
                history = json.load(f)
        history.append({
            "timestamp": datetime.now().strftime("%Y-%m-%d_%H%M"),
            "days": len(set(t["date"] for t in trades)),
            "total_trades": total,
            "win_rate": round(win_rate, 1),
            "profit_factor": round(profit_factor, 2),
            "expectancy": round(expectancy, 2),
            "total_return": round(total_return, 1),
            "sharpe": round(sharpe, 2),
            "max_drawdown": round(max_drawdown, 1),
            "strat_stats": strat_stats,
        })
        with open(history_file, "w") as f:
            json.dump(history, f, indent=2)
        print(f"  [✓] Summary appended to {history_file} (run #{len(history)})")
    except Exception as e:
        print(f"  [!] Save failed: {e}")

    # Send to Telegram
    try:
        from notifications import send_telegram
        # Truncate for Telegram (4096 char limit)
        tg_report = report[:4000]
        send_telegram(tg_report)
        print("  [✓] Report sent to Telegram")
    except Exception as e:
        print(f"  [!] Telegram send failed: {e}")

    return {
        "total_trades": total,
        "win_rate": round(win_rate, 1),
        "profit_factor": round(profit_factor, 2),
        "expectancy": round(expectancy, 2),
        "sharpe": round(sharpe, 2),
        "max_drawdown": round(max_drawdown, 1),
        "total_return": round(total_return, 1),
        "strategy_stats": strat_stats,
        "trades": trades,
    }


if __name__ == "__main__":
    days = 90
    tickers = None
    apply_filters = True

    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--days" and i + 1 < len(args):
            days = int(args[i + 1])
            i += 2
        elif args[i] == "--ticker" and i + 1 < len(args):
            tickers = [args[i + 1].upper()]
            i += 2
        elif args[i] == "--raw":
            apply_filters = False
            i += 1
        else:
            i += 1

    results = run_backtest(tickers=tickers, days=days, apply_filters=apply_filters)
