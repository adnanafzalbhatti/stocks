"""
Crypto Long-Term Growth Agent
Identifies coins with strong accumulation patterns for multi-week/month holds.

Strategies:
1. WEEKLY TREND: Price reclaiming key EMAs on high timeframe
2. ACCUMULATION: Low volatility + rising volume = smart money buying
3. BREAKOUT: Breaking above multi-week resistance with volume
4. DCA SIGNAL: Fundamentally strong coin at deep discount
"""

import yfinance as yf
import pandas as pd
import numpy as np
import ta
from typing import Optional
from datetime import datetime
from crypto_config import (
    LONGTERM_WATCHLIST, LT_RSI_PERIOD, LT_RSI_OVERSOLD, LT_RSI_OVERBOUGHT,
    LT_EMA_SHORT, LT_EMA_MID, LT_EMA_LONG,
    LT_ATR_PERIOD, LT_ATR_STOP, LT_ATR_TARGET,
    LT_INTERVAL, LT_PERIOD,
)
from notifications import send_telegram, save_to_file


def compute_lt_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Compute indicators for long-term analysis."""
    if df.empty or len(df) < 30:
        return df

    df["rsi"] = ta.momentum.RSIIndicator(df["Close"], window=LT_RSI_PERIOD).rsi()

    macd = ta.trend.MACD(df["Close"], window_slow=26, window_fast=12, window_sign=9)
    df["macd"] = macd.macd()
    df["macd_signal"] = macd.macd_signal()
    df["macd_hist"] = macd.macd_diff()

    df["ema_short"] = ta.trend.EMAIndicator(df["Close"], window=LT_EMA_SHORT).ema_indicator()
    df["ema_mid"] = ta.trend.EMAIndicator(df["Close"], window=LT_EMA_MID).ema_indicator()
    if len(df) >= LT_EMA_LONG:
        df["ema_long"] = ta.trend.EMAIndicator(df["Close"], window=LT_EMA_LONG).ema_indicator()
    else:
        df["ema_long"] = pd.NA

    df["atr"] = ta.volatility.AverageTrueRange(
        df["High"], df["Low"], df["Close"], window=LT_ATR_PERIOD
    ).average_true_range()

    df["vol_sma"] = df["Volume"].rolling(window=20).mean()
    df["relative_volume"] = df["Volume"] / df["vol_sma"]

    # Weekly high/low for breakout detection
    df["high_20d"] = df["High"].rolling(window=20).max()
    df["low_20d"] = df["Low"].rolling(window=20).min()
    df["high_50d"] = df["High"].rolling(window=50).max()

    # Distance from all-time high (within our data)
    df["ath"] = df["High"].cummax()
    df["drawdown"] = ((df["Close"] - df["ath"]) / df["ath"]) * 100

    # OBV (On-Balance Volume) for accumulation detection
    df["obv"] = ta.volume.OnBalanceVolumeIndicator(df["Close"], df["Volume"]).on_balance_volume()
    df["obv_sma"] = df["obv"].rolling(window=20).mean()

    return df


def analyze_longterm(df: pd.DataFrame, ticker: str) -> Optional[dict]:
    """
    Long-term crypto analysis. Only BUY signals (accumulation).
    """
    if df.empty or len(df) < 50:
        return None

    df = compute_lt_indicators(df)
    latest = df.iloc[-1]
    prev = df.iloc[-2]

    price = latest["Close"]
    atr = latest["atr"] if pd.notna(latest.get("atr")) else price * 0.03
    rsi = latest["rsi"] if pd.notna(latest.get("rsi")) else 50
    rel_vol = latest["relative_volume"] if pd.notna(latest.get("relative_volume")) else 1.0
    drawdown = latest["drawdown"] if pd.notna(latest.get("drawdown")) else 0

    signal = None

    # ══════════════════════════════════════════════════════════════════
    # STRATEGY 1: TREND RECLAIM (EMA Golden Cross)
    # Price reclaiming EMA50 from below with increasing volume
    # ══════════════════════════════════════════════════════════════════
    if pd.notna(latest.get("ema_mid")) and pd.notna(prev.get("ema_mid")):
        reclaiming_ema50 = prev["Close"] < prev["ema_mid"] and price > latest["ema_mid"]
        above_ema21 = price > latest["ema_short"]

        if reclaiming_ema50 and above_ema21 and rsi > 45 and rsi < 70:
            signal = {
                "ticker": ticker,
                "signal": "BUY",
                "strategy": "TREND RECLAIM (EMA50 Breakout)",
                "price": round(price, 4),
                "stop_loss": round(latest["ema_mid"] - atr * 1.0, 4),
                "target": round(price + atr * LT_ATR_TARGET, 4),
                "hold_time": "2-6 weeks",
                "reasons": [
                    "Price reclaimed EMA50 from below — trend reversal",
                    f"RSI at {rsi:.0f} — momentum building",
                    f"Above EMA21 confirms short-term strength",
                ],
            }

    # ══════════════════════════════════════════════════════════════════
    # STRATEGY 2: ACCUMULATION (OBV Divergence)
    # Price flat/down but OBV rising = smart money accumulating
    # ══════════════════════════════════════════════════════════════════
    if signal is None and pd.notna(latest.get("obv")) and pd.notna(latest.get("obv_sma")):
        obv_rising = latest["obv"] > latest["obv_sma"]
        price_flat_or_down = price < df["Close"].iloc[-10:].max() * 0.98
        good_drawdown = drawdown < -15  # At least 15% off highs

        if obv_rising and price_flat_or_down and good_drawdown and rsi < 50:
            signal = {
                "ticker": ticker,
                "signal": "BUY",
                "strategy": "ACCUMULATION (Smart Money)",
                "price": round(price, 4),
                "stop_loss": round(latest["low_20d"] - atr * 0.5, 4) if pd.notna(latest.get("low_20d")) else round(price - atr * LT_ATR_STOP, 4),
                "target": round(price + atr * LT_ATR_TARGET, 4),
                "hold_time": "4-12 weeks",
                "reasons": [
                    f"OBV rising while price flat — accumulation phase",
                    f"{drawdown:.0f}% off highs — discounted entry",
                    f"RSI at {rsi:.0f} — not overbought, room to grow",
                ],
            }

    # ══════════════════════════════════════════════════════════════════
    # STRATEGY 3: BREAKOUT (New 20-Day High + Volume)
    # Breaking multi-week resistance with conviction
    # ══════════════════════════════════════════════════════════════════
    if signal is None and pd.notna(latest.get("high_20d")):
        new_20d_high = price >= latest["high_20d"] * 0.99
        prev_not_high = prev["Close"] < df["high_20d"].iloc[-2] * 0.98 if pd.notna(df["high_20d"].iloc[-2]) else False
        macd_bullish = pd.notna(latest.get("macd")) and latest["macd"] > latest["macd_signal"]

        if new_20d_high and prev_not_high and rel_vol > 1.5 and macd_bullish:
            signal = {
                "ticker": ticker,
                "signal": "BUY",
                "strategy": "BREAKOUT (20-Day High)",
                "price": round(price, 4),
                "stop_loss": round(price - atr * LT_ATR_STOP, 4),
                "target": round(price + atr * LT_ATR_TARGET, 4),
                "hold_time": "2-4 weeks",
                "reasons": [
                    "New 20-day high — breakout from consolidation",
                    f"Volume {rel_vol:.1f}x confirms breakout",
                    "MACD bullish — momentum supports move",
                ],
            }

    # ══════════════════════════════════════════════════════════════════
    # STRATEGY 4: DEEP VALUE (DCA at Major Discount)
    # Strong coin at massive drawdown with RSI bottoming
    # ══════════════════════════════════════════════════════════════════
    if signal is None and drawdown < -40 and rsi < 35:
        # Check if RSI is starting to turn up (bottoming)
        rsi_turning = pd.notna(prev.get("rsi")) and latest["rsi"] > prev["rsi"]

        if rsi_turning:
            signal = {
                "ticker": ticker,
                "signal": "BUY",
                "strategy": "DEEP VALUE (DCA Opportunity)",
                "price": round(price, 4),
                "stop_loss": round(price - atr * 3.0, 4),  # Wide stop for DCA
                "target": round(price * 1.5, 4),  # 50% upside target
                "hold_time": "3-6 months",
                "reasons": [
                    f"{drawdown:.0f}% off highs — deep discount",
                    f"RSI at {rsi:.0f} and turning up — bottoming",
                    "DCA entry — add more if it dips further",
                ],
            }

    # ─── Finalize ────────────────────────────────────────────────────
    if signal:
        risk = abs(price - signal["stop_loss"])
        reward = abs(signal["target"] - price)
        rr = round(reward / risk, 2) if risk > 0 else 0

        if rr < 2.0:  # Long-term needs at least 2:1
            return None

        signal["risk_reward"] = rr
        signal["rsi"] = round(rsi, 1)
        signal["atr"] = round(atr, 4)
        signal["drawdown"] = round(drawdown, 1)
        signal["score"] = rr

        # ─── LIQUIDATION GUARD (for leveraged positions) ─────────────
        # Calculate max safe leverage based on stop distance
        stop_distance_pct = risk / price * 100
        max_safe_leverage = round(80 / stop_distance_pct, 1) if stop_distance_pct > 0 else 1
        # Cap at 5x for crypto longs (SOL, etc.)
        signal["max_leverage"] = min(max_safe_leverage, 5.0)
        signal["liquidation_warning"] = stop_distance_pct < 10

        # Position sizing: risk max 2% of capital
        signal["risk_pct_per_trade"] = 2.0
        signal["position_size_formula"] = f"qty = (capital * 0.02) / ${risk:.4f}"

        # Trailing stop levels
        signal["trail_breakeven_at"] = round(price + atr * 1.0, 4)  # Move stop to entry after +1 ATR
        signal["trail_atr_mult"] = 2.0  # Then trail at 2x ATR

        signal["reasons"].append(f"⚠️ Max leverage: {signal['max_leverage']}x (stop {stop_distance_pct:.1f}% away)")
        signal["reasons"].append(f"📏 Position size: risk 2% → {signal['position_size_formula']}")

    return signal


def run_longterm_agent():
    """Run the crypto long-term growth agent."""
    print(f"\n{'='*60}")
    print(f"  🌱 Crypto Long-Term Agent - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*60}\n")

    signals = []
    for ticker in LONGTERM_WATCHLIST:
        print(f"  Analyzing {ticker}...", end=" ")
        try:
            stock = yf.Ticker(ticker)
            df = stock.history(period=LT_PERIOD, interval=LT_INTERVAL)
            if df.empty or len(df) < 50:
                print("insufficient data")
                continue
            signal = analyze_longterm(df, ticker)
            if signal:
                signals.append(signal)
                print(f"✓ {signal['strategy']}")
            else:
                print("no setup")
        except Exception as e:
            print(f"error: {e}")

    signals.sort(key=lambda x: x["score"], reverse=True)
    top_signals = signals[:5]

    body = format_longterm_message(top_signals)
    save_to_file(body)
    send_telegram(body)

    print(f"\n  ✅ {len(top_signals)} long-term signal(s) sent.")
    return top_signals


def format_longterm_message(signals):
    """Format long-term signals for Telegram."""
    now = datetime.now().strftime("%Y-%m-%d")
    body = f"""
