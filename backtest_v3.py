"""
Backtest v3: Test relaxed filters against ALL historical trades.
Simulates what the new v3 filters would have done differently.
"""
import json
import re
import math
from collections import defaultdict

with open("signals/trade_history.json") as f:
    data = json.load(f)

trades = data["trades"]
resolved = [t for t in trades if t.get("result") in ("WIN", "LOSS")]

def v3_filter(trade):
    """Apply v3 filter logic. Returns (would_take, reason)."""
    strategy = trade.get("strategy", "")
    rsi = trade.get("rsi_at_entry") or 50
    reasons = trade.get("reasons", [])
    signal = trade.get("signal", "")
    
    # Parse info from reasons
    vol_mult, gap_pct, dist_from_ema = 1.0, 0, 0
    market = "neutral"
    for r in reasons:
        m = re.search(r'(\d+\.?\d*)x', r.lower())
        if m and "volume" in r.lower():
            vol_mult = float(m.group(1))
        if "gap" in r.lower():
            m = re.search(r'(\d+\.?\d*)%', r)
            if m: gap_pct = float(m.group(1))
        if "above ema20" in r.lower() or "below ema20" in r.lower():
            m = re.search(r'(\d+\.?\d*)%', r)
            if m: dist_from_ema = float(m.group(1))
        if "bullish" in r.lower(): market = "bullish"
        if "bearish" in r.lower(): market = "bearish"
    
    # v3 FADE (Overextended) — SELL in bull market blocked unless RSI>85 + dist>10% + vol<1.0
    if "FADE (Overextended)" in strategy and signal == "SELL":
        if market == "bullish":
            if rsi > 85 and dist_from_ema > 10 and vol_mult < 1.0:
                return True, "KEPT: Extreme overextension in bull"
            else:
                return False, f"BLOCKED: RSI {rsi}<85 or dist {dist_from_ema}<10% in bull market"
        elif market == "neutral":
            if rsi > 70:
                return True, "KEPT: Overbought in neutral market"
            return False, f"BLOCKED: RSI {rsi}<70 in neutral market"
        return True, "KEPT: Bearish market fade"
    
    # v3 EMA PULLBACK — still requires ADX (same as v2)
    if "EMA PULLBACK" in strategy:
        return False, "BLOCKED: ADX filter (same as v2)"
    
    # v3 VOLUME BREAKOUT — same as v2
    if "VOLUME BREAKOUT" in strategy or "VOLUME BREAKDOWN" in strategy:
        if vol_mult < 1.5:
            return False, f"BLOCKED: Volume {vol_mult}x < 1.5x"
        return True, f"KEPT: Volume {vol_mult}x OK"
    
    # v3 OPENING RANGE — same as v2
    if "OPENING RANGE" in strategy:
        if gap_pct < 2.0:
            return False, f"BLOCKED: Gap {gap_pct}% < 2.0%"
        return True, "KEPT: Gap OK"
    
    # Everything else kept
    return True, "KEPT"


print("=" * 65)
print("  BACKTEST v3: Relaxed Filters")
print("=" * 65)

old_wins, old_losses = 0, 0
new_wins, new_losses = 0, 0
blocked = []
kept = []

for t in resolved:
    result = t["result"]
    would_take, reason = v3_filter(t)
    
    if result == "WIN": old_wins += 1
    else: old_losses += 1
    
    if would_take:
        kept.append(t)
        if result == "WIN": new_wins += 1
        else: new_losses += 1
    else:
        blocked.append((t, reason))

old_total = old_wins + old_losses
new_total = new_wins + new_losses
old_wr = old_wins / old_total * 100 if old_total else 0
new_wr = new_wins / new_total * 100 if new_total else 0

old_pnl = sum(float(t.get("pnl_percent", 0) or 0) for t in resolved)
new_pnl = sum(float(t.get("pnl_percent", 0) or 0) for t in kept)

# SQN
pnls = [float(t.get("pnl_percent", 0) or 0) for t in kept]
if len(pnls) > 1:
    mean_p = sum(pnls) / len(pnls)
    std_p = (sum((p - mean_p)**2 for p in pnls) / (len(pnls) - 1)) ** 0.5
    sqn = (math.sqrt(len(pnls)) * mean_p / std_p) if std_p > 0 else 0
else:
    sqn = 0

print(f"\n  {'Metric':<25} {'OLD (actual)':>14} {'NEW (v3)':>14} {'Change':>12}")
print(f"  {'-'*65}")
print(f"  {'Trades':<25} {old_total:>14} {new_total:>14} {new_total-old_total:>+12}")
print(f"  {'Wins':<25} {old_wins:>14} {new_wins:>14} {new_wins-old_wins:>+12}")
print(f"  {'Losses':<25} {old_losses:>14} {new_losses:>14} {new_losses-old_losses:>+12}")
print(f"  {'Win Rate':<25} {old_wr:>13.1f}% {new_wr:>13.1f}% {new_wr-old_wr:>+11.1f}%")
print(f"  {'Total PnL':<25} {old_pnl:>+13.2f}% {new_pnl:>+13.2f}%")
print(f"  {'Avg PnL/Trade':<25} {old_pnl/old_total:>+13.2f}% {new_pnl/new_total if new_total else 0:>+13.2f}%")
print(f"  {'SQN':<25} {'':>14} {sqn:>13.2f}")

print(f"\n  BLOCKED ({len(blocked)} trades):")
for t, reason in blocked:
    pnl = float(t.get("pnl_percent", 0) or 0)
    emoji = "✅" if t["result"] == "WIN" else "❌"
    print(f"    {emoji} {t['date']} {t['ticker']:<6} {t['strategy']:<30} PnL:{pnl:>+6.2f}%  {reason}")

blocked_losses = sum(1 for t, _ in blocked if t["result"] == "LOSS")
blocked_wins = sum(1 for t, _ in blocked if t["result"] == "WIN")
blocked_loss_pnl = sum(float(t.get("pnl_percent", 0) or 0) for t, _ in blocked if t["result"] == "LOSS")

print(f"\n  BLOCKED SUMMARY: {blocked_losses} losses ({blocked_loss_pnl:+.2f}%) + {blocked_wins} wins saved")
print(f"  NET BENEFIT: {abs(blocked_loss_pnl) - sum(float(t.get('pnl_percent', 0) or 0) for t, _ in blocked if t['result'] == 'WIN'):+.2f}% saved by filtering")
