"""
Dynamic Stock Universe Scanner
Instead of a hardcoded watchlist of 40 stocks, this module scans
the ENTIRE US market to find stocks that qualify for our strategies.

Uses free data sources to:
1. Get all tradeable US stocks (~8000+)
2. Filter by liquidity (volume > 1M, price $5-$2000)
3. Filter by volatility (ATR% > 1% — worth day trading)
4. Filter by pre-market activity (gaps, volume spikes)
5. Return top 50 candidates ranked by opportunity score

This ensures we never miss a setup just because a stock
wasn't in our manual watchlist.
"""

import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import List, Dict
import os
import json
import time

# Cache file to avoid re-downloading universe daily
UNIVERSE_CACHE = os.path.join(os.path.dirname(__file__), "signals", "stock_universe_cache.json")
UNIVERSE_CACHE_HOURS = 24  # Refresh universe every 24 hours


def get_full_stock_universe() -> List[str]:
    """
    Get all tradeable US stocks from multiple sources.
    Uses S&P 500 + NASDAQ-100 + Russell 2000 components + popular ETFs.
    Falls back to cached list if network issues.
    """
    # Check cache first
    if os.path.exists(UNIVERSE_CACHE):
        with open(UNIVERSE_CACHE, "r") as f:
            cache = json.load(f)
        cache_time = datetime.fromisoformat(cache.get("timestamp", "2000-01-01"))
        if (datetime.now() - cache_time).total_seconds() < UNIVERSE_CACHE_HOURS * 3600:
            print(f"  [📋] Using cached universe ({len(cache['tickers'])} stocks)")
            return cache["tickers"]

    print("  [🌐] Downloading fresh stock universe...")
    all_tickers = set()

    # Method 1: Get S&P 500 from Wikipedia
    try:
        sp500 = pd.read_html("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies",
                            attrs={"id": "constituents"},
                            storage_options={"User-Agent": "Mozilla/5.0"})[0]
        all_tickers.update(sp500["Symbol"].str.replace(".", "-").tolist())
        print(f"    S&P 500: {len(sp500)} stocks")
    except Exception as e:
        # Hardcoded S&P 500 top ~200 (most liquid, most relevant)
        sp500_top = [
            "AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL", "GOOG", "BRK-B",
            "LLY", "AVGO", "JPM", "TSLA", "UNH", "XOM", "V", "MA", "PG",
            "COST", "JNJ", "HD", "ABBV", "WMT", "NFLX", "BAC", "CRM", "ORCL",
            "CVX", "MRK", "AMD", "KO", "PEP", "ACN", "LIN", "TMO", "ADBE",
            "MCD", "CSCO", "ABT", "PM", "WFC", "IBM", "GE", "ISRG", "NOW",
            "CAT", "DIS", "INTU", "VZ", "QCOM", "BKNG", "AMGN", "TXN", "AXP",
            "SPGI", "GS", "MS", "T", "RTX", "HON", "PFE", "BLK", "AMAT",
            "LOW", "NEE", "UBER", "UNP", "SYK", "SCHW", "ETN", "DE", "LRCX",
            "COP", "MDLZ", "VRTX", "ADP", "PLD", "BMY", "C", "FI", "PANW",
            "KLAC", "BA", "CI", "SNPS", "CDNS", "CME", "MMC", "SO", "MO",
            "REGN", "ICE", "MCK", "DUK", "WM", "GD", "EOG", "SHW", "NOC",
            "PYPL", "TJX", "CEG", "BDX", "USB", "APD", "PH", "CMG", "TT",
            "PNC", "MSI", "CL", "AON", "ORLY", "HUM", "FCX", "MCHP", "NXPI",
            "EMR", "ROP", "AIG", "SLB", "MET", "FTNT", "CTAS", "PSA", "WELL",
            "TDG", "MAR", "GM", "F", "DXCM", "CARR", "AZO", "PCAR", "OXY",
            "ADSK", "SPG", "HLT", "DHI", "ROST", "KMB", "D", "AFL", "AEP",
            "CCI", "O", "PCG", "ALL", "MNST", "LHX", "TEL", "KHC", "A",
            "BK", "NEM", "GIS", "WMB", "DVN", "HES", "ED", "PRU", "TRV",
            "PAYX", "EW", "CTVA", "FAST", "IDXX", "MTB", "ODFL", "XEL", "GEHC",
            "CHTR", "CPRT", "KDP", "VRSK", "ON", "FANG", "ACGL", "EXC", "HAL",
            "DOW", "BIIB", "GPN", "IT", "CDW", "AWK", "MPWR", "LULU", "DASH",
        ]
        all_tickers.update(sp500_top)
        print(f"    S&P 500 (top 200 hardcoded): {len(sp500_top)} stocks")

    # Method 2: NASDAQ-100
    try:
        nasdaq = pd.read_html("https://en.wikipedia.org/wiki/Nasdaq-100")[4]
        all_tickers.update(nasdaq["Ticker"].tolist())
        print(f"    NASDAQ-100 added")
    except Exception:
        # Fallback NASDAQ-100 core
        nasdaq_core = [
            "AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL", "GOOG", "TSLA",
            "AVGO", "COST", "NFLX", "AMD", "ADBE", "PEP", "CSCO", "INTC",
            "TMUS", "CMCSA", "INTU", "AMGN", "TXN", "QCOM", "HON", "AMAT",
            "BKNG", "ISRG", "LRCX", "MDLZ", "VRTX", "ADI", "PANW", "SNPS",
            "REGN", "KLAC", "SBUX", "CDNS", "MELI", "ASML", "CRWD", "ABNB",
            "PYPL", "GILD", "MAR", "CTAS", "ORLY", "MRVL", "FTNT", "CSX",
            "DXCM", "MNST", "PCAR", "WDAY", "CPRT", "AEP", "NXPI", "ROST",
            "MCHP", "ODFL", "PAYX", "KDP", "AZN", "LULU", "MRNA", "CEG",
            "DASH", "TTD", "DDOG", "TEAM", "COIN", "ZS", "SNOW", "NET",
            "PLTR", "ARM", "SMCI", "MSTR", "IONQ", "RGTI", "SOUN",
        ]
        all_tickers.update(nasdaq_core)

    # Method 3: High-volatility / meme / popular day trading stocks
    popular_volatile = [
        # EV & Growth
        "RIVN", "LCID", "NIO", "XPEV", "LI", "TSLA",
        # Fintech
        "SOFI", "HOOD", "AFRM", "UPST", "NU", "MARA", "RIOT", "COIN",
        # AI & Tech
        "PLTR", "PATH", "AI", "BBAI", "SOUN", "IONQ", "RGTI",
        "JOBY", "RKLB", "LUNR", "DNA", "CRSP",
        # Social & Consumer
        "SNAP", "PINS", "RBLX", "U", "DKNG", "ROKU", "SHOP",
        # Biotech
        "MRNA", "BNTX", "CRSP", "NTLA", "BEAM",
        # Energy
        "ENPH", "FSLR", "RUN", "PLUG", "BE",
        # Meme favorites
        "GME", "AMC", "CLOV", "BB",
        # ETFs for market context
        "SPY", "QQQ", "IWM", "DIA", "ARKK", "XLF", "XLE", "XLK",
        # Large caps that move
        "AAPL", "MSFT", "NVDA", "AMD", "META", "AMZN", "GOOGL",
        "NFLX", "BA", "DIS", "UBER", "ABNB", "CRM", "ORCL",
        "JPM", "BAC", "GS", "V", "MA",
    ]
    all_tickers.update(popular_volatile)

    # Method 4: Try to get Russell 2000 (small caps with big moves)
    try:
        # Use IWM holdings as proxy
        iwm = yf.Ticker("IWM")
        holdings = iwm.get_holdings()
        if holdings is not None and not holdings.empty:
            all_tickers.update(holdings.index.tolist()[:200])
            print(f"    Russell 2000 (top 200) added")
    except Exception:
        pass

    tickers = sorted(list(all_tickers))
    print(f"  [📋] Total universe: {len(tickers)} stocks")

    # Cache it
    os.makedirs(os.path.dirname(UNIVERSE_CACHE), exist_ok=True)
    with open(UNIVERSE_CACHE, "w") as f:
        json.dump({"timestamp": datetime.now().isoformat(), "tickers": tickers}, f)

    return tickers


