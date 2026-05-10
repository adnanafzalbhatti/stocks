"""
Social Sentiment Scraper v2
Monitors trader sentiment from multiple FREE sources:
1. Stocktwits API (free, no key needed — primary source)
2. Reddit (r/wallstreetbets, r/stocks, r/cryptocurrency — free JSON API)
3. RapidAPI Twitter (cheap backup, needs key)

No Nitter needed — all sources work reliably.
"""

import os
import re
import requests
from datetime import datetime, timedelta
from typing import Optional
from dotenv import load_dotenv

load_dotenv()

RAPIDAPI_KEY = os.getenv("RAPIDAPI_KEY", "")

# ═══════════════════════════════════════════════════════════════════════════════
# SENTIMENT KEYWORDS
# ═══════════════════════════════════════════════════════════════════════════════

BULLISH_KEYWORDS = {
    "long", "buy", "bullish", "moon", "pump", "breakout", "accumulate",
    "support holding", "higher low", "oversold bounce", "dip buy",
    "calls", "green", "rip", "send it", "lfg", "all time high",
    "target hit", "next leg up", "reversal", "bottom in", "loading",
    "rocket", "squeeze", "run", "gap up", "strong",
}

BEARISH_KEYWORDS = {
    "short", "sell", "bearish", "dump", "breakdown", "distribute",
    "resistance reject", "lower high", "overbought", "puts",
    "red", "flush", "rug", "dead cat", "head shoulders",
    "next leg down", "top in", "unloading", "crash", "capitulation",
    "gap down", "weak", "fade", "tank", "drill",
}

# Ticker name mappings for search
TICKER_ALIASES = {
    "BTC-USD": ["btc", "bitcoin", "$btc"],
    "ETH-USD": ["eth", "ethereum", "$eth"],
    "SOL-USD": ["sol", "solana", "$sol"],
    "XRP-USD": ["xrp", "ripple", "$xrp"],
    "DOGE-USD": ["doge", "dogecoin", "$doge"],
    "ADA-USD": ["ada", "cardano", "$ada"],
    "AVAX-USD": ["avax", "avalanche", "$avax"],
    "LINK-USD": ["link", "chainlink", "$link"],
    "DOT-USD": ["dot", "polkadot", "$dot"],
    "MATIC-USD": ["matic", "polygon", "$matic"],
    "GC=F": ["gold", "xau", "$gold"],
    "GLD": ["gold", "gld", "$gld"],
    "IAU": ["gold", "iau"],
}

# Reddit subreddits by category
REDDIT_SUBS = {
    "stock": ["wallstreetbets", "stocks", "daytrading", "options"],
    "crypto": ["cryptocurrency", "bitcoin", "ethtrader", "altcoin"],
    "gold": ["gold", "silverbugs", "wallstreetsilver"],
}


def _get_stocktwits(ticker: str, max_messages: int = 20) -> list:
    """
    Get recent messages from Stocktwits (FREE, no API key needed).
    This is our primary sentiment source.
    """
    # Convert ticker format for Stocktwits
    symbol = ticker.replace("-USD", ".X").replace("=F", "")
    if symbol == "GC":
        symbol = "GLD"

    messages = []
    try:
        url = f"https://api.stocktwits.com/api/2/streams/symbol/{symbol}.json"
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json",
            "Referer": "https://stocktwits.com/",
        }
        resp = requests.get(url, headers=headers, timeout=10)
        if resp.status_code == 429:
            # Rate limited — wait briefly won't help, just skip
            return []
        if resp.status_code != 200:
            return []

        data = resp.json()
        for msg in data.get("messages", [])[:max_messages]:
            body = msg.get("body", "")
            # Stocktwits has built-in sentiment labels!
            entities = msg.get("entities", {})
            st_sentiment = entities.get("sentiment", {}).get("basic") if entities else None
            messages.append({
                "text": body,
                "sentiment_label": st_sentiment,  # "Bullish" or "Bearish" or None
                "source": "stocktwits",
                "user": msg.get("user", {}).get("username", ""),
            })
        return messages
    except Exception:
        return []


def _get_reddit_posts(ticker: str, category: str = "stock", limit: int = 15) -> list:
    """
    Get recent Reddit posts mentioning the ticker (FREE, no key needed).
    """
    subs = REDDIT_SUBS.get(category, ["stocks"])
    messages = []

    search_term = ticker.split("-")[0].split("=")[0]  # Clean ticker

    for sub in subs[:2]:  # Limit to 2 subs to avoid rate limit
        try:
            url = f"https://www.reddit.com/r/{sub}/search.json"
            params = {
                "q": search_term,
                "sort": "new",
                "t": "day",
                "limit": limit,
                "restrict_sr": "true",
            }
            headers = {"User-Agent": "StockSignalBot/1.0"}
            resp = requests.get(url, headers=headers, params=params, timeout=8)
            if resp.status_code != 200:
                continue

            data = resp.json()
            posts = data.get("data", {}).get("children", [])
            for post in posts:
                pdata = post.get("data", {})
                title = pdata.get("title", "")
                selftext = pdata.get("selftext", "")[:300]
                text = f"{title} {selftext}".strip()
                if text:
                    messages.append({
                        "text": text,
                        "sentiment_label": None,
                        "source": f"r/{sub}",
                        "user": pdata.get("author", ""),
                        "score": pdata.get("score", 0),
                    })
        except Exception:
            continue

    return messages