🌱 CRYPTO LONG-TERM SIGNALS - {now}
{'═' * 40}
⏰ Hold Time: Weeks to Months
"""
    if not signals:
        body += "\nNo long-term setups today. Accumulation takes patience.\n"
        return body

    for i, sig in enumerate(signals, 1):
        body += f"""
{'─' * 40}
🟢 #{i} {sig['ticker']} — {sig['strategy']}
{'─' * 40}
  Entry:      ${sig['price']}
  Stop Loss:  ${sig['stop_loss']}
  Target:     ${sig['target']} ({((sig['target']-sig['price'])/sig['price']*100):.0f}% upside)
  R:R:        1:{sig['risk_reward']}
  Hold:       {sig.get('hold_time', '2-6 weeks')}
  Drawdown:   {sig.get('drawdown', 'N/A')}% from high
  RSI:        {sig['rsi']}

  Why:
"""
        for reason in sig["reasons"]:
            body += f"    • {reason}\n"

    body += f"""
{'═' * 40}
💡 LONG-TERM RULES:
• Allocate 5-10% of portfolio per position
• DCA in 3 parts (33% now, 33% on dip, 33% on confirmation)
• Set alerts at stop-loss, don't check daily
• Take 50% profit at target, let rest ride
• Re-evaluate weekly, not hourly
"""
    return body


if __name__ == "__main__":
    run_longterm_agent()
