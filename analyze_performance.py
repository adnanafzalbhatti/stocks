"""
Full signal analysis: May 27 - July 10, 2026
Compare pre-improvement (before May 26) vs post-improvement performance.
"""
import json
import math
from collections import defaultdict

with open("signals/trade_history.json") as f:
    data = json.load(f)

trades = data["trades"]

# Split into pre and post improvement
pre = [t for t in trades if t["date"] < "2026-05-27"]
post = [t for t in trades if t["date"] >= "2026-05-27"]

def analyze(trade_list, label):
    resolved = [t for t in trade_list if t.get("result") in ("WIN", "LOSS")]
    pending = [t for t in trade_list if t.get("result") not in ("WIN", "LOSS")]
    wins = [t for t in resolved if t["result"] == "WIN"]
    losses = [t for t in resolved if t["result"] == "LOSS"]
    
    print(f"\n{'='*65}")
    print(f"  {label}")
    print(f"{'='*65}")
    print(f"  Total signals: {len(trade_list)}  |  Resolved: {len(resolved)}  |  Pending: {len(pending)}")
    
    if not resolved:
        print("  No resolved trades to analyze.")
        return
    
    wr = len(wins) / len(resolved) * 100
    pnls = [float(t.get("pnl_percent", 0) or 0) for t in resolved]
    total_pnl = sum(pnls)
    avg_pnl = total_pnl / len(resolved)
    
    win_pnls = [float(t.get("pnl_percent", 0) or 0) for t in wins]
    loss_pnls = [float(t.get("pnl_percent", 0) or 0) for t in losses]
    avg_win = sum(win_pnls) / len(win_pnls) if win_pnls else 0
    avg_loss = sum(loss_pnls) / len(loss_pnls) if loss_pnls else 0
    
    # SQN
    if len(pnls) > 1:
        mean_p = sum(pnls) / len(pnls)
        std_p = (sum((p - mean_p)**2 for p in pnls) / (len(pnls) - 1)) ** 0.5
        sqn = (math.sqrt(len(pnls)) * mean_p / std_p) if std_p > 0 else 0
    else:
        sqn = 0
    
    print(f"\n  {'Metric':<25} {'Value':>12}")
    print(f"  {'-'*40}")
    print(f"  {'Wins':<25} {len(wins):>12}")
    print(f"  {'Losses':<25} {len(losses):>12}")
    print(f"  {'Win Rate':<25} {wr:>11.1f}%")
    print(f"  {'Total PnL':<25} {total_pnl:>+11.2f}%")
    print(f"  {'Avg PnL/Trade':<25} {avg_pnl:>+11.2f}%")
    print(f"  {'Avg Win':<25} {avg_win:>+11.2f}%")
    print(f"  {'Avg Loss':<25} {avg_loss:>+11.2f}%")
    print(f"  {'SQN':<25} {sqn:>11.2f}")
    
    # By strategy
    print(f"\n  --- By Strategy ---")
    by_strat = defaultdict(list)
    for t in resolved:
        by_strat[t.get("strategy", "Unknown")].append(t)
    
    print(f"  {'Strategy':<35} {'W/L':>7} {'Win%':>6} {'AvgPnL':>8}")
    print(f"  {'-'*60}")
    for strat in sorted(by_strat.keys()):
        st = by_strat[strat]
        w = sum(1 for t in st if t["result"] == "WIN")
        l = sum(1 for t in st if t["result"] == "LOSS")
        tot = w + l
        wr2 = w / tot * 100 if tot else 0
        p = [float(t.get("pnl_percent", 0) or 0) for t in st]
        ap = sum(p) / len(p) if p else 0
        emoji = "✅" if wr2 >= 60 else "⚠️" if wr2 >= 40 else "❌"
        print(f"  {emoji} {strat:<33} {w}/{tot:>3} {wr2:>5.0f}% {ap:>+7.2f}%")
    
    # By date
    print(f"\n  --- Daily Breakdown ---")
    by_date = defaultdict(list)
    for t in resolved:
        by_date[t["date"]].append(t)
    
    print(f"  {'Date':<12} {'Tot':>4} {'Win':>4} {'Loss':>4} {'Win%':>6} {'PnL':>8}")
    print(f"  {'-'*45}")
    for date in sorted(by_date.keys()):
        dt = by_date[date]
        w = sum(1 for t in dt if t["result"] == "WIN")
        l = sum(1 for t in dt if t["result"] == "LOSS")
        tot = w + l
        wr2 = w / tot * 100 if tot else 0
        p = sum(float(t.get("pnl_percent", 0) or 0) for t in dt)
        print(f"  {date:<12} {tot:>4} {w:>4} {l:>4} {wr2:>5.0f}% {p:>+7.2f}%")
    
    # Worst trades (for improvement ideas)
    print(f"\n  --- Worst 5 Trades ---")
    sorted_by_pnl = sorted(resolved, key=lambda t: float(t.get("pnl_percent", 0) or 0))
    for t in sorted_by_pnl[:5]:
        pnl = float(t.get("pnl_percent", 0) or 0)
        print(f"  ❌ {t['date']} {t['ticker']:<6} {t['strategy']:<30} PnL: {pnl:>+6.2f}%  RSI: {t.get('rsi_at_entry', 'N/A')}")
    
    # Best trades
    print(f"\n  --- Best 5 Trades ---")
    for t in sorted_by_pnl[-5:]:
        pnl = float(t.get("pnl_percent", 0) or 0)
        print(f"  ✅ {t['date']} {t['ticker']:<6} {t['strategy']:<30} PnL: {pnl:>+6.2f}%")
    
    return {"wr": wr, "avg_pnl": avg_pnl, "sqn": sqn, "total_pnl": total_pnl, "resolved": len(resolved), "pending": len(pending)}

# Run analysis
print("\n" + "🔥" * 30)
print("  TRADING BOT PERFORMANCE REPORT")
print("  Generated: July 10, 2026")
print("🔥" * 30)

r1 = analyze(pre, "📊 PRE-IMPROVEMENT (Apr 30 - May 26)")
r2 = analyze(post, "📊 POST-IMPROVEMENT (May 27 - Jul 10)")

# Comparison
if r1 and r2:
    print(f"\n\n{'='*65}")
    print(f"  📈 COMPARISON: Before vs After Improvements")
    print(f"{'='*65}")
    print(f"  {'Metric':<25} {'Before':>12} {'After':>12} {'Change':>12}")
    print(f"  {'-'*55}")
    print(f"  {'Resolved Trades':<25} {r1['resolved']:>12} {r2['resolved']:>12} {r2['resolved']-r1['resolved']:>+12}")
    print(f"  {'Win Rate':<25} {r1['wr']:>11.1f}% {r2['wr']:>11.1f}% {r2['wr']-r1['wr']:>+11.1f}%")
    print(f"  {'Avg PnL/Trade':<25} {r1['avg_pnl']:>+11.2f}% {r2['avg_pnl']:>+11.2f}% {r2['avg_pnl']-r1['avg_pnl']:>+11.2f}%")
    print(f"  {'Total PnL':<25} {r1['total_pnl']:>+11.2f}% {r2['total_pnl']:>+11.2f}%")
    print(f"  {'SQN':<25} {r1['sqn']:>11.2f} {r2['sqn']:>11.2f} {r2['sqn']-r1['sqn']:>+11.2f}")
    print(f"  {'Pending':<25} {r1['pending']:>12} {r2['pending']:>12}")

# Overall
print()
analyze(trades, "📊 ALL-TIME (Full History)")
