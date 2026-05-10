"""
Crypto Backtesting Engine
Replays historical 15-min data through all crypto scalp strategies.
Usage:
    python crypto_backtest.py                  # Backtest last 30 days
    python crypto_backtest.py --days 60        # Backtest last 60 days
    python crypto_backtest.py --ticker BTC-USD # Backtest single ticker
    python crypto_backtest.py --raw            # No filters (all strategies)
"""

import sys
import json
import os
import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from crypto_config import (
    SCALP_WATCHLIST, SCALP_RSI_PERIOD, SCALP_RSI_OVERSOLD, SCALP_RSI_OVERBOUGHT,
    SCALP_EMA_FAST, SCALP_EMA_SLOW, SCALP_ATR_PERIOD,
    SCALP_ATR_STOP, SCALP_ATR_TARGET, SCALP_MIN_VOLUME_MULT,
)
from crypto_scalp import compute_scalp_indicators, analyze_scalp
from notifications import send_telegram

TUNING_FILE = os.path.join("signals", "crypto_tuning.json")
MAX_SIGNALS_PER_SESSION = 3  # Match live agent's cap


def load_crypto_tuning() -> dict:
    """Load crypto auto-tuning filters."""
    if os.path.exists(TUNING_FILE):
        with open(TUNING_FILE, "r") as f:
            return json.load(f)
    return {
        "disabled_strategies": [],
        "avoid_tickers": [],
        "target_multiplier": 1.0,
        "stop_multiplier": 1.0,
    }


def save_crypto_tuning(tuning: dict):
    """Save crypto auto-tuning filters."""
    os.makedirs("signals", exist_ok=True)
    with open(TUNING_FILE, "w") as f:
        json.dump(tuning, f, indent=2)


def fetch_crypto_data(ticker: str, days: int = 30) -> pd.DataFrame:
    """Fetch 15-min candle data for crypto backtesting."""
    try:
        stock = yf.Ticker(ticker)
        # yfinance limits 15m data to ~60 days, fetch in chunks if needed
        if days <= 59:
            df = stock.history(period=f"{days}d", interval="15m")
        else:
            # Fetch in 59-day chunks
            frames = []
            end = datetime.now()
            remaining = days
            while remaining > 0:
                chunk = min(remaining, 59)
                start = end - timedelta(days=chunk)
                chunk_df = stock.history(start=start, end=end, interval="15m")
                if not chunk_df.empty:
                    frames.append(chunk_df)
                end = start
                remaining -= chunk
            if frames:
                df = pd.concat(frames[::-1])  # Reverse to chronological
                df = df[~df.index.duplicated(keep='first')]
            else:
                return pd.DataFrame()

        if df.empty or len(df) < 50:
            return pd.DataFrame()
        return df
    except Exception as e:
        return pd.DataFrame()


def simulate_scalp_outcome(df: pd.DataFrame, signal: dict, bar_idx: int) -> dict:
    """
    Simulate scalp outcome using subsequent 15-min bars.
    Checks up to 4 bars forward (1 hour max hold).
    """
    entry = signal["price"]
    target = signal["target"]
    stop = signal["stop_loss"]
    is_buy = signal["signal"] == "BUY"
    max_bars = 4  # 4 x 15min = 1 hour max hold

    for offset in range(1, max_bars + 1):
        if bar_idx + offset >= len(df):
            break

        bar = df.iloc[bar_idx + offset]

        if is_buy:
            # Check stop first (conservative)
            if bar["Low"] <= stop:
                pnl = ((stop - entry) / entry) * 100
                return {"result": "LOSS" if pnl < 0 else "WIN", "pnl_pct": round(pnl, 3),
                        "exit_price": stop, "hit_target": False, "hit_stop": True,
                        "reason": "Hit stop", "bars_held": offset}
            if bar["High"] >= target:
                pnl = ((target - entry) / entry) * 100
                return {"result": "WIN" if pnl > 0 else "LOSS", "pnl_pct": round(pnl, 3),
                        "exit_price": target, "hit_target": True, "hit_stop": False,
                        "reason": "Hit target", "bars_held": offset}
        else:  # SELL
            if bar["High"] >= stop:
                pnl = ((entry - stop) / entry) * 100
                return {"result": "LOSS" if pnl < 0 else "WIN", "pnl_pct": round(pnl, 3),
                        "exit_price": stop, "hit_target": False, "hit_stop": True,
                        "reason": "Hit stop", "bars_held": offset}
            if bar["Low"] <= target:
                pnl = ((entry - target) / entry) * 100
                return {"result": "WIN" if pnl > 0 else "LOSS", "pnl_pct": round(pnl, 3),
                        "exit_price": target, "hit_target": True, "hit_stop": False,
                        "reason": "Hit target", "bars_held": offset}

    # Time exit at last available bar's close
    last_offset = min(max_bars, len(df) - bar_idx - 1)
    if last_offset <= 0:
        return {"result": None}

    exit_price = df.iloc[bar_idx + last_offset]["Close"]
    if is_buy:
        pnl = ((exit_price - entry) / entry) * 100
    else:
        pnl = ((entry - exit_price) / entry) * 100

    return {
        "result": "WIN" if pnl > 0 else "LOSS",
        "pnl_pct": round(pnl, 3),
        "exit_price": round(exit_price, 4),
        "hit_target": False,
        "hit_stop": False,
        "reason": f"Time exit ({pnl:+.2f}%)",
        "bars_held": last_offset,
    }