def _get_rapidapi_tweets(ticker: str, max_tweets: int = 10) -> list:
    """Backup: Use RapidAPI Twitter search endpoint."""
    if not RAPIDAPI_KEY:
        return []

    search_term = f"${ticker.split('-')[0].split('=')[0]}"
    try:
        url = "https://twitter-api45.p.rapidapi.com/search.php"
        params = {"query": search_term, "search_type": "Latest"}
        headers = {
            "X-RapidAPI-Key": RAPIDAPI_KEY,
            "X-RapidAPI-Host": "twitter-api45.p.rapidapi.com"
        }
        resp = requests.get(url, headers=headers, params=params, timeout=10)
        if resp.status_code != 200:
            return []

        data = resp.json()
        messages = []
        for tweet in data.get("timeline", [])[:max_tweets]:
            text = tweet.get("text", "")
            if text:
                messages.append({
                    "text": text,
                    "sentiment_label": None,
                    "source": "x/twitter",
                    "user": tweet.get("screen_name", ""),
                })
        return messages
    except Exception:
        return []


def _score_message(msg: dict, ticker: str) -> dict:
    """Score a single message for sentiment."""
    text_lower = msg["text"].lower()

    # If Stocktwits already labeled it, use that as strong signal
    if msg.get("sentiment_label") == "Bullish":
        return {"relevant": True, "score": 1.5, "text": msg["text"][:150], "source": msg["source"]}
    elif msg.get("sentiment_label") == "Bearish":
        return {"relevant": True, "score": -1.5, "text": msg["text"][:150], "source": msg["source"]}

    # Keyword scoring
    bull_count = sum(1 for w in BULLISH_KEYWORDS if w in text_lower)
    bear_count = sum(1 for w in BEARISH_KEYWORDS if w in text_lower)

    # Price targets suggest conviction
    if re.search(r'\$[\d,]+k?|\d+k target|\d+x', text_lower):
        bull_count += 0.5

    # Emojis/slang
    if any(e in msg["text"] for e in ["🚀", "💎", "🙌", "📈", "🟢"]):
        bull_count += 0.5
    if any(e in msg["text"] for e in ["💀", "🔻", "📉", "🔴", "⚠️"]):
        bear_count += 0.5

    score = bull_count - bear_count
    if score == 0:
        return {"relevant": False, "score": 0}

    # Boost highly-upvoted Reddit posts
    if msg.get("score", 0) > 50:
        score *= 1.5

    return {
        "relevant": True,
        "score": score,
        "text": msg["text"][:150],
        "source": msg["source"],
    }


def get_social_sentiment(ticker: str, category: str = "stock") -> dict:
    """
    Get aggregated social sentiment for a ticker from multiple free sources.

    Args:
        ticker: Stock/crypto ticker (e.g., "TSLA", "BTC-USD", "GC=F")
        category: "stock", "crypto", or "gold"

    Returns:
        {
            "score": float (-5 to +5 scale),
            "bullish_tweets": int,
            "bearish_tweets": int,
            "total_relevant": int,
            "top_signal": str,
            "accounts_checked": int,
            "consensus": str ("BULLISH", "BEARISH", "MIXED", "NO DATA")
        }
    """
    print(f"  [🐦] Social sentiment for {ticker}...", end=" ")

    all_messages = []

    # Source 1: Stocktwits (primary — free, reliable)
    st_msgs = _get_stocktwits(ticker)
    all_messages.extend(st_msgs)

    # Source 2: Reddit
    reddit_msgs = _get_reddit_posts(ticker, category)
    all_messages.extend(reddit_msgs)

    # Source 3: RapidAPI Twitter (if key available)
    if RAPIDAPI_KEY:
        x_msgs = _get_rapidapi_tweets(ticker)
        all_messages.extend(x_msgs)

    if not all_messages:
        print("no data from any source")
        return {
            "score": 0,
            "bullish_tweets": 0,
            "bearish_tweets": 0,
            "total_relevant": 0,
            "top_signal": "No social data available",
            "accounts_checked": 0,
            "consensus": "NO DATA",
        }

    # Score all messages
    scored = []
    for msg in all_messages:
        result = _score_message(msg, ticker)
        if result["relevant"]:
            scored.append(result)

    if not scored:
        print(f"found {len(all_messages)} posts but none with clear sentiment")
        return {
            "score": 0,
            "bullish_tweets": 0,
            "bearish_tweets": 0,
            "total_relevant": 0,
            "top_signal": "Posts found but no clear direction",
            "accounts_checked": len(all_messages),
            "consensus": "MIXED",
        }

    # Aggregate
    total_score = sum(s["score"] for s in scored)
    bullish = sum(1 for s in scored if s["score"] > 0)
    bearish = sum(1 for s in scored if s["score"] < 0)
    normalized = max(-5, min(5, total_score / max(len(scored), 1) * 2))

    # Find strongest signal
    top = max(scored, key=lambda x: abs(x["score"]))
    top_signal = f"[{top['source']}] {top['text']}"

    if normalized > 1:
        consensus = "BULLISH"
    elif normalized < -1:
        consensus = "BEARISH"
    else:
        consensus = "MIXED"

    sources = set(m.get("source", "") for m in all_messages)
    print(f"{consensus} ({bullish}📈/{bearish}📉 from {len(all_messages)} posts via {', '.join(sources)})")

    return {
        "score": round(normalized, 2),
        "bullish_tweets": bullish,
        "bearish_tweets": bearish,
        "total_relevant": len(scored),
        "top_signal": top_signal[:200],
        "accounts_checked": len(all_messages),
        "consensus": consensus,
    }


