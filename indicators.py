"""
Technical Analysis Module v2
Uses strategies that actual profitable day traders use:
1. Gap Fade (overextended gaps that reverse toward mean)
2. Gap & Go (strong gaps with volume continuation)
3. EMA Pullback (trend continuation after pullback)
4. MACD Crossover with volume confirmation
"""

import pandas as pd
import numpy as np
import ta
import yfinance as yf
from typing import Optional
from config import (
    RSI_PERIOD, MACD_FAST, MACD_SLOW, MACD_SIGNAL,
    EMA_SHORT, EMA_MID, EMA_LONG,
    ATR_PERIOD, ATR_STOP_MULTIPLIER, ATR_TARGET_MULTIPLIER,
    BB_PERIOD, BB_STD_DEV, BB_SQUEEZE_THRESHOLD,
    ADX_PERIOD, ADX_TREND_THRESHOLD,
    STOCH_K, STOCH_D, STOCH_OVERSOLD, STOCH_OVERBOUGHT,
    TEMA_PERIOD,
)

# Cache market trend per session
_market_trend_cache = {}


def get_market_trend() -> str:
    """Check SPY to determine overall market direction.
    Returns 'bullish', 'bearish', or 'neutral'.
    """
    if 'trend' in _market_trend_cache:
        return _market_trend_cache['trend']

    try:
        spy = yf.Ticker('SPY').history(period='1mo', interval='1d')
        if len(spy) < 10:
            _market_trend_cache['trend'] = 'neutral'
            return 'neutral'

        spy_ema9 = spy['Close'].ewm(span=9).mean()
        spy_ema20 = spy['Close'].ewm(span=20).mean()
        last = spy.iloc[-1]
        ema9_val = spy_ema9.iloc[-1]
        ema20_val = spy_ema20.iloc[-1]
        pct_5d = ((last['Close'] - spy['Close'].iloc[-5]) / spy['Close'].iloc[-5]) * 100

        if ema9_val > ema20_val and pct_5d > 1:
            trend = 'bullish'
        elif ema9_val < ema20_val and pct_5d < -1:
            trend = 'bearish'
        else:
            trend = 'neutral'

        _market_trend_cache['trend'] = trend
        print(f"  [🌍] Market trend: {trend} (SPY 5d: {pct_5d:+.1f}%, EMA9{'>' if ema9_val>ema20_val else '<'}EMA20)")
        return trend
    except Exception:
        _market_trend_cache['trend'] = 'neutral'
        return 'neutral'