def run_crypto_backtest(tickers: List[str] = None, days: int = 30,
                         apply_filters: bool = True) -> Dict:
    """
    Backtest crypto scalp strategies on 15-min data.
    Walks through each session (every 3 hours), generates signals, simulates outcomes.
    """
    if tickers is None:
        tickers = SCALP_WATCHLIST

    # Load filters
    disabled_strategies = []
    avoid_tickers = []
    if apply_filters:
        tuning = load_crypto_tuning()
        disabled_strategies = tuning.get("disabled_strategies", [])
        avoid_tickers = tuning.get("avoid_tickers", [])
        tickers = [t for t in tickers if t not in avoid_tickers]
        if disabled_strategies:
            print(f"  🧠 Disabled strategies: {disabled_strategies}")
        if avoid_tickers:
            print(f"  🧠 Avoided tickers: {avoid_tickers}")

    print(f"\n{'='*60}")
    print(f"  ⚡ CRYPTO BACKTEST ENGINE")
    print(f"  Tickers: {len(tickers)} | Period: {days} days")
    print(f"  Timeframe: 15-min candles | Max hold: 1 hour")
    print(f"  Filters: {'ON' if apply_filters else 'OFF'}")
    print(f"{'='*60}\n")

    # Step 1: Fetch all data
    ticker_data = {}
    for ticker in tickers:
        print(f"  [{ticker}] ", end="")
        df = fetch_crypto_data(ticker, days)
        if df.empty:
            print("no data")
            continue
        df = compute_scalp_indicators(df)
        if len(df) < 50:
            print("insufficient data")
            continue
        ticker_data[ticker] = df
        print(f"✓ ({len(df)} bars)")

    if not ticker_data:
        print("\n  ❌ No data available for backtesting.")
        return {}

    # Step 2: Walk through sessions (every ~12 bars = 3 hours)
    # Group bars by session windows
    all_trades = []
    session_interval = 12  # 12 x 15min = 3 hours between scans
    total_sessions = 0

    # Use the ticker with most data as reference for session timing
    ref_ticker = max(ticker_data, key=lambda t: len(ticker_data[t]))
    ref_df = ticker_data[ref_ticker]
    n_bars = len(ref_df)

    print(f"\n  Simulating sessions every {session_interval} bars (3hr)...")
    print(f"  Reference: {ref_ticker} with {n_bars} bars\n")

    for session_start in range(30, n_bars - 4, session_interval):
        total_sessions += 1
        session_signals = []

        for ticker, df in ticker_data.items():
            # Find closest bar index to this session time
            if session_start >= len(df):
                continue

            # Use bars up to session_start for analysis
            df_slice = df.iloc[:session_start + 1].copy()
            if len(df_slice) < 25:
                continue

            signal = analyze_scalp(df_slice, ticker)
            if signal:
                if apply_filters and any(s in signal.get("strategy", "")
                                          for s in disabled_strategies):
                    continue
                session_signals.append((signal, session_start, ticker, df))

        # Sort by score and take top N
        session_signals.sort(key=lambda x: x[0].get("score", 0), reverse=True)
        session_signals = session_signals[:MAX_SIGNALS_PER_SESSION]

        for signal, idx, ticker, df in session_signals:
            outcome = simulate_scalp_outcome(df, signal, idx)
            if outcome.get("result"):
                trade = {
                    "date": df.index[idx].strftime("%Y-%m-%d %H:%M"),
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
                    "bars_held": outcome.get("bars_held", 0),
                    "rsi": signal.get("rsi"),
                    "rr": signal.get("risk_reward"),
                    "score": signal.get("score"),
                }
                all_trades.append(trade)

    total_trades = len(all_trades)
    print(f"  Total: {total_trades} trades over {total_sessions} sessions "
          f"(avg {total_trades/max(total_sessions,1):.2f}/session)")

    results = analyze_crypto_results(all_trades)

    # Auto-tune if we have enough data
    if apply_filters and total_trades >= 10:
        auto_tune_crypto(all_trades)

    return results


