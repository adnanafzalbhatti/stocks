"""
Daily Report & Auto-Improvement Engine
Runs at 10 PM daily. Evaluates all signals, sends report, auto-tunes model.
Target: 90% accuracy by Day 15.
"""

import json
import os
from datetime import datetime, timedelta
from tracker import (
    load_history, save_history, evaluate_signals,
    calculate_stats, generate_learnings, get_strategy_adjustments
)
from notifications import send_telegram

TUNING_FILE = os.path.join(os.path.dirname(__file__), "signals", "auto_tuning.json")
REPORT_START_DATE = "2025-05-10"  # Day 1 of 15-day monitoring


def load_tuning():
    if os.path.exists(TUNING_FILE):
        with open(TUNING_FILE, "r") as f:
            return json.load(f)
    return {
        "start_date": REPORT_START_DATE,
        "daily_reports": [],
        "parameter_history": [],
        "current_adjustments": {
            "scalp_atr_multiplier": 0.35,
            "stop_multiplier": 1.0,
            "target_multiplier": 1.0,
            "min_score": 2,
            "disabled_strategies": [],
            "avoid_tickers": [],
            "favor_direction": None,
        }
    }


def save_tuning(data):
    os.makedirs(os.path.dirname(TUNING_FILE), exist_ok=True)
    with open(TUNING_FILE, "w") as f:
        json.dump(data, f, indent=2, default=str)


def get_day_number():
    """Get current day number in the 15-day monitoring period."""
    start = datetime.strptime(REPORT_START_DATE, "%Y-%m-%d")
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    delta = (today - start).days + 1
    return max(1, min(delta, 15))


def get_todays_trades(history):
    """Get all trades from today."""
    today = datetime.now().strftime("%Y-%m-%d")
    return [t for t in history["trades"] if t["date"] == today]


def get_all_resolved(history):
    """Get all resolved trades."""
    return [t for t in history["trades"] if t["result"] is not None]