def get_market_buzz() -> dict:
    """
    Get overall market buzz — what tickers are trending on Stocktwits + Reddit.
    """
    print("  [🐦] Checking Stocktwits/Reddit trending...")
    trending = {}

    try:
        url = "https://api.stocktwits.com/api/2/trending/symbols.json"
        headers = {"User-Agent": "Mozilla/5.0"}
        resp = requests.get(url, headers=headers, timeout=8)
        if resp.status_code == 200:
            data = resp.json()
            for sym in data.get("symbols", [])[:20]:
                ticker = sym.get("symbol", "")
                trending[ticker] = {
                    "mentions": sym.get("watchlist_count", 0),
                    "title": sym.get("title", ""),
                }
    except Exception:
        pass

    # Also check Reddit WSB for hot tickers
    try:
        url = "https://www.reddit.com/r/wallstreetbets/hot.json?limit=25"
        headers = {"User-Agent": "StockSignalBot/1.0"}
        resp = requests.get(url, headers=headers, timeout=8)
        if resp.status_code == 200:
            data = resp.json()
            for post in data.get("data", {}).get("children", []):
                title = post.get("data", {}).get("title", "")
                cashtags = re.findall(r'\$([A-Z]{2,5})', title)
                bare_tickers = re.findall(r'\b([A-Z]{3,5})\b', title)
                for tag in cashtags + bare_tickers:
                    if tag in trending:
                        trending[tag]["mentions"] = trending[tag].get("mentions", 0) + 1
                    else:
                        trending[tag] = {"mentions": 1, "title": title[:60]}
    except Exception:
        pass

    # Filter out common words that look like tickers
    noise = {"THE", "AND", "FOR", "ARE", "BUT", "NOT", "YOU", "ALL", "CAN",
             "HER", "WAS", "ONE", "OUR", "OUT", "HAS", "HIS", "HOW", "MAN",
             "NEW", "NOW", "OLD", "SEE", "WAY", "WHO", "BOY", "DID", "GET",
             "HIM", "LET", "SAY", "SHE", "TOO", "USE", "DAD", "MOM", "ITS",
             "JUST", "LIKE", "DONT", "THIS", "THAT", "WHAT", "WITH", "HAVE",
             "FROM", "THEY", "BEEN", "SOME", "THAN", "THEM", "VERY", "WHEN",
             "WILL", "EACH", "MAKE", "INTO", "YEAR", "LONG", "OVER", "SUCH",
             "WSB", "IMO", "YOLO", "FYI", "PSA", "TIL", "EDIT"}
    trending = {k: v for k, v in trending.items() if k not in noise}

    sorted_trending = sorted(trending.items(), key=lambda x: x[1].get("mentions", 0), reverse=True)
    return dict(sorted_trending[:15])


if __name__ == "__main__":
    print("=" * 60)
    print("  Social Sentiment Scraper v2 — Test Run")
    print("=" * 60)

    print("\n--- Stock: NVDA ---")
    result = get_social_sentiment("NVDA", "stock")
    print(f"  Score: {result['score']}, Consensus: {result['consensus']}")
    print(f"  Top signal: {result['top_signal'][:100]}")

    print("\n--- Stock: TSLA ---")
    result = get_social_sentiment("TSLA", "stock")
    print(f"  Score: {result['score']}, Consensus: {result['consensus']}")
    print(f"  Top signal: {result['top_signal'][:100]}")

    print("\n--- Crypto: BTC ---")
    result = get_social_sentiment("BTC-USD", "crypto")
    print(f"  Score: {result['score']}, Consensus: {result['consensus']}")
    print(f"  Top signal: {result['top_signal'][:100]}")

    print("\n--- Gold ---")
    result = get_social_sentiment("GC=F", "gold")
    print(f"  Score: {result['score']}, Consensus: {result['consensus']}")
    print(f"  Top signal: {result['top_signal'][:100]}")

    print("\n--- Market Buzz ---")
    buzz = get_market_buzz()
    if buzz:
        print("  Trending tickers:")
        for ticker, data in list(buzz.items())[:10]:
            print(f"    ${ticker}: {data.get('mentions', 0)} mentions — {data.get('title', '')[:50]}")
    else:
        print("  No trending data")