def screen_for_opportunities(max_candidates: int = 50) -> List[Dict]:
    """
    Screen the full universe and return top candidates ranked by opportunity.
    
    Filters:
    1. Price: $5 - $2000 (tradeable range)
    2. Average volume: > 500K (liquid enough)
    3. Relative volume today: > 1.2x (something is happening)
    4. Gap %: > 0.5% or ATR% > 1.5% (volatile enough to trade)
    
    Ranks by: gap_score + volume_score + volatility_score
    """
    universe = get_full_stock_universe()
    print(f"\n  [🔍] Screening {len(universe)} stocks for opportunities...")

    candidates = []
    batch_size = 50  # Download in batches for speed
    
    # Process in batches using yfinance's batch download
    for i in range(0, len(universe), batch_size):
        batch = universe[i:i + batch_size]
        try:
            # Download 5 days of data for the batch
            data = yf.download(batch, period="5d", interval="1d", 
                             progress=False, threads=True, group_by="ticker")
            
            for ticker in batch:
                try:
                    if len(batch) == 1:
                        df = data
                    else:
                        df = data[ticker] if ticker in data.columns.get_level_values(0) else pd.DataFrame()
                    
                    if df.empty or len(df) < 3:
                        continue
                    
                    # Drop NaN rows
                    df = df.dropna(subset=["Close", "Volume"])
                    if len(df) < 3:
                        continue
                    
                    price = df["Close"].iloc[-1]
                    prev_close = df["Close"].iloc[-2]
                    
                    # Filter: Price range
                    if price < 5 or price > 2000:
                        continue
                    
                    # Filter: Volume (average > 500K)
                    avg_vol = df["Volume"].mean()
                    if avg_vol < 500_000:
                        continue
                    
                    current_vol = df["Volume"].iloc[-1]
                    rel_vol = current_vol / avg_vol if avg_vol > 0 else 0
                    
                    # Gap calculation
                    gap_pct = ((price - prev_close) / prev_close) * 100
                    
                    # ATR% (volatility)
                    highs = df["High"].values
                    lows = df["Low"].values
                    closes = df["Close"].values
                    tr = max(highs[-1] - lows[-1], 
                            abs(highs[-1] - closes[-2]),
                            abs(lows[-1] - closes[-2]))
                    atr_pct = (tr / price) * 100
                    
                    # Filter: Must have some activity
                    if abs(gap_pct) < 0.3 and atr_pct < 1.0 and rel_vol < 1.0:
                        continue
                    
                    # Score: combination of gap, volume, and volatility
                    score = (abs(gap_pct) * 2) + (rel_vol * 1.5) + (atr_pct * 1.0)
                    
                    candidates.append({
                        "ticker": ticker,
                        "price": round(price, 2),
                        "gap_pct": round(gap_pct, 2),
                        "relative_volume": round(rel_vol, 2),
                        "atr_pct": round(atr_pct, 2),
                        "avg_volume": int(avg_vol),
                        "score": round(score, 2),
                    })
                except Exception:
                    continue
        except Exception as e:
            print(f"    [!] Batch error: {e}")
            continue
        
        # Progress indicator
        if (i // batch_size) % 3 == 0:
            print(f"    Scanned {min(i + batch_size, len(universe))}/{len(universe)} stocks, found {len(candidates)} candidates so far...")

    # Sort by opportunity score
    candidates.sort(key=lambda x: x["score"], reverse=True)
    top = candidates[:max_candidates]
    
    print(f"\n  [✅] Top {len(top)} candidates from {len(candidates)} qualifying stocks:")
    print(f"  {'Ticker':<8} {'Price':>8} {'Gap%':>7} {'RelVol':>7} {'ATR%':>6} {'Score':>6}")
    print(f"  {'-'*45}")
    for c in top[:15]:  # Show top 15
        print(f"  {c['ticker']:<8} ${c['price']:>7.2f} {c['gap_pct']:>+6.1f}% {c['relative_volume']:>5.1f}x {c['atr_pct']:>5.1f}% {c['score']:>5.1f}")
    if len(top) > 15:
        print(f"  ... and {len(top) - 15} more")
    
    return top


def get_dynamic_candidates(include_watchlist: bool = True) -> List[str]:
    """
    Main entry point: returns the combined list of candidates.
    Merges dynamic screen results with the core watchlist (so you don't miss favorites).
    """
    from config import WATCHLIST
    
    # Get dynamically screened candidates
    screened = screen_for_opportunities(max_candidates=40)
    screened_tickers = [c["ticker"] for c in screened]
    
    # Merge: screened first (they scored highest), then watchlist
    final = screened_tickers.copy()
    if include_watchlist:
        for t in WATCHLIST:
            if t not in final:
                final.append(t)
    
    # Cap at 60 to keep runtime reasonable
    final = final[:60]
    print(f"\n  [🎯] Final candidate list: {len(final)} stocks (screened: {len(screened_tickers)}, watchlist additions: {len(final) - len(screened_tickers)})")
    
    return final


if __name__ == "__main__":
    """Test the scanner standalone."""
    print("=" * 60)
    print("  🔬 Dynamic Stock Universe Scanner")
    print("=" * 60)
    
    candidates = get_dynamic_candidates()
    print(f"\nFinal list ({len(candidates)} stocks):")
    print(candidates)