def analyze_crypto_results(trades: List[Dict]) -> Dict:
    """Analyze and print crypto backtest results."""
    if not trades:
        print("\n  No trades generated.")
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

    # Sharpe
    if df["pnl_pct"].std() > 0:
        # Crypto trades ~24/7, annualize differently
        trades_per_day = total / max((df["date"].nunique() if "date" in df else 1), 1)
        sharpe = (df["pnl_pct"].mean() / df["pnl_pct"].std()) * np.sqrt(365 * trades_per_day)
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
        sdf = df[df["strategy"] == strat]
        sw = sdf[sdf["result"] == "WIN"]
        sl = sdf[sdf["result"] == "LOSS"]
        s_total = len(sdf)
        gross_w = sw["pnl_pct"].sum() if len(sw) > 0 else 0
        gross_l = abs(sl["pnl_pct"].sum()) if len(sl) > 0 else 0.001
        strat_stats[strat] = {
            "trades": s_total,
            "win_rate": round(len(sw) / s_total * 100, 1) if s_total > 0 else 0,
            "avg_pnl": round(sdf["pnl_pct"].mean(), 3),
            "profit_factor": round(gross_w / gross_l, 2) if gross_l > 0 else float('inf'),
            "total_pnl": round(sdf["pnl_pct"].sum(), 2),
        }

    # Ticker breakdown
    ticker_pnl = df.groupby("ticker")["pnl_pct"].agg(["sum", "count", "mean"]).round(3)
    ticker_pnl.columns = ["total_pnl", "trades", "avg_pnl"]
    ticker_pnl = ticker_pnl.sort_values("total_pnl", ascending=False)

    # Avg bars held
    avg_bars = df["bars_held"].mean() if "bars_held" in df else 0

    # Print report
    report = f"""
{'═'*60}
⚡ CRYPTO BACKTEST RESULTS
{'═'*60}

📈 OVERALL PERFORMANCE:
  Total Trades:     {total}
  Win Rate:         {win_rate:.1f}% ({win_count}W / {loss_count}L)
  Avg Win:          +{avg_win:.3f}%
  Avg Loss:         {avg_loss:.3f}%
  Profit Factor:    {profit_factor:.2f}
  Expectancy:       {expectancy:+.3f}% per trade
  Total Return:     {total_return:+.2f}%
  Sharpe Ratio:     {sharpe:.2f}
  Max Drawdown:     {max_drawdown:.2f}%
  Avg Hold Time:    {avg_bars:.1f} bars ({avg_bars*15:.0f} min)

{'─'*60}
📋 STRATEGY BREAKDOWN:
"""
    for strat, data in sorted(strat_stats.items(), key=lambda x: x[1]["profit_factor"], reverse=True):
        status = "✅" if data["profit_factor"] >= 1.3 else "⚠️" if data["profit_factor"] >= 0.9 else "❌"
        report += f"  {status} {strat}\n"
        report += f"     WR: {data['win_rate']}% | Trades: {data['trades']} | PF: {data['profit_factor']} | Total: {data['total_pnl']:+.2f}%\n"

    report += f"""
{'─'*60}
🏆 TOP 5 TICKERS:
"""
    for ticker, row in ticker_pnl.head(5).iterrows():
        report += f"  🟢 {ticker}: {row['total_pnl']:+.3f}% ({int(row['trades'])} trades)\n"

    report += f"""
💀 BOTTOM 5 TICKERS:
"""
    for ticker, row in ticker_pnl.tail(5).iterrows():
        report += f"  🔴 {ticker}: {row['total_pnl']:+.3f}% ({int(row['trades'])} trades)\n"

    # Exit analysis
    target_hits = df["hit_target"].sum()
    stop_hits = df["hit_stop"].sum()
    time_exits = total - target_hits - stop_hits
    report += f"""
{'─'*60}
🎯 EXIT ANALYSIS:
  Target Hit:  {target_hits} ({target_hits/total*100:.0f}%)
  Stop Hit:    {stop_hits} ({stop_hits/total*100:.0f}%)
  Time Exit:   {time_exits} ({time_exits/total*100:.0f}%)

{'─'*60}
💰 300% TARGET PROJECTION:
  Expectancy per trade:  {expectancy:+.3f}%
  With 3x leverage:      {expectancy*3:+.3f}%
  Trades/day (est):      {total / max(days_from_trades(df), 1):.1f}
  Daily return (est):    {expectancy * total / max(days_from_trades(df), 1):+.2f}%
  Monthly return (est):  {expectancy * total / max(days_from_trades(df), 1) * 30:+.1f}%
  With 3x leverage:      {expectancy * 3 * total / max(days_from_trades(df), 1) * 30:+.1f}%

{'═'*60}
"""
    print(report)

    # Save backtest data to files
    try:
        timestamp = datetime.now().strftime("%Y-%m-%d_%H%M")
        os.makedirs("signals", exist_ok=True)

        # Save all trades (detailed)
        trades_file = os.path.join("signals", "crypto_backtest_trades.json")
        df.to_json(trades_file, orient="records", indent=2)
        print(f"  [✓] Trade data saved to {trades_file} ({len(df)} trades)")

        # Append summary to backtest history log
        history_file = os.path.join("signals", "crypto_backtest_history.json")
        history = []
        if os.path.exists(history_file):
            with open(history_file, "r") as f:
                history = json.load(f)
        history.append({
            "timestamp": timestamp,
            "days": days_from_trades(df),
            "tickers": len(df["ticker"].unique()),
            "total_trades": total,
            "win_rate": round(win_rate, 1),
            "profit_factor": round(profit_factor, 2),
            "expectancy": round(expectancy, 3),
            "total_return": round(total_return, 2),
            "sharpe": round(sharpe, 2),
            "max_drawdown": round(max_drawdown, 2),
            "strat_stats": strat_stats,
        })
        with open(history_file, "w") as f:
            json.dump(history, f, indent=2)
        print(f"  [✓] Summary appended to {history_file} (run #{len(history)})")
    except Exception as e:
        print(f"  [!] Save failed: {e}")

    # Send to Telegram
    try:
        tg_report = report[:4000]
        send_telegram(tg_report)
        print("  [✓] Report sent to Telegram")
    except Exception as e:
        print(f"  [!] Telegram failed: {e}")

    return {
        "total_trades": total,
        "win_rate": round(win_rate, 1),
        "profit_factor": round(profit_factor, 2),
        "expectancy": round(expectancy, 3),
        "sharpe": round(sharpe, 2),
        "max_drawdown": round(max_drawdown, 2),
        "total_return": round(total_return, 2),
        "strat_stats": strat_stats,
        "ticker_pnl": ticker_pnl.to_dict(),
    }


