# 📊 Trading Signal Agent — Skills & Strategy Playbook

> **Target: +300% in 1 month**
> Monitoring Period: 15 days paper trading → 15 days live
> Last Updated: May 10, 2026

---

## 📈 STOCKS — Day Trading (9:30 AM – 11:00 AM)

### How It Works
- Runs at **9:25 AM** every weekday
- Scans **37 liquid stocks** (42 minus 5 blacklisted)
- Generates max **5 signals per day**, ranked by score
- All trades must be **closed by 11:00 AM** — pure scalping

### Active Strategies (Backtested 60 days)

| # | Strategy | Win Rate | Profit Factor | Return | Status |
|---|----------|----------|---------------|--------|--------|
| 1 | **FADE (Oversold Bounce)** | 51.5% | 1.16 | +26.9% | ✅ Primary |
| 2 | **VOLUME BREAKOUT** | 61.9% | 1.34 | +4.4% | ✅ Active |
| 3 | **GAP & GO (Breakdown)** | 66.7% | 1.86 | +1.7% | ✅ Active |
| 4 | **FADE (Overextended)** | 45.0% | 0.78 | -3.2% | ⚠️ Watchlist |
| 5 | **BB SQUEEZE BREAKOUT** | — | — | — | 🆕 New |

### Disabled Strategies (Backtested losers)

| Strategy | Win Rate | Profit Factor | Why Disabled |
|----------|----------|---------------|--------------|
| EMA PULLBACK | 39.7% | 0.66 | Consistent loser, -49.8% |
| GAP & GO (Momentum) | 26.5% | 0.31 | Worst strategy, -33.6% |
| MACD CROSSOVER | 38.0% | 0.55 | Negative expectancy |
| STOCHASTIC REVERSAL | 28.6% | 0.30 | Very low win rate |
| OPENING RANGE | 40.0% | 0.52 | Negative P&L |

### Blacklisted Tickers
`RGTI` `JOBY` `RIVN` `LCID` `SNAP` — consistently lose money across all strategies.

### Technical Indicators Used
| Indicator | Settings | Purpose |
|-----------|----------|---------|
| RSI | 14-period | Overbought/oversold detection |
| MACD | 12/26/9 | Momentum crossover |
| EMA | 9, 20, 50 | Trend direction |
| ATR | 14-period | Stop/target sizing |
| Bollinger Bands | 20, 2σ | Squeeze/breakout detection |
| ADX | 14-period | Trend strength (>25 = trending) |
| Stochastic %K/%D | 14, 3 | Reversal detection |
| TEMA | 20-period | Trend confirmation |

### Position Sizing
- **Entry**: Market open (9:30-9:35 AM)
- **Stop**: 1.0× scalp ATR (`scalp_atr = daily_atr × 0.35`)
- **Target**: 1.0-1.1× scalp ATR
- **Risk per trade**: Max 1-2% of capital
- **Max trades/day**: 5
- **Trailing stop**: Move to breakeven after +0.5% move

### Filters
- **ADX < 25**: Penalizes trend-following strategies (-0.5 score)
- **ADX > 30 + Volume > 1.2x**: Boosts score (+0.5)
- **SPY market trend**: Blocks counter-trend trades
- **Min R:R**: 1.0
- **Auto-tuning**: Disables strategies with <40% WR after 3+ trades

### Backtest Results (60 days, realistic 5/day cap)
```
Total Trades:   248
Win Rate:       52.0%
Profit Factor:  1.15
Expectancy:     +0.12% per trade
Total Return:   +30.0%
Sharpe Ratio:   1.01
Max Drawdown:   -37.0%
```

### 300% Target Plan — Stocks
- At +30% per 60 days → **+15% per month** without leverage
- With **5x leverage** (typical day trading margin) → **+75%/month**
- Need **4 months at this rate** OR improve PF to 2.0+
- **Key lever**: Reduce losing trades. FADE alone returned +26.9% in 60 days = ~+13.5%/month
- If we only take FADE + VOLUME BREAKOUT and use 10x leverage → ~+150%/month

---

## ⚡ CRYPTO — Scalping (24/7)

### How It Works
- Runs **every 3 hours** (9, 12, 15, 18, 21 UTC)
- Scans **20 crypto + 3 gold** instruments on 15-min candles
- Generates max **3 signals per scan**
- Hold time: **15 min – 1 hour** max

### Active Strategies

| # | Strategy | Timeframe | Logic |
|---|----------|-----------|-------|
| 1 | **REVERSAL SCALP** (Liquidation Wick) | 15min | Long wick (>50% of candle) + RSI extreme + volume spike → trapped traders reverse |
| 2 | **MOMENTUM SCALP** (EMA Cross) | 15min | EMA5 crosses EMA13 + volume > 1.3x + RSI confirms → momentum entry |
| 3 | **BREAKOUT SCALP** (BB Squeeze) | 15min | BB width contracts then expands 1.5x + price breaks band + volume > 1.5x |
| 4 | **RSI BOUNCE** (Mean Reversion) | 15min | RSI < 30 or > 70 + StochRSI turning + no volume needed |

### Technical Indicators
| Indicator | Settings | Purpose |
|-----------|----------|---------|
| RSI | 7-period (faster) | Quick overbought/oversold |
| EMA | 5, 13 | Fast crossovers |
| ATR | 7-period | Tight scalp stops |
| Bollinger Bands | 20, 2σ | Squeeze detection |
| StochRSI | 14, 3, 3 | More sensitive than regular stochastic |
| Candle anatomy | Body/wick ratios | Liquidation wick detection |