def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Add all technical indicators to the dataframe."""
    if df.empty or len(df) < 15:
        return df

    df["rsi"] = ta.momentum.RSIIndicator(df["Close"], window=RSI_PERIOD).rsi()

    macd = ta.trend.MACD(df["Close"], window_slow=MACD_SLOW, window_fast=MACD_FAST, window_sign=MACD_SIGNAL)
    df["macd"] = macd.macd()
    df["macd_signal"] = macd.macd_signal()
    df["macd_hist"] = macd.macd_diff()

    df["ema_short"] = ta.trend.EMAIndicator(df["Close"], window=EMA_SHORT).ema_indicator()
    df["ema_mid"] = ta.trend.EMAIndicator(df["Close"], window=EMA_MID).ema_indicator()
    df["ema_long"] = ta.trend.EMAIndicator(df["Close"], window=EMA_LONG).ema_indicator()

    df["atr"] = ta.volatility.AverageTrueRange(
        df["High"], df["Low"], df["Close"], window=ATR_PERIOD
    ).average_true_range()

    df["vol_sma"] = df["Volume"].rolling(window=20).mean()
    df["relative_volume"] = df["Volume"] / df["vol_sma"]
    df["pct_change"] = df["Close"].pct_change() * 100
    df["dist_from_ema20"] = ((df["Close"] - df["ema_mid"]) / df["ema_mid"]) * 100

    # Bollinger Bands
    bb = ta.volatility.BollingerBands(df["Close"], window=BB_PERIOD, window_dev=BB_STD_DEV)
    df["bb_upper"] = bb.bollinger_hband()
    df["bb_lower"] = bb.bollinger_lband()
    df["bb_mid"] = bb.bollinger_mavg()
    df["bb_width"] = (df["bb_upper"] - df["bb_lower"]) / df["bb_mid"]  # bandwidth %
    df["bb_pct"] = (df["Close"] - df["bb_lower"]) / (df["bb_upper"] - df["bb_lower"])  # %B

    # ADX (trend strength)
    adx_ind = ta.trend.ADXIndicator(df["High"], df["Low"], df["Close"], window=ADX_PERIOD)
    df["adx"] = adx_ind.adx()
    df["di_plus"] = adx_ind.adx_pos()
    df["di_minus"] = adx_ind.adx_neg()

    # Stochastic Oscillator
    stoch = ta.momentum.StochasticOscillator(
        df["High"], df["Low"], df["Close"], window=STOCH_K, smooth_window=STOCH_D
    )
    df["stoch_k"] = stoch.stoch()
    df["stoch_d"] = stoch.stoch_signal()

    # Triple EMA (TEMA = 3*EMA - 3*EMA(EMA) + EMA(EMA(EMA)))
    ema1 = df["Close"].ewm(span=TEMA_PERIOD).mean()
    ema2 = ema1.ewm(span=TEMA_PERIOD).mean()
    ema3 = ema2.ewm(span=TEMA_PERIOD).mean()
    df["tema"] = 3 * ema1 - 3 * ema2 + ema3

    return df


def analyze_stock(df: pd.DataFrame, ticker: str) -> Optional[dict]:
    """
    Analyze using 4 day-trading strategies. Only signals when setup is CLEAR.
    Uses INTRADAY ATR for scalp-sized targets (not daily ATR).
    """
    if df.empty or len(df) < 20:
        return None

    df = compute_indicators(df)
    latest = df.iloc[-1]
    prev = df.iloc[-2]

    price = latest["Close"]
    daily_atr = latest["atr"] if pd.notna(latest.get("atr")) else price * 0.02

    # Skip low-volatility stocks (not worth day trading)
    if daily_atr < price * 0.005:
        return None

    # SCALP ATR: In a 90-min window, expect ~30-40% of daily ATR to be achievable
    # This is the key fix — daily ATR is too large for a 90-min scalp
    scalp_atr = daily_atr * 0.35

    signal = None
    rsi = latest["rsi"] if pd.notna(latest.get("rsi")) else 50
    dist_from_ema = latest["dist_from_ema20"] if pd.notna(latest.get("dist_from_ema20")) else 0
    rel_vol = latest["relative_volume"] if pd.notna(latest.get("relative_volume")) else 1.0
    adx = latest["adx"] if pd.notna(latest.get("adx")) else 0
    stoch_k = latest["stoch_k"] if pd.notna(latest.get("stoch_k")) else 50
    stoch_d = latest["stoch_d"] if pd.notna(latest.get("stoch_d")) else 50
    bb_width = latest["bb_width"] if pd.notna(latest.get("bb_width")) else 0.05
    bb_pct = latest["bb_pct"] if pd.notna(latest.get("bb_pct")) else 0.5
    bb_upper = latest["bb_upper"] if pd.notna(latest.get("bb_upper")) else price * 1.02
    bb_lower = latest["bb_lower"] if pd.notna(latest.get("bb_lower")) else price * 0.98
    tema = latest["tema"] if pd.notna(latest.get("tema")) else price
    di_plus = latest["di_plus"] if pd.notna(latest.get("di_plus")) else 0
    di_minus = latest["di_minus"] if pd.notna(latest.get("di_minus")) else 0

    # Previous stochastic for crossover detection
    prev_stoch_k = prev["stoch_k"] if pd.notna(prev.get("stoch_k")) else 50
    prev_stoch_d = prev["stoch_d"] if pd.notna(prev.get("stoch_d")) else 50

    # Previous BB width for squeeze detection
    prev_bb_width = prev["bb_width"] if pd.notna(prev.get("bb_width")) else 0.05
    bb_was_squeezed = prev_bb_width < BB_SQUEEZE_THRESHOLD
    bb_expanding = bb_width > prev_bb_width * 1.1  # bandwidth expanding > 10%

    # ══════════════════════════════════════════════════════════════════
    # STRATEGY 1: FADE THE GAP (Mean Reversion) — Highest win rate
    # Stock overextended from EMA20 + RSI extreme → snaps back
    # MARKET TREND FILTER:
    #   - Bullish market: ALLOW buy dips (with-trend), BLOCK shorts unless extreme
    #   - Bearish market: ALLOW short rallies, BLOCK buys unless extreme
    # ══════════════════════════════════════════════════════════════════
    market = get_market_trend()

    # SELL fade: overextended up
    # v3: In bull market, only short if EXTREMELY overextended (RSI>85 + dist>10%)
    #     + require volume fading (rel_vol < 1.0 = buyers exhausted)
    #     May 27 showed shorting at RSI 80-87 in bull market = all losses
    fade_sell_ok = (market == 'bearish') or \
                   (market == 'neutral' and rsi > 70) or \
                   (market == 'bullish' and rsi > 85 and dist_from_ema > 10 and rel_vol < 1.0)
    if dist_from_ema > 3 and rsi > 68 and fade_sell_ok:
        scalp_target = round(price - scalp_atr * 1.0, 2)
        signal = {
            "ticker": ticker,
            "signal": "SELL",
            "strategy": "FADE (Overextended)",
            "price": round(price, 2),
            "stop_loss": round(price + scalp_atr * 1.0, 2),
            "target": scalp_target,
            "reasons": [
                f"Price {dist_from_ema:.1f}% above EMA20 — overextended",
                f"RSI overbought at {rsi:.0f}",
                f"Scalp target: ${scalp_target} (35% of daily range)",
                f"Market trend: {market}",
            ],
        }
    # BUY fade: oversold bounce (buying dips in bull market = with-trend!)
    # v3: Relaxed BB to 0.25 (was 0.15), removed stoch < 30 requirement
    #     Added: stoch just needs to be turning up OR RSI < 35
    elif dist_from_ema < -2.5 and rsi < 42 and market != 'bearish' and bb_pct < 0.25:
        # Confirmation: stochastic turning up from any oversold level, or RSI very low
        stoch_turning_up = stoch_k > prev_stoch_k
        if stoch_turning_up or rsi < 35:  # Stoch turning up OR RSI deeply oversold
            scalp_target = round(price + scalp_atr * 1.2, 2)
            signal = {
                "ticker": ticker,
                "signal": "BUY",
                "strategy": "FADE (Oversold Bounce)",
                "price": round(price, 2),
                "stop_loss": round(price - scalp_atr * 0.8, 2),
                "target": scalp_target,
                "reasons": [
                    f"Price {abs(dist_from_ema):.1f}% below EMA20 — oversold",
                    f"RSI oversold at {rsi:.0f}",
                    f"Near lower BB (BB%: {bb_pct:.2f})",
                    f"Stoch: {stoch_k:.0f} ({'turning up ↗' if stoch_turning_up else 'low'})",
                    f"Market trend: {market} — buying dip with trend",
                ],
            }

    # ══════════════════════════════════════════════════════════════════
    # STRATEGY 2: GAP & GO (Momentum) — Needs ALL confirmations
    # Gap + volume surge + MACD + EMA alignment
    # ══════════════════════════════════════════════════════════════════
    if signal is None:
        gap_pct = ((price - prev["Close"]) / prev["Close"]) * 100
        macd_bullish = pd.notna(latest.get("macd")) and latest["macd"] > latest["macd_signal"]
        macd_bearish = pd.notna(latest.get("macd")) and latest["macd"] < latest["macd_signal"]
        ema_bullish = pd.notna(latest.get("ema_short")) and latest["ema_short"] > latest["ema_mid"]
        ema_bearish = pd.notna(latest.get("ema_short")) and latest["ema_short"] < latest["ema_mid"]

        if gap_pct > 2.5 and rel_vol > 1.5 and macd_bullish and ema_bullish and rsi < 75:
            signal = {
                "ticker": ticker,
                "signal": "BUY",
                "strategy": "GAP & GO (Momentum)",
                "price": round(price, 2),
                "stop_loss": round(price - scalp_atr * 1.0, 2),
                "target": round(price + scalp_atr * 1.0, 2),
                "reasons": [
                    f"Gap up {gap_pct:.1f}% with {rel_vol:.1f}x volume",
                    "MACD bullish + EMA9 > EMA20 confirms trend",
                    f"Scalp target: ${price + scalp_atr * 1.0:.2f} (35% of daily range)",
                ],
            }
        elif gap_pct < -2.5 and rel_vol > 1.5 and macd_bearish and ema_bearish and rsi > 25:
            signal = {
                "ticker": ticker,
                "signal": "SELL",
                "strategy": "GAP & GO (Breakdown)",
                "price": round(price, 2),
                "stop_loss": round(price + scalp_atr * 1.0, 2),
                "target": round(price - scalp_atr * 1.0, 2),
                "reasons": [
                    f"Gap down {gap_pct:.1f}% with {rel_vol:.1f}x volume",
                    "MACD bearish + EMA9 < EMA20 confirms breakdown",
                    f"Scalp target: ${price - scalp_atr * 1.0:.2f} (35% of daily range)",
                ],
            }

    # ══════════════════════════════════════════════════════════════════
    # STRATEGY 3: EMA PULLBACK (Trend Continuation)
    # Strong trend + pullback to EMA9 + bounce with volume
    # IMPROVED: Requires ADX > 25 to confirm real trend (not chop)
    #           Requires volume > 1.0x (was 0.7x — too weak)
    #           Requires DI+/DI- alignment with trade direction
    # ══════════════════════════════════════════════════════════════════
    if signal is None and all(pd.notna(latest.get(k)) for k in ["ema_short", "ema_mid", "ema_long"]):
        in_uptrend = latest["ema_short"] > latest["ema_mid"] > latest["ema_long"]
        in_downtrend = latest["ema_short"] < latest["ema_mid"] < latest["ema_long"]
        prev_near_ema9 = pd.notna(prev.get("ema_short")) and abs(prev["Close"] - prev["ema_short"]) < daily_atr * 0.3
        bounced_up = price > prev["Close"] and price > latest["ema_short"]
        bounced_down = price < prev["Close"] and price < latest["ema_short"]

        # NEW: ADX must confirm trending market + DI alignment
        adx_confirms_trend = adx > ADX_TREND_THRESHOLD
        di_bullish = di_plus > di_minus
        di_bearish = di_minus > di_plus

        if in_uptrend and prev_near_ema9 and bounced_up and rsi < 65 and rel_vol > 1.0 and adx_confirms_trend and di_bullish:
            signal = {
                "ticker": ticker,
                "signal": "BUY",
                "strategy": "EMA PULLBACK (Trend)",
                "price": round(price, 2),
                "stop_loss": round(price - scalp_atr * 1.2, 2),
                "target": round(price + scalp_atr * 1.5, 2),
                "reasons": [
                    "Uptrend intact (EMA 9>20>50)",
                    "Pulled back to EMA9 and bounced",
                    f"ADX {adx:.0f} confirms trend (DI+ > DI-)",
                    f"RSI healthy at {rsi:.0f}",
                    f"Volume {rel_vol:.1f}x confirms bounce",
                ],
            }
        elif in_downtrend and prev_near_ema9 and bounced_down and rsi > 35 and rel_vol > 1.0 and adx_confirms_trend and di_bearish:
            signal = {
                "ticker": ticker,
                "signal": "SELL",
                "strategy": "EMA PULLBACK (Trend)",
                "price": round(price, 2),
                "stop_loss": round(price + scalp_atr * 1.2, 2),
                "target": round(price - scalp_atr * 1.5, 2),
                "reasons": [
                    "Downtrend intact (EMA 9<20<50)",
                    "Pulled back to EMA9 and rejected",
                    f"ADX {adx:.0f} confirms trend (DI- > DI+)",
                    f"RSI at {rsi:.0f}",
                    f"Volume {rel_vol:.1f}x confirms rejection",
                ],
            }

    # ══════════════════════════════════════════════════════════════════
    # STRATEGY 4: FRESH MACD CROSSOVER + Volume
    # Brand new momentum shift confirmed by volume
    # ══════════════════════════════════════════════════════════════════
    if signal is None and pd.notna(latest.get("macd")) and pd.notna(prev.get("macd")):
        fresh_bull = prev["macd"] <= prev["macd_signal"] and latest["macd"] > latest["macd_signal"]
        fresh_bear = prev["macd"] >= prev["macd_signal"] and latest["macd"] < latest["macd_signal"]

        if fresh_bull and rel_vol > 0.8 and rsi < 65 and rsi > 30:
            signal = {
                "ticker": ticker,
                "signal": "BUY",
                "strategy": "MACD CROSSOVER",
                "price": round(price, 2),
                "stop_loss": round(price - scalp_atr * 1.0, 2),
                "target": round(price + scalp_atr * 1.0, 2),
                "reasons": [
                    "Fresh MACD bullish crossover",
                    f"Volume {rel_vol:.1f}x avg confirms",
                    f"RSI at {rsi:.0f} — room to run",
                ],
            }
        elif fresh_bear and rel_vol > 0.8 and rsi > 30 and rsi < 70:
            signal = {
                "ticker": ticker,
                "signal": "SELL",
                "strategy": "MACD CROSSOVER",
                "price": round(price, 2),
                "stop_loss": round(price + scalp_atr * 1.0, 2),
                "target": round(price - scalp_atr * 1.0, 2),
                "reasons": [
                    "Fresh MACD bearish crossover",
                    f"Volume {rel_vol:.1f}x avg confirms",
                    f"RSI at {rsi:.0f} — room to fall",
                ],
            }

    # ══════════════════════════════════════════════════════════════════
    # STRATEGY 5: VOLUME BREAKOUT — High volume + new high/low
    # Price breaking out of recent range on above-avg volume
    # ══════════════════════════════════════════════════════════════════
    if signal is None and len(df) >= 20:
        high_10d = df["High"].iloc[-10:].max()
        low_10d = df["Low"].iloc[-10:].min()
        near_high = price >= high_10d * 0.99
        near_low = price <= low_10d * 1.01

        if near_high and rel_vol > 1.5 and rsi > 55 and rsi < 72 and market != 'bearish' and adx > 20:
            signal = {
                "ticker": ticker,
                "signal": "BUY",
                "strategy": "VOLUME BREAKOUT",
                "price": round(price, 2),
                "stop_loss": round(price - scalp_atr * 1.2, 2),
                "target": round(price + scalp_atr * 1.5, 2),
                "reasons": [
                    f"Breaking 10-day high (${high_10d:.2f}) on {rel_vol:.1f}x volume",
                    f"ADX {adx:.0f} confirms trend strength",
                    f"RSI {rsi:.0f} — momentum but not exhausted",
                    f"Market: {market}",
                ],
            }
        elif near_low and rel_vol > 1.5 and rsi > 28 and rsi < 48 and market != 'bullish' and adx > 20:
            signal = {
                "ticker": ticker,
                "signal": "SELL",
                "strategy": "VOLUME BREAKDOWN",
                "price": round(price, 2),
                "stop_loss": round(price + scalp_atr * 1.2, 2),
                "target": round(price - scalp_atr * 1.5, 2),
                "reasons": [
                    f"Breaking 10-day low (${low_10d:.2f}) on {rel_vol:.1f}x volume",
                    f"ADX {adx:.0f} confirms trend strength",
                    f"RSI {rsi:.0f} — weak but not washed out",
                    f"Market: {market}",
                ],
            }

    # ══════════════════════════════════════════════════════════════════
    # STRATEGY 6: OPENING RANGE MOMENTUM — Strong gap with volume
    # For stocks gapping > 1.5% with decent volume (not as strict as GAP&GO)
    # ══════════════════════════════════════════════════════════════════
    if signal is None:
        gap_pct = ((price - prev["Close"]) / prev["Close"]) * 100
        # IMPROVED: Higher gap threshold (2.0 from 1.5), require MACD alignment
        macd_aligns_up = pd.notna(latest.get("macd")) and latest["macd"] > latest["macd_signal"]
        macd_aligns_down = pd.notna(latest.get("macd")) and latest["macd"] < latest["macd_signal"]

        if gap_pct > 2.0 and rel_vol > 1.3 and rsi > 50 and rsi < 70 and market != 'bearish' and macd_aligns_up:
            signal = {
                "ticker": ticker,
                "signal": "BUY",
                "strategy": "OPENING RANGE (Gap Up)",
                "price": round(price, 2),
                "stop_loss": round(price - scalp_atr * 1.0, 2),
                "target": round(price + scalp_atr * 1.3, 2),
                "reasons": [
                    f"Gap up {gap_pct:.1f}% with {rel_vol:.1f}x volume",
                    f"MACD bullish — momentum confirmed",
                    f"RSI {rsi:.0f} — healthy momentum",
                    "Ride opening range expansion",
                ],
            }
        elif gap_pct < -2.0 and rel_vol > 1.3 and rsi > 30 and rsi < 50 and market != 'bullish' and macd_aligns_down:
            signal = {
                "ticker": ticker,
                "signal": "SELL",
                "strategy": "OPENING RANGE (Gap Down)",
                "price": round(price, 2),
                "stop_loss": round(price + scalp_atr * 1.0, 2),
                "target": round(price - scalp_atr * 1.3, 2),
                "reasons": [
                    f"Gap down {gap_pct:.1f}% with {rel_vol:.1f}x volume",
                    f"MACD bearish — momentum confirmed",
                    f"RSI {rsi:.0f} — weak momentum",
                    "Ride opening range expansion",
                ],
            }

    # ══════════════════════════════════════════════════════════════════
    # STRATEGY 7: BOLLINGER BAND SQUEEZE BREAKOUT
    # BB width contracts (squeeze) then price breaks out with volume
    # ══════════════════════════════════════════════════════════════════
    if signal is None and bb_was_squeezed and bb_expanding:
        if price > bb_upper and rel_vol > 1.0 and rsi > 50 and rsi < 78 and market != 'bearish':
            signal = {
                "ticker": ticker,
                "signal": "BUY",
                "strategy": "BB SQUEEZE BREAKOUT",
                "price": round(price, 2),
                "stop_loss": round(price - scalp_atr * 1.0, 2),
                "target": round(price + scalp_atr * 1.0, 2),
                "reasons": [
                    f"BB squeeze releasing — bandwidth expanded {bb_width*100:.1f}%",
                    f"Price broke above upper BB (${bb_upper:.2f})",
                    f"Volume {rel_vol:.1f}x confirms breakout",
                    f"ADX: {adx:.0f} | RSI: {rsi:.0f}",
                ],
            }
        elif price < bb_lower and rel_vol > 1.0 and rsi > 22 and rsi < 50 and market != 'bullish':
            signal = {
                "ticker": ticker,
                "signal": "SELL",
                "strategy": "BB SQUEEZE BREAKDOWN",
                "price": round(price, 2),
                "stop_loss": round(price + scalp_atr * 1.0, 2),
                "target": round(price - scalp_atr * 1.0, 2),
                "reasons": [
                    f"BB squeeze releasing — bandwidth expanded {bb_width*100:.1f}%",
                    f"Price broke below lower BB (${bb_lower:.2f})",
                    f"Volume {rel_vol:.1f}x confirms breakdown",
                    f"ADX: {adx:.0f} | RSI: {rsi:.0f}",
                ],
            }

    # ══════════════════════════════════════════════════════════════════
    # STRATEGY 8: STOCHASTIC REVERSAL
    # Stochastic %K crosses %D in oversold/overbought zone + TEMA confirms
    # ══════════════════════════════════════════════════════════════════
    if signal is None:
        stoch_bull_cross = prev_stoch_k <= prev_stoch_d and stoch_k > stoch_d
        stoch_bear_cross = prev_stoch_k >= prev_stoch_d and stoch_k < stoch_d

        if stoch_bull_cross and stoch_k < STOCH_OVERSOLD + 15 and price > tema and rel_vol > 0.8:
            signal = {
                "ticker": ticker,
                "signal": "BUY",
                "strategy": "STOCHASTIC REVERSAL",
                "price": round(price, 2),
                "stop_loss": round(price - scalp_atr * 1.0, 2),
                "target": round(price + scalp_atr * 1.0, 2),
                "reasons": [
                    f"Stoch %K crossed above %D from oversold ({stoch_k:.0f})",
                    f"Price above TEMA — trend support",
                    f"RSI: {rsi:.0f} | Vol: {rel_vol:.1f}x",
                ],
            }
        elif stoch_bear_cross and stoch_k > STOCH_OVERBOUGHT - 15 and price < tema and rel_vol > 0.8:
            signal = {
                "ticker": ticker,
                "signal": "SELL",
                "strategy": "STOCHASTIC REVERSAL",
                "price": round(price, 2),
                "stop_loss": round(price + scalp_atr * 1.0, 2),
                "target": round(price - scalp_atr * 1.0, 2),
                "reasons": [
                    f"Stoch %K crossed below %D from overbought ({stoch_k:.0f})",
                    f"Price below TEMA — trend resistance",
                    f"RSI: {rsi:.0f} | Vol: {rel_vol:.1f}x",
                ],
            }

    # ─── ADX Choppy Market Filter ────────────────────────────────────
    # Skip momentum/trend strategies in choppy (non-trending) markets
    # Only apply to trend-following strategies; mean-reversion (FADE) works in chop
    # v3: Also BLOCK (not just penalize) trend strategies when ADX < 20
    if signal and adx < ADX_TREND_THRESHOLD:
        trend_strategies = ["GAP & GO", "EMA PULLBACK", "MACD CROSSOVER", "VOLUME BREAK", "OPENING RANGE", "BB SQUEEZE"]
        if any(s in signal.get("strategy", "") for s in trend_strategies):
            if adx < 20:
                # ADX < 20 = definitively choppy — block entirely
                return None
            signal["reasons"].append(f"⚠️ ADX low ({adx:.0f}) — choppy market, lower confidence")
            signal["adx_penalty"] = True

    # ─── Risk/Reward Filter ──────────────────────────────────────────
    if signal:
        risk = abs(price - signal["stop_loss"])
        reward = abs(signal["target"] - price)
        rr = round(reward / risk, 2) if risk > 0 else 0

        # ONLY take trades with minimum 1:1 reward/risk (scalp-friendly)
        if rr < 1.0:
            return None

        signal["risk_reward"] = rr
        signal["rsi"] = round(rsi, 1)
        signal["atr"] = round(scalp_atr, 2)
        signal["daily_atr"] = round(daily_atr, 2)
        signal["adx"] = round(adx, 1)
        signal["stoch_k"] = round(stoch_k, 1)
        signal["bb_width"] = round(bb_width * 100, 2)
        signal["score"] = rr

        # Penalize if ADX is low on trend strategies
        if signal.get("adx_penalty"):
            signal["score"] = max(signal["score"] - 0.5, 0)
            del signal["adx_penalty"]

        # Boost if multiple confirmations align
        if adx > 30 and rel_vol > 1.2:
            signal["score"] += 0.5
            signal["reasons"].append(f"✅ Strong trend (ADX {adx:.0f}) + volume")

        # Trailing stop info for notifications
        signal["trailing_stop"] = True
        signal["trail_atr_mult"] = 1.5  # Trail at 1.5x scalp ATR behind price

        # Position sizing recommendation (risk 2% of capital per trade)
        risk_per_share = abs(price - signal["stop_loss"])
        signal["position_size_pct"] = round(2.0 / (risk_per_share / price * 100), 2) if risk_per_share > 0 else 1.0
        signal["max_position_pct"] = min(signal["position_size_pct"] * 100, 10)  # Cap at 10% of portfolio

        # Time-based exit recommendation
        signal["max_hold_time"] = "90 min"  # Exit if no move within trading window
        signal["breakeven_at"] = round(price + (scalp_atr * 0.3) if signal["signal"] == "BUY" else price - (scalp_atr * 0.3), 2)

    return signal
