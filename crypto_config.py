"""
Configuration for Crypto & Gold Trading Agents
"""

# ─── Crypto Universe ─────────────────────────────────────────────────────────
# Scalping: High volume, tight spreads, volatile
SCALP_WATCHLIST = [
    "BTC-USD", "ETH-USD", "SOL-USD", "XRP-USD", "DOGE-USD",
    "ADA-USD", "AVAX-USD", "LINK-USD", "DOT-USD",
    "SHIB-USD", "ARB-USD", "OP-USD",
    "NEAR-USD", "FET-USD", "RENDER-USD", "INJ-USD",
]

# Long-term: Strong fundamentals, real utility, institutional interest
LONGTERM_WATCHLIST = [
    "BTC-USD", "ETH-USD", "SOL-USD", "LINK-USD", "AVAX-USD",
    "DOT-USD", "ADA-USD", "NEAR-USD", "RENDER-USD", "FET-USD",
    "INJ-USD", "APT-USD", "AAVE-USD", "UNI-USD", "MKR-USD",
    "XRP-USD", "ATOM-USD", "OP-USD", "ARB-USD", "TIA-USD",
]

# ─── Scalping Settings ───────────────────────────────────────────────────────
SCALP_RSI_PERIOD = 7            # Shorter RSI for quick moves
SCALP_RSI_OVERSOLD = 33
SCALP_RSI_OVERBOUGHT = 67
SCALP_EMA_FAST = 5
SCALP_EMA_SLOW = 13
SCALP_ATR_PERIOD = 7
SCALP_ATR_STOP = 0.8           # Tight stop — cut losers fast
SCALP_ATR_TARGET = 2.5         # Let winners run (optimized from 1.5)
SCALP_MIN_VOLUME_MULT = 1.3    # Volume confirmation threshold
SCALP_INTERVAL = "15m"         # 15-min candles
SCALP_PERIOD = "5d"            # 5 days of 15-min data

# ─── Long-Term Settings ──────────────────────────────────────────────────────
LT_RSI_PERIOD = 14
LT_RSI_OVERSOLD = 30
LT_RSI_OVERBOUGHT = 75         # Crypto trends longer, allow higher RSI
LT_EMA_SHORT = 21
LT_EMA_MID = 50
LT_EMA_LONG = 200
LT_ATR_PERIOD = 14
LT_ATR_STOP = 2.0
LT_ATR_TARGET = 4.0            # Wider targets for swing/long-term
LT_INTERVAL = "1d"             # Daily candles
LT_PERIOD = "6mo"              # 6 months of data
LT_MIN_MARKET_CAP_RANK = 100   # Top 100 coins only