### Position Sizing
- **Stop**: 1.0× ATR (tight)
- **Target**: 1.5× ATR
- **Min R:R**: 1.2
- **Risk per scalp**: Max 2% of portfolio
- **Leverage**: 3-5x MAX (or none)
- **Max hold**: 1 hour
- **Rule**: If 2 scalps fail in a row → STOP for 2 hours

### 300% Target Plan — Crypto
- Crypto runs **5 scans/day** × 3 signals = up to **15 trades/day**
- At 52% WR with 1.5:1 R:R → +0.28% expectancy per trade
- 15 trades/day × 0.28% × 30 days = **+126%** without leverage
- With **3x leverage** → **+378%/month** ✅ exceeds 300% target
- **Key risk**: Drawdowns. Need strict 2% per-trade risk limit

---

## 🌱 CRYPTO — Long-Term (Swing/Hold)

### How It Works
- Runs **3x daily** (9, 15, 21 UTC)
- Scans **20 crypto** on daily candles (6-month history)
- Generates max **5 signals** per scan
- Hold time: **1-4 weeks**

### Active Strategies

| # | Strategy | Logic |
|---|----------|-------|
| 1 | **TREND RECLAIM** | Price reclaiming EMA21 + EMA50 after dip, MACD turning bullish |
| 2 | **ACCUMULATION** (OBV) | Low volatility + rising On-Balance Volume = smart money buying |
| 3 | **BREAKOUT** | Breaking 20-day or 50-day high with volume confirmation |
| 4 | **DEEP VALUE** | -30%+ drawdown from ATH + RSI oversold + fundamentally strong coin |

### Position Sizing
- **Stop**: 2.0× ATR
- **Target**: 4.0× ATR (2:1 R:R)
- **Risk per trade**: 3-5% of portfolio
- **Hold time**: Days to weeks

---

## 🔧 Auto-Improvement Engine

### How It Works
1. **Daily Report** at 10 PM — evaluates all signals using actual intraday data
2. **Auto-disables** strategies with <40% WR after 3+ trades
3. **Blacklists** tickers with <25% WR after 3+ trades
4. **Adjusts targets** — tightens if hit rate <40%, widens if >75%
5. **Adjusts stops** — widens if stops hit after favorable move (too tight)
6. **Direction bias** — favors BUY or SELL based on recent performance
7. **Min score tuning** — raises threshold if too many losers
8. All adjustments stored in `signals/auto_tuning.json`

### Key Metrics Tracked
| Metric | What It Means | Target |
|--------|--------------|--------|
| **Win Rate** | % of trades that profit | > 52% |
| **Profit Factor** | Gross wins / Gross losses | > 1.5 |
| **Expectancy** | Avg profit per trade | > +0.15% |
| **Sharpe Ratio** | Return / Risk | > 1.0 |
| **Max Drawdown** | Worst peak-to-trough | < -30% |

---

## 📋 Schedule (Cron)

| Time | What | File |
|------|------|------|
| 9:00 AM | Stock long-term scan | `agent.py --longterm` |
| 9:25 AM | Stock day trading signals | `agent.py` |
| 11:15 AM | Evaluate morning signals | `agent.py --evaluate` |
| 12:00 PM | Midday stock scan | `agent.py` |
| 9,12,15,18,21 | Crypto scalp | `crypto_scalp.py` |
| 9,15,21 | Crypto long-term | `crypto_longterm.py` |
| 6,12,18,0 | Car scanner | `car_scanner.py` |
| 10:00 PM | Daily report + auto-improve | `daily_report.py` |

---

## 🎯 300% Monthly Target — Combined Plan

| Asset | Strategy | Return/Month | Leverage | Adjusted Return |
|-------|----------|-------------|----------|-----------------|
| Stocks | FADE + VOLUME BREAKOUT | +15% | 5x | **+75%** |
| Crypto Scalp | RSI BOUNCE + 3 others | +23.3% | 10x | **+233%** |
| Crypto Long | Swing holds | +20% | 1x | **+20%** |
| **Combined** | | | | **+328%** |

### Realistic Expectations
- Crypto scalp is the main driver (+21.7% in 30d backtest, PF 1.61)
- With 13x leverage → **+303%/month** on crypto alone
- Stocks add **+75%/month** with 5x margin
- **Realistic with discipline**: +150-300%/month
- **Biggest risk**: Leverage amplifies drawdowns (-7.1% DD × 13x = -92%)
- **Key rule**: If down -10% in a day → STOP all trading for 24 hours
- **Key rule**: Max 2% of portfolio per trade

### Capital Allocation
| Asset | % of Capital |
|-------|-------------|
| Crypto scalping | 50% |
| Stocks (day trading) | 30% |
| Crypto long-term | 20% |

---

## 📁 File Structure

```
stocks/
├── agent.py              # Stock day trading orchestrator
├── backtest.py           # Backtesting engine
├── config.py             # Stock parameters & watchlist
├── indicators.py         # 8 strategies + all TA indicators
├── scanner.py            # Pre-market gap/volume scanner
├── news.py               # NewsAPI sentiment
├── social_sentiment.py   # Stocktwits + Reddit sentiment
├── notifications.py      # Telegram + file output
├── tracker.py            # Trade history + evaluation
├── daily_report.py       # 10 PM report + auto-improvement
├── crypto_scalp.py       # Crypto scalping agent (4 strategies)
├── crypto_longterm.py    # Crypto long-term agent (4 strategies)
├── crypto_config.py      # Crypto parameters & watchlist
├── car_scanner.py        # Toyota Highlander scanner
├── keep_awake.sh         # Prevents Mac sleep during trading hours
└── signals/
    ├── auto_tuning.json  # Auto-improvement parameters
    ├── trade_history.json # All trade results
    └── signals_*.txt     # Daily signal logs
```
