"""
Crypto Scalping Agent
Finds quick 15-min scalp opportunities based on:
1. RSI divergence on short timeframe
2. EMA5/EMA13 crossovers with volume spike
3. Momentum breakouts from consolidation
4. Liquidation wicks (sharp reversal candles)

Runs every 15 minutes, sends signal when setup appears.
"""

import yfinance as yf
import pandas as pd
import numpy as np
import ta
from typing import Optional
from datetime import datetime
from social_sentiment import get_social_sentiment
from crypto_config import (
    SCALP_WATCHLIST, SCALP_RSI_PERIOD, SCALP_RSI_OVERSOLD, SCALP_RSI_OVERBOUGHT,
    SCALP_EMA_FAST, SCALP_EMA_SLOW, SCALP_ATR_PERIOD,
    SCALP_ATR_STOP, SCALP_ATR_TARGET, SCALP_MIN_VOLUME_MULT,
    SCALP_INTERVAL, SCALP_PERIOD,
)
from notifications import send_telegram, save_to_file
import os
import json


SENTIMENT_FILE = os.path.join("signals", "crypto_sentiment_history.json")


def _save_sentiment_log(entries):
    """Append sentiment data to historical log for future backtesting."""
    try:
        os.makedirs("signals", exist_ok=True)
        history = []
        if os.path.exists(SENTIMENT_FILE):
            with open(SENTIMENT_FILE, "r") as f:
                history = json.load(f)
        history.extend(entries)
        # Keep last 30 days worth (~16 tickers × 5 scans/day × 30 days = 2400)
        history = history[-3000:]
        with open(SENTIMENT_FILE, "w") as f:
            json.dump(history, f, indent=2)
    except Exception:
        pass


