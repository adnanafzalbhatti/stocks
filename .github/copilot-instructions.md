# Day Trading Signal Agent

## Project Overview
A Python-based automated agent that analyzes stocks and sends buy/sell signals at 9:30 AM daily for day trading between 9 AM - 11 AM.

## Tech Stack
- Python 3.10+
- yfinance for market data
- pandas/numpy for data analysis
- ta (technical analysis library) for indicators
- schedule for job scheduling
- requests for news API
- smtplib for email notifications

## Key Indicators Used
- RSI (Relative Strength Index)
- MACD (Moving Average Convergence Divergence)
- VWAP (Volume Weighted Average Price)
- EMA (9, 20, 50)
- Pre-market volume and gap analysis
- ATR (Average True Range) for stop-loss calculation

## Running
- Configure `.env` with API keys and email settings
- Run `python main.py` to start the scheduler
- Run `python agent.py` to get signals immediately