def days_from_trades(df: pd.DataFrame) -> int:
    """Estimate number of calendar days from trade dates."""
    if "date" not in df.columns or len(df) == 0:
        return 1
    dates = pd.to_datetime(df["date"])
    return max((dates.max() - dates.min()).days, 1)


def auto_tune_crypto(trades: List[Dict]):
    """Auto-tune crypto strategies based on backtest results."""
    df = pd.DataFrame(trades)
    tuning = load_crypto_tuning()

    disabled = tuning.get("disabled_strategies", [])
    avoid = tuning.get("avoid_tickers", [])
    changes = []

    # Disable strategies with PF < 0.7 and 5+ trades
    for strat in df["strategy"].unique():
        sdf = df[df["strategy"] == strat]
        if len(sdf) < 5:
            continue
        sw = sdf[sdf["result"] == "WIN"]
        sl = sdf[sdf["result"] == "LOSS"]
        gross_w = sw["pnl_pct"].sum() if len(sw) > 0 else 0
        gross_l = abs(sl["pnl_pct"].sum()) if len(sl) > 0 else 0.001
        pf = gross_w / gross_l if gross_l > 0 else 999
        wr = len(sw) / len(sdf) * 100

        if pf < 0.7 and strat not in disabled:
            disabled.append(strat)
            changes.append(f"❌ Disabled {strat} (PF={pf:.2f}, WR={wr:.0f}%)")
        elif pf >= 1.5 and strat in disabled:
            disabled.remove(strat)
            changes.append(f"✅ Re-enabled {strat} (PF={pf:.2f})")

    # Blacklist tickers with consistently negative P&L (5+ trades)
    for ticker in df["ticker"].unique():
        tdf = df[df["ticker"] == ticker]
        if len(tdf) < 5:
            continue
        wr = len(tdf[tdf["result"] == "WIN"]) / len(tdf) * 100
        if wr < 25 and ticker not in avoid:
            avoid.append(ticker)
            changes.append(f"🚫 Blacklisted {ticker} (WR={wr:.0f}% over {len(tdf)} trades)")

    tuning["disabled_strategies"] = disabled
    tuning["avoid_tickers"] = avoid
    save_crypto_tuning(tuning)

    if changes:
        print(f"\n{'─'*60}")
        print("🧠 AUTO-TUNING CHANGES:")
        for c in changes:
            print(f"  {c}")
        print(f"  Saved to {TUNING_FILE}")
    else:
        print("\n  🧠 No tuning changes needed.")


# ─── CLI ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    days = 30
    tickers = None
    raw = False

    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--days" and i + 1 < len(args):
            days = int(args[i + 1])
            i += 2
        elif args[i] == "--ticker" and i + 1 < len(args):
            tickers = [args[i + 1]]
            i += 2
        elif args[i] == "--raw":
            raw = True
            i += 1
        else:
            i += 1

    run_crypto_backtest(tickers=tickers, days=days, apply_filters=not raw)