def compute_scalp_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Compute indicators optimized for scalping (short periods)."""
    if df.empty or len(df) < 20:
        return df

    df["rsi"] = ta.momentum.RSIIndicator(df["Close"], window=SCALP_RSI_PERIOD).rsi()
    df["ema_fast"] = ta.trend.EMAIndicator(df["Close"], window=SCALP_EMA_FAST).ema_indicator()
    df["ema_slow"] = ta.trend.EMAIndicator(df["Close"], window=SCALP_EMA_SLOW).ema_indicator()
    df["atr"] = ta.volatility.AverageTrueRange(
        df["High"], df["Low"], df["Close"], window=SCALP_ATR_PERIOD
    ).average_true_range()
    df["vol_sma"] = df["Volume"].rolling(window=20).mean()
    df["relative_volume"] = df["Volume"] / df["vol_sma"]

    # Bollinger Bands for squeeze detection
    bb = ta.volatility.BollingerBands(df["Close"], window=20, window_dev=2)
    df["bb_upper"] = bb.bollinger_hband()
    df["bb_lower"] = bb.bollinger_lband()
    df["bb_width"] = (df["bb_upper"] - df["bb_lower"]) / df["Close"] * 100

    # Stochastic RSI (more sensitive for scalping)
    stoch = ta.momentum.StochRSIIndicator(df["Close"], window=14, smooth1=3, smooth2=3)
    df["stoch_k"] = stoch.stochrsi_k()
    df["stoch_d"] = stoch.stochrsi_d()

    # Candle patterns
    df["body_size"] = abs(df["Close"] - df["Open"])
    df["upper_wick"] = df["High"] - df[["Close", "Open"]].max(axis=1)
    df["lower_wick"] = df[["Close", "Open"]].min(axis=1) - df["Low"]
    df["candle_range"] = df["High"] - df["Low"]

    return df


def analyze_scalp(df: pd.DataFrame, ticker: str) -> Optional[dict]:
    """
    Scalping strategies for crypto (15-min timeframe).
    
    1. MOMENTUM SCALP: EMA crossover + volume surge + RSI confirms
    2. REVERSAL SCALP: RSI extreme + long wick (liquidation candle)
    3. BREAKOUT SCALP: Bollinger squeeze release with volume
    """
    if df.empty or len(df) < 25:
        return None

    df = compute_scalp_indicators(df)
    latest = df.iloc[-1]
    prev = df.iloc[-2]
    prev2 = df.iloc[-3]

    price = latest["Close"]
    atr = latest["atr"] if pd.notna(latest.get("atr")) else price * 0.01
    rsi = latest["rsi"] if pd.notna(latest.get("rsi")) else 50
    rel_vol = latest["relative_volume"] if pd.notna(latest.get("relative_volume")) else 1.0

    signal = None

    # ══════════════════════════════════════════════════════════════════
    # STRATEGY 1: REVERSAL SCALP (Liquidation Wick)
    # Long wick + RSI extreme = trapped traders, price reverses
    # ══════════════════════════════════════════════════════════════════
    candle_range = latest["candle_range"] if pd.notna(latest.get("candle_range")) else 0
    lower_wick = latest["lower_wick"] if pd.notna(latest.get("lower_wick")) else 0
    upper_wick = latest["upper_wick"] if pd.notna(latest.get("upper_wick")) else 0

    if candle_range > 0:
        # Bullish reversal: long lower wick + RSI oversold
        if lower_wick > candle_range * 0.5 and rsi < SCALP_RSI_OVERSOLD and rel_vol > 1.2:
            signal = {
                "ticker": ticker,
                "signal": "BUY",
                "strategy": "REVERSAL SCALP (Liquidation Wick)",
                "price": round(price, 4),
                "stop_loss": round(latest["Low"], 4),
                "target": round(price + atr * SCALP_ATR_TARGET, 4),
                "reasons": [
                    f"Long lower wick ({lower_wick/candle_range*100:.0f}% of candle) — buyers absorbed",
                    f"RSI oversold at {rsi:.0f}",
                    f"Volume spike {rel_vol:.1f}x — liquidation cascade likely over",
                ],
            }
        # Bearish reversal: long upper wick + RSI overbought
        elif upper_wick > candle_range * 0.5 and rsi > SCALP_RSI_OVERBOUGHT and rel_vol > 1.2:
            signal = {
                "ticker": ticker,
                "signal": "SELL",
                "strategy": "REVERSAL SCALP (Rejection Wick)",
                "price": round(price, 4),
                "stop_loss": round(latest["High"], 4),
                "target": round(price - atr * SCALP_ATR_TARGET, 4),
                "reasons": [
                    f"Long upper wick ({upper_wick/candle_range*100:.0f}% of candle) — sellers rejected",
                    f"RSI overbought at {rsi:.0f}",
                    f"Volume spike {rel_vol:.1f}x — distribution",
                ],
            }

    # ══════════════════════════════════════════════════════════════════
    # STRATEGY 2: MOMENTUM SCALP (EMA Crossover + Volume)
    # EMA5 crosses EMA13 with volume confirmation
    # ══════════════════════════════════════════════════════════════════
    if signal is None and pd.notna(latest.get("ema_fast")) and pd.notna(prev.get("ema_fast")):
        bull_cross = prev["ema_fast"] <= prev["ema_slow"] and latest["ema_fast"] > latest["ema_slow"]
        bear_cross = prev["ema_fast"] >= prev["ema_slow"] and latest["ema_fast"] < latest["ema_slow"]

        if bull_cross and rel_vol > SCALP_MIN_VOLUME_MULT and rsi > 40 and rsi < 70:
            signal = {
                "ticker": ticker,
                "signal": "BUY",
                "strategy": "MOMENTUM SCALP (EMA Cross)",
                "price": round(price, 4),
                "stop_loss": round(price - atr * SCALP_ATR_STOP, 4),
                "target": round(price + atr * SCALP_ATR_TARGET, 4),
                "reasons": [
                    f"EMA{SCALP_EMA_FAST} crossed above EMA{SCALP_EMA_SLOW}",
                    f"Volume {rel_vol:.1f}x — strong conviction",
                    f"RSI at {rsi:.0f} — momentum building",
                ],
            }
        elif bear_cross and rel_vol > SCALP_MIN_VOLUME_MULT and rsi > 30 and rsi < 60:
            signal = {
                "ticker": ticker,
                "signal": "SELL",
                "strategy": "MOMENTUM SCALP (EMA Cross)",
                "price": round(price, 4),
                "stop_loss": round(price + atr * SCALP_ATR_STOP, 4),
                "target": round(price - atr * SCALP_ATR_TARGET, 4),
                "reasons": [
                    f"EMA{SCALP_EMA_FAST} crossed below EMA{SCALP_EMA_SLOW}",
                    f"Volume {rel_vol:.1f}x — selling pressure",
                    f"RSI at {rsi:.0f} — momentum fading",
                ],
            }

    # ══════════════════════════════════════════════════════════════════
    # STRATEGY 3: BREAKOUT SCALP (Bollinger Squeeze)
    # BB width contracting then expanding = volatility breakout
    # ══════════════════════════════════════════════════════════════════
    if signal is None and pd.notna(latest.get("bb_width")) and len(df) > 5:
        recent_width = df["bb_width"].iloc[-5:].mean()
        prior_width = df["bb_width"].iloc[-20:-5].mean() if len(df) > 20 else recent_width

        # Squeeze release: width was contracting, now expanding
        squeeze_release = recent_width > prior_width * 1.5 if prior_width > 0 else False

        if squeeze_release and rel_vol > 1.5:
            if price > latest["bb_upper"] and rsi > 55:
                signal = {
                    "ticker": ticker,
                    "signal": "BUY",
                    "strategy": "BREAKOUT SCALP (BB Squeeze)",
                    "price": round(price, 4),
                    "stop_loss": round(latest["ema_slow"], 4),
                    "target": round(price + atr * 2.0, 4),
                    "reasons": [
                        "Bollinger Band squeeze released upward",
                        f"Price broke above upper BB",
                        f"Volume confirms breakout ({rel_vol:.1f}x)",
                    ],
                }
            elif price < latest["bb_lower"] and rsi < 45:
                signal = {
                    "ticker": ticker,
                    "signal": "SELL",
                    "strategy": "BREAKOUT SCALP (BB Squeeze)",
                    "price": round(price, 4),
                    "stop_loss": round(latest["ema_slow"], 4),
                    "target": round(price - atr * 2.0, 4),
                    "reasons": [
                        "Bollinger Band squeeze released downward",
                        f"Price broke below lower BB",
                        f"Volume confirms breakdown ({rel_vol:.1f}x)",
                    ],
                }

    # ─── Risk/Reward Filter ──────────────────────────────────────────
    # ══════════════════════════════════════════════════════════════════
    # STRATEGY 4: RSI BOUNCE (Simple mean reversion)
    # RSI extreme + Stochastic confirms = quick snap back
    # ══════════════════════════════════════════════════════════════════
    if signal is None and pd.notna(latest.get("stoch_k")) and pd.notna(prev.get("stoch_k")):
        stoch_k = latest["stoch_k"]
        prev_stoch_k = prev["stoch_k"]

        # RSI oversold + StochRSI turning up (no volume needed — RSI is enough)
        if rsi <= SCALP_RSI_OVERSOLD and stoch_k < 0.25 and stoch_k > prev_stoch_k:
            signal = {
                "ticker": ticker,
                "signal": "BUY",
                "strategy": "RSI BOUNCE (Mean Reversion)",
                "price": round(price, 4),
                "stop_loss": round(price - atr * SCALP_ATR_STOP, 4),
                "target": round(price + atr * SCALP_ATR_TARGET, 4),
                "reasons": [
                    f"RSI oversold at {rsi:.0f}",
                    f"StochRSI turning up from {prev_stoch_k:.2f} → {stoch_k:.2f}",
                    "Mean reversion expected",
                ],
            }
        # RSI overbought + StochRSI turning down
        elif rsi >= SCALP_RSI_OVERBOUGHT and stoch_k > 0.75 and stoch_k < prev_stoch_k:
            signal = {
                "ticker": ticker,
                "signal": "SELL",
                "strategy": "RSI BOUNCE (Mean Reversion)",
                "price": round(price, 4),
                "stop_loss": round(price + atr * SCALP_ATR_STOP, 4),
                "target": round(price - atr * SCALP_ATR_TARGET, 4),
                "reasons": [
                    f"RSI overbought at {rsi:.0f}",
                    f"StochRSI turning down from {prev_stoch_k:.2f} → {stoch_k:.2f}",
                    "Mean reversion expected",
                ],
            }

    # ─── Risk/Reward Filter ──────────────────────────────────────────
    if signal:
        risk = abs(price - signal["stop_loss"])
        reward = abs(signal["target"] - price)
        rr = round(reward / risk, 2) if risk > 0 else 0

        if rr < 1.2:  # Scalps can have tighter R:R
            return None

        signal["risk_reward"] = rr
        signal["rsi"] = round(rsi, 1)
        signal["atr"] = round(atr, 4)
        signal["score"] = rr

        # ─── LIQUIDATION GUARD ────────────────────────────────────────
        stop_distance_pct = risk / price * 100
        max_safe_leverage = round(80 / stop_distance_pct, 1) if stop_distance_pct > 0 else 1
        signal["max_leverage"] = min(max_safe_leverage, 5.0)
        signal["risk_pct_per_trade"] = 2.0

        # Trailing stop: move to breakeven after 50% of target hit
        half_target = price + (reward * 0.5) if signal["signal"] == "BUY" else price - (reward * 0.5)
        signal["move_stop_to_breakeven_at"] = round(half_target, 4)
        signal["max_hold_time"] = "1 hour"

    return signal


def run_scalp_agent():
    """Run the crypto scalping agent."""
    print(f"\n{'='*60}")
    print(f"  ⚡ Crypto Scalp Agent - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*60}\n")

    signals = []
    sentiment_log = []
    for ticker in SCALP_WATCHLIST:
        print(f"  Scanning {ticker}...", end=" ")
        try:
            stock = yf.Ticker(ticker)
            df = stock.history(period=SCALP_PERIOD, interval=SCALP_INTERVAL)
            if df.empty:
                print("no data")
                continue
            signal = analyze_scalp(df, ticker)

            # Always log sentiment (for historical data)
            social = get_social_sentiment(ticker, "crypto")
            sentiment_log.append({
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "ticker": ticker,
                "score": social["score"],
                "consensus": social.get("consensus", "neutral"),
                "bullish": social.get("bullish", 0),
                "bearish": social.get("bearish", 0),
            })

            if signal:
                if social["score"] > 1 and signal["signal"] == "BUY":
                    signal["score"] += 1.0
                    signal["reasons"].append(f"🐦 X: {social['consensus']}")
                elif social["score"] < -1 and signal["signal"] == "SELL":
                    signal["score"] += 1.0
                    signal["reasons"].append(f"🐦 X: {social['consensus']}")
                signals.append(signal)
                print(f"✓ {signal['signal']} ({signal['strategy']})")
            else:
                print("no setup")
        except Exception as e:
            print(f"error: {e}")

    # Save sentiment history
    _save_sentiment_log(sentiment_log)

    signals.sort(key=lambda x: x["score"], reverse=True)
    top_signals = signals[:3]  # Max 3 scalps at a time

    # Format and send
    body = format_scalp_message(top_signals)
    save_to_file(body)
    send_telegram(body)

    print(f"\n  ✅ {len(top_signals)} scalp signal(s) sent.")
    return top_signals


def format_scalp_message(signals):
    """Format scalp signals for Telegram."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    body = f"""
⚡ CRYPTO SCALP SIGNALS - {now}
{'═' * 40}
⏰ Timeframe: 15min-1hr (close quickly!)
"""
    if not signals:
        body += "\nNo scalp setups right now. Patience pays.\n"
        return body

    for i, sig in enumerate(signals, 1):
        emoji = "🟢" if sig["signal"] == "BUY" else "🔴"
        body += f"""
{emoji} {sig['signal']} {sig['ticker']}
   Strategy: {sig['strategy']}
   Entry:     ${sig['price']}
   Stop:      ${sig['stop_loss']}
   Target:    ${sig['target']}
   R:R        1:{sig['risk_reward']}

   📋 SCALP RULES:
   • Enter NOW, set stop immediately
   • Take profit at target — don't get greedy
   • Max hold time: 1 hour
   • If no move in 15 min, consider exiting

   Why: {' | '.join(sig['reasons'])}
"""

    body += f"""
{'═' * 40}
⚠️ SCALP RISK RULES:
• Max 2% of portfolio per scalp
• Use 3-5x leverage MAX (or no leverage)
• If 2 scalps fail in a row, STOP for 2 hours
• Never average down on a scalp
"""
    return body


if __name__ == "__main__":
    run_scalp_agent()
