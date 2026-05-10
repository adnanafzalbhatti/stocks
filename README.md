# Day Trading Signal Agent

An automated Python agent that scans the market and delivers actionable **buy/sell signals** at 9:30 AM daily, optimized for day trading the 9 AM – 11 AM window.

## Features

- **Pre-market gap & volume scanner** – identifies stocks with unusual activity
- **Technical indicator analysis** – RSI, MACD, VWAP, EMA crossovers, ATR
- **News sentiment check** – uses free news APIs to gauge market mood
- **Risk management** – calculates entry, stop-loss, and target prices
- **Email alerts** – sends a formatted signal report at 9:30 AM

## Quick Start

1. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

2. **Configure environment**
   ```bash
   cp .env.example .env
   # Edit .env with your email and API keys
   ```

3. **Run once (immediate signals)**
   ```bash
   python agent.py
   ```

4. **Run scheduler (daily at 9:30 AM)**
   ```bash
   python main.py
   ```

## Configuration

Edit `config.py` to customize:
- Stock watchlist / scan universe
- Indicator thresholds
- Signal strength requirements
- Trading hours

## Disclaimer

This tool is for **educational purposes only**. Paper trade and validate signals before using real money. Past performance does not guarantee future results.