def auto_improve(history, tuning):
    """
    Auto-tune parameters based on accumulated results.
    This is the self-learning engine.
    """
    resolved = get_all_resolved(history)
    if len(resolved) < 3:
        return [], "Not enough data to auto-improve yet."

    stats = calculate_stats(resolved)
    adjustments = tuning["current_adjustments"]
    changes = []

    win_rate = stats.get("win_rate", 0)
    strat_breakdown = stats.get("strategy_breakdown", {})
    ticker_breakdown = stats.get("ticker_breakdown", {})

    # 1. Disable strategies with <40% win rate (3+ trades)
    for strat, data in strat_breakdown.items():
        if data["trades"] >= 3 and data["win_rate"] < 40:
            if strat not in adjustments["disabled_strategies"]:
                adjustments["disabled_strategies"].append(strat)
                changes.append(f"❌ Disabled '{strat}' ({data['win_rate']}% WR, {data['trades']} trades)")

    # 2. Re-enable strategies that were disabled but now have new good data
    for strat in list(adjustments["disabled_strategies"]):
        if strat in strat_breakdown:
            # Check last 5 trades only
            recent = [t for t in resolved if t.get("strategy") == strat][-5:]
            if len(recent) >= 3:
                recent_wr = sum(1 for t in recent if t["result"] == "WIN") / len(recent) * 100
                if recent_wr >= 60:
                    adjustments["disabled_strategies"].remove(strat)
                    changes.append(f"✅ Re-enabled '{strat}' (recent WR: {recent_wr:.0f}%)")

    # 3. Avoid consistently losing tickers
    for tk, data in ticker_breakdown.items():
        total = data["wins"] + data["losses"]
        if total >= 3 and data["wins"] / total < 0.25:
            if tk not in adjustments["avoid_tickers"]:
                adjustments["avoid_tickers"].append(tk)
                changes.append(f"🚫 Blacklisted {tk} ({data['wins']}/{total} wins)")

    # 4. Adjust target sizing based on hit rates
    target_hit = sum(1 for t in resolved if t.get("hit_target"))
    stop_hit = sum(1 for t in resolved if t.get("hit_stop"))
    time_exit = sum(1 for t in resolved if not t.get("hit_target") and not t.get("hit_stop") and t["result"] is not None)

    if len(resolved) >= 5:
        target_hit_rate = target_hit / len(resolved) * 100

        # If targets rarely hit, make them tighter
        if target_hit_rate < 40 and adjustments["target_multiplier"] > 0.6:
            adjustments["target_multiplier"] = round(adjustments["target_multiplier"] - 0.1, 2)
            changes.append(f"📉 Tightened targets to {adjustments['target_multiplier']}x ATR (hit rate: {target_hit_rate:.0f}%)")

        # If targets always hit, widen them for more profit
        if target_hit_rate > 75 and adjustments["target_multiplier"] < 1.5:
            adjustments["target_multiplier"] = round(adjustments["target_multiplier"] + 0.1, 2)
            changes.append(f"📈 Widened targets to {adjustments['target_multiplier']}x ATR (hit rate: {target_hit_rate:.0f}%)")

    # 5. Adjust stops based on stop-hit rate
    if stop_hit > 0 and len(resolved) >= 5:
        stop_rate = stop_hit / len(resolved) * 100
        # Check if stops went favorable first (too tight)
        favorable_stops = sum(1 for t in resolved if t.get("hit_stop") and "too tight" in (t.get("outcome_reason") or ""))
        if favorable_stops > stop_hit * 0.4 and adjustments["stop_multiplier"] < 1.8:
            adjustments["stop_multiplier"] = round(adjustments["stop_multiplier"] + 0.2, 2)
            changes.append(f"🛡️ Widened stops to {adjustments['stop_multiplier']}x ATR (too tight: {favorable_stops}/{stop_hit})")

    # 6. Direction bias
    buys = [t for t in resolved if t["signal"] == "BUY"]
    sells = [t for t in resolved if t["signal"] == "SELL"]
    if len(buys) >= 3 and len(sells) >= 3:
        buy_wr = sum(1 for t in buys if t["result"] == "WIN") / len(buys) * 100
        sell_wr = sum(1 for t in sells if t["result"] == "WIN") / len(sells) * 100
        if buy_wr > sell_wr + 20:
            adjustments["favor_direction"] = "BUY"
            if "favor_direction" not in str(changes):
                changes.append(f"📊 Favoring BUY signals ({buy_wr:.0f}% vs {sell_wr:.0f}%)")
        elif sell_wr > buy_wr + 20:
            adjustments["favor_direction"] = "SELL"
            if "favor_direction" not in str(changes):
                changes.append(f"📊 Favoring SELL signals ({sell_wr:.0f}% vs {buy_wr:.0f}%)")
        else:
            adjustments["favor_direction"] = None

    # 7. Raise min score if too many losing signals
    if win_rate < 50 and adjustments["min_score"] < 4:
        adjustments["min_score"] += 0.5
        changes.append(f"🎯 Raised min signal score to {adjustments['min_score']} (WR: {win_rate}%)")

    # 8. Lower min score if too few signals and good WR
    if win_rate > 70 and adjustments["min_score"] > 1.5:
        adjustments["min_score"] = round(adjustments["min_score"] - 0.5, 1)
        changes.append(f"🎯 Lowered min signal score to {adjustments['min_score']} (WR: {win_rate}%)")

    tuning["current_adjustments"] = adjustments

    # Record parameter snapshot
    tuning["parameter_history"].append({
        "date": datetime.now().strftime("%Y-%m-%d"),
        "day": get_day_number(),
        "win_rate": win_rate,
        "adjustments": dict(adjustments),
        "changes": changes,
    })

    summary = "\n".join(changes) if changes else "No adjustments needed — parameters look good."
    return changes, summary


