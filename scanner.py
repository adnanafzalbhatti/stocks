"""
Scanner Module
Finds pre-market movers and filters the watchlist for tradeable candidates.
"""

import yfinance as yf
import pandas as pd
from config import (
    WATCHLIST, LOOKBACK_DAYS, INTRADAY_INTERVAL,
    MIN_GAP_PERCENT, MAX_GAP_PERCENT, MIN_RELATIVE_VOLUME,
)


def get_stock_data(ticker: str, period: str = "1mo", interval: str = "1d") -> pd.DataFrame:
    """Fetch historical data for a ticker."""
    try:
        stock = yf.Ticker(ticker)
        df = stock.history(period=period, interval=interval)
        return df
    except Exception as e:
        print(f"  [!] Error fetching {ticker}: {e}")
        return pd.DataFrame()


def scan_premarket_movers():
    """
    Scan watchlist for stocks with significant pre-market gaps and volume.
    Returns list of dicts with ticker, gap_pct, and volume info.
    """
    movers = []

    for ticker in WATCHLIST:
        try:
            stock = yf.Ticker(ticker)
            # Get latest 2 days of daily data
            hist = stock.history(period="5d", interval="1d")
            if len(hist) < 2:
                continue

            prev_close = hist["Close"].iloc[-2]
            current = hist["Close"].iloc[-1]
            gap_pct = ((current - prev_close) / prev_close) * 100

            # Volume check
            avg_vol = hist["Volume"].iloc[:-1].mean()
            current_vol = hist["Volume"].iloc[-1]
            rel_vol = current_vol / avg_vol if avg_vol > 0 else 0

            if abs(gap_pct) >= MIN_GAP_PERCENT and abs(gap_pct) <= MAX_GAP_PERCENT:
                movers.append({
                    "ticker": ticker,
                    "gap_pct": round(gap_pct, 2),
                    "relative_volume": round(rel_vol, 2),
                    "price": round(current, 2),
                    "prev_close": round(prev_close, 2),
                })

        except Exception as e:
            print(f"  [!] Error scanning {ticker}: {e}")
            continue

    # Sort by absolute gap percentage
    movers.sort(key=lambda x: abs(x["gap_pct"]), reverse=True)
    return movers


def get_candidates():
    """
    Get the final list of stock candidates to analyze.
    Uses dynamic universe scanner (screens entire market) + pre-market movers.
    Falls back to watchlist if scanner fails.
    """
    # Try dynamic scanner first (scans 500+ stocks, returns top 40)
    try:
        from universe_scanner import get_dynamic_candidates
        candidates = get_dynamic_candidates(include_watchlist=True)
        print(f"  [🔬] Dynamic scanner active — analyzing {len(candidates)} stocks")
        return candidates
    except Exception as e:
        print(f"  [!] Dynamic scanner failed ({e}), using watchlist fallback")

    # Fallback: original method
    movers = scan_premarket_movers()
    mover_tickers = [m["ticker"] for m in movers]

    # Prioritize movers, then add remaining watchlist stocks
    candidates = mover_tickers.copy()
    for t in WATCHLIST:
        if t not in candidates:
            candidates.append(t)

    return candidates
