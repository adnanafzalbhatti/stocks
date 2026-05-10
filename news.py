"""
News Sentiment Module
Fetches recent news and provides a simple sentiment score.
"""

import os
import requests
from datetime import datetime, timedelta
from dotenv import load_dotenv
from config import NEWS_LOOKBACK_HOURS, NEWS_SENTIMENT_THRESHOLD

load_dotenv()

NEWS_API_KEY = os.getenv("NEWS_API_KEY", "")

# Simple keyword-based sentiment (no ML dependency needed)
POSITIVE_WORDS = {
    "surge", "soar", "jump", "rally", "beat", "upgrade", "bullish", "growth",
    "record", "profit", "gain", "boost", "strong", "breakout", "momentum",
    "outperform", "buy", "positive", "up", "high", "revenue", "earnings beat",
}
NEGATIVE_WORDS = {
    "crash", "plunge", "drop", "fall", "miss", "downgrade", "bearish", "loss",
    "decline", "weak", "selloff", "sell-off", "cut", "layoff", "investigate",
    "fraud", "negative", "down", "low", "warning", "debt", "bankrupt",
}


def get_news_sentiment(ticker: str) -> dict:
    """
    Fetch news for a ticker and return sentiment analysis.
    Returns: {"score": float, "articles": int, "headline": str}
    """
    if not NEWS_API_KEY:
        return {"score": 0, "articles": 0, "headline": "No API key configured"}

    try:
        from_date = (datetime.now() - timedelta(hours=NEWS_LOOKBACK_HOURS)).strftime("%Y-%m-%d")
        url = "https://newsapi.org/v2/everything"
        params = {
            "q": ticker,
            "from": from_date,
            "sortBy": "publishedAt",
            "language": "en",
            "pageSize": 10,
            "apiKey": NEWS_API_KEY,
        }
        resp = requests.get(url, params=params, timeout=10)
        data = resp.json()

        if data.get("status") != "ok":
            return {"score": 0, "articles": 0, "headline": "API error"}

        articles = data.get("articles", [])
        if not articles:
            return {"score": 0, "articles": 0, "headline": "No recent news"}

        # Score each article
        total_score = 0
        for article in articles:
            text = f"{article.get('title', '')} {article.get('description', '')}".lower()
            pos = sum(1 for w in POSITIVE_WORDS if w in text)
            neg = sum(1 for w in NEGATIVE_WORDS if w in text)
            total_score += pos - neg

        # Normalize
        normalized = total_score / max(len(articles), 1)
        top_headline = articles[0].get("title", "")[:80]

        return {
            "score": round(normalized, 2),
            "articles": len(articles),
            "headline": top_headline,
        }

    except Exception as e:
        return {"score": 0, "articles": 0, "headline": f"Error: {str(e)[:50]}"}