def build_daily_report():
    """Build and send the daily 10 PM report."""
    print(f"\n{'='*60}")
    print(f"  📊 Daily Report - {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'='*60}")

    # Step 1: Evaluate any pending signals first
    print("\n[1/4] Evaluating pending signals...")
    evaluate_signals()

    # Step 2: Load data
    history = load_history()
    tuning = load_tuning()

    day_num = get_day_number()
    today_trades = get_todays_trades(history)
    all_resolved = get_all_resolved(history)
    all_stats = calculate_stats(all_resolved) if all_resolved else {}

    # Today's stats
    today_resolved = [t for t in today_trades if t["result"] is not None]
    today_wins = [t for t in today_resolved if t["result"] == "WIN"]
    today_losses = [t for t in today_resolved if t["result"] == "LOSS"]
    today_wr = round(len(today_wins) / len(today_resolved) * 100, 1) if today_resolved else 0

    # Step 3: Auto-improve
    print("\n[2/4] Running auto-improvement engine...")
    changes, improvement_summary = auto_improve(history, tuning)

    # Step 4: Generate learnings
    print("\n[3/4] Generating learnings...")
    learnings = generate_learnings(all_resolved) if len(all_resolved) >= 5 else ["Collecting more data..."]

    # Save updated history with learnings
    history["stats"] = all_stats
    history["learnings"] = learnings
    save_history(history)

    # Step 5: Build report
    print("\n[4/4] Building report...")

    overall_wr = all_stats.get("win_rate", 0)
    total_trades = all_stats.get("total_trades", 0)
    avg_win = all_stats.get("avg_win_pct", 0)
    avg_loss = all_stats.get("avg_loss_pct", 0)
    expectancy = all_stats.get("expectancy", 0)
    days_left = max(0, 15 - day_num)

    # Profit Factor calculation
    wins_total_pnl = sum(t.get("pnl_percent", 0) for t in all_resolved if t["result"] == "WIN")
    losses_total_pnl = abs(sum(t.get("pnl_percent", 0) for t in all_resolved if t["result"] == "LOSS"))
    profit_factor = round(wins_total_pnl / losses_total_pnl, 2) if losses_total_pnl > 0 else float('inf')

    # Target: Profit Factor > 2.0 (industry standard for good strategy)
    target_pf = 2.0

    # Progress bar based on profit factor
    progress = min(profit_factor / target_pf * 100, 100)
    bar_len = 20
    filled = int(bar_len * progress / 100)
    bar = "█" * filled + "░" * (bar_len - filled)

    report = f"""
{'═' * 45}
📊 DAILY REPORT — Day {day_num}/15
{datetime.now().strftime('%Y-%m-%d %H:%M')}
{'═' * 45}

📅 TODAY'S RESULTS:
  Signals: {len(today_resolved)} evaluated
  Wins: {len(today_wins)} | Losses: {len(today_losses)}
  Win Rate: {today_wr}%
"""

    # Today's trade details
    for t in today_resolved:
        emoji = "✅" if t["result"] == "WIN" else "❌"
        pnl = t.get("pnl_percent", 0)
        report += f"  {emoji} {t['ticker']} ({t.get('strategy','?')}) → {pnl:+.1f}%\n"

    report += f"""
{'─' * 45}
📈 CUMULATIVE (All {total_trades} trades):
  Win Rate:      {overall_wr}% ({all_stats.get('wins',0)}W / {all_stats.get('losses',0)}L)
  Avg Win:       +{avg_win}%
  Avg Loss:      {avg_loss}%
  Profit Factor: {profit_factor} (gross wins / gross losses)
  Expectancy:    {expectancy}% per trade

🎯 TARGET: Profit Factor ≥ {target_pf}
  [{bar}] PF {profit_factor} / {target_pf}
  Win Rate: {overall_wr}%
  Days remaining: {days_left}
"""

    if profit_factor >= target_pf:
        report += "  ✅ TARGET REACHED! Strategy is profitable. Ready for live trading.\n"
    elif days_left == 0:
        report += f"  ⚠️ Day 15 reached. PF: {profit_factor} | WR: {overall_wr}%\n"
    else:
        report += f"  Focus: Profit Factor (wins > losses in $), not just win rate\n"

    # Strategy breakdown
    strat_breakdown = all_stats.get("strategy_breakdown", {})
    if strat_breakdown:
        report += f"""
{'─' * 45}
📋 STRATEGY BREAKDOWN:
"""
        for strat, data in sorted(strat_breakdown.items(), key=lambda x: x[1]["win_rate"], reverse=True):
            status = "✅" if data["win_rate"] >= 60 else "⚠️" if data["win_rate"] >= 40 else "❌"
            disabled = " [DISABLED]" if strat in tuning["current_adjustments"].get("disabled_strategies", []) else ""
            report += f"  {status} {strat}: {data['win_rate']}% ({data['trades']} trades){disabled}\n"

    # Auto-improvement changes
    report += f"""
{'─' * 45}
🧠 AUTO-IMPROVEMENTS:
"""
    if changes:
        for c in changes:
            report += f"  {c}\n"
    else:
        report += "  No changes — current parameters performing well.\n"

    # Current parameters
    adj = tuning["current_adjustments"]
    report += f"""
{'─' * 45}
⚙️ CURRENT PARAMETERS:
  Target: {adj['target_multiplier']}x ATR
  Stop: {adj['stop_multiplier']}x ATR
  Min Score: {adj['min_score']}
  Disabled: {', '.join(adj['disabled_strategies']) or 'None'}
  Avoided Tickers: {', '.join(adj['avoid_tickers']) or 'None'}
  Direction Bias: {adj['favor_direction'] or 'None'}
"""

    # Learnings
    if learnings and learnings[0] != "Collecting more data...":
        report += f"""
{'─' * 45}
💡 LEARNINGS:
"""
        for l in learnings:
            report += f"  • {l}\n"

    report += f"\n{'═' * 45}\n"

    # Save daily report snapshot
    tuning["daily_reports"].append({
        "date": datetime.now().strftime("%Y-%m-%d"),
        "day": day_num,
        "today_trades": len(today_resolved),
        "today_wr": today_wr,
        "cumulative_wr": overall_wr,
        "total_trades": total_trades,
        "changes_made": len(changes),
    })
    save_tuning(tuning)

    # Send to Telegram
    print(report)
    send_telegram(report)
    print("\n  ✅ Daily report sent to Telegram.")

    return report


def get_active_adjustments():
    """
    Called by agent.py/indicators.py to get current auto-tuned parameters.
    Use this instead of hardcoded values.
    """
    tuning = load_tuning()
    return tuning["current_adjustments"]


if __name__ == "__main__":
    build_daily_report()
