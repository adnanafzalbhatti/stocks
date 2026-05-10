"""
Configuration for the Day Trading Signal Agent.
Adjust thresholds, watchlist, and parameters here.
"""

# ─── Stock Universe ───────────────────────────────────────────────────────────
# These are liquid, volatile stocks good for day trading.
# The scanner will also dynamically find pre-market movers.
WATCHLIST = [
    # Mega caps
    "AAPL", "MSFT", "NVDA", "TSLA", "AMD", "META", "AMZN", "GOOGL",
    "NFLX", "SPY", "QQQ",
    # High-volatility day trading favorites
    "SOFI", "PLTR", "NIO", "BAC", "COIN", "MARA", "RIOT",
    "SNAP", "UBER", "ABNB", "PYPL",
    # Additional volatile stocks for more signals
    "SMCI", "RIVN", "LCID", "HOOD", "RBLX", "DKNG", "AFRM",
    "PATH", "ROKU", "CRWD", "ENPH", "SHOP", "MU", "ARM",
    "MSTR", "IONQ", "RGTI", "SOUN", "JOBY", "DNA",
]

# ─── Technical Indicator Thresholds ──────────────────────────────────────────
RSI_OVERSOLD = 35          # Buy zone
RSI_OVERBOUGHT = 65        # Sell zone
RSI_PERIOD = 14

MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9

EMA_SHORT = 9
EMA_MID = 20
EMA_LONG = 50

ATR_PERIOD = 14
ATR_STOP_MULTIPLIER = 1.5  # Stop-loss = entry - ATR * multiplier
ATR_TARGET_MULTIPLIER = 2.5  # Target = entry + ATR * multiplier

# Bollinger Bands
BB_PERIOD = 20
BB_STD_DEV = 2
BB_SQUEEZE_THRESHOLD = 0.04  # BW < 4% = squeeze

# ADX (trend strength)
ADX_PERIOD = 14
ADX_TREND_THRESHOLD = 25    # ADX > 25 = trending, < 25 = choppy

# Stochastic Oscillator
STOCH_K = 14
STOCH_D = 3
STOCH_OVERSOLD = 20
STOCH_OVERBOUGHT = 80

# Triple EMA (TEMA)
TEMA_PERIOD = 20

# ─── Volume & Gap Filters ────────────────────────────────────────────────────
MIN_RELATIVE_VOLUME = 1.2   # Current volume must be 1.2x avg to qualify
MIN_GAP_PERCENT = 0.5       # Minimum gap up/down % to be interesting
MAX_GAP_PERCENT = 8.0       # Skip stocks gapping too much (risky)

# ─── Signal Scoring ─────────────────────────────────────────────────────────
# Each indicator contributes a score. Min score to generate a signal:
MIN_SIGNAL_SCORE = 2        # Out of max ~7

# ─── Trading Window ─────────────────────────────────────────────────────────
SIGNAL_TIME = "09:30"       # When to run the analysis (HH:MM, market time)
MARKET_OPEN = "09:30"
MARKET_CLOSE = "11:00"      # We only trade the first 1.5 hours

# ─── Data Settings ───────────────────────────────────────────────────────────
LOOKBACK_DAYS = 60          # Days of historical data for indicator calculation
INTRADAY_INTERVAL = "5m"    # 5-minute candles for intraday analysis
DAILY_INTERVAL = "1d"       # Daily candles for swing context

# ─── News Settings ───────────────────────────────────────────────────────────
NEWS_LOOKBACK_HOURS = 12    # Check news from last 12 hours
NEWS_SENTIMENT_THRESHOLD = 0.3  # Positive sentiment score to boost signal

# ─── Stock Long-Term Watchlist ───────────────────────────────────────────────
LONGTERM_STOCK_WATCHLIST = [
    "AAPL", "MSFT", "NVDA", "TSLA", "AMD", "META", "AMZN", "GOOGL",
    "NFLX", "PLTR", "COIN", "SOFI", "UBER", "ABNB", "PYPL",
    "SPY", "QQQ", "V", "JPM", "COST", "LLY", "AVGO", "CRM",
]
