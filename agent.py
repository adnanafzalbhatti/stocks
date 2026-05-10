"""
Day Trading Signal Agent
Main analysis engine that orchestrates scanning, analysis, and notifications.
"""

from datetime import datetime
from scanner import get_stock_data, scan_premarket_movers, get_candidates
from indicators import compute_indicators, analyze_stock
from news import get_news_sentiment
from social_sentiment import get_social_sentiment, get_market_buzz
from notifications import notify
from config import MIN_SIGNAL_SCORE, NEWS_SENTIMENT_THRESHOLD
from tracker import record_signals, evaluate_signals, get_strategy_adjustments, get_performance_report
from daily_report import get_active_adjustments


def run_agent():
    """Run the full signal generation pipeline."""
    print(f"\n{'='*60}")
    print(f"  🤖 Day Trading Agent - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*60}\n")

    # Step 1: Scan for pre-market movers
    print("[1/4] Scanning pre-market movers...")
    movers = scan_premarket_movers()
    print(f"  Found {len(movers)} stocks with significant gaps")
    for m in movers[:5]:
        print(f"    {m['ticker']}: {m['gap_pct']:+.1f}% gap, {m['relative_volume']:.1f}x volume")

    # Step 2: Get candidates
    print("\n[2/4] Building candidate list...")
    candidates = get_candidates()
    print(f"  Analyzing {len(candidates)} stocks")

    # Step 3: Analyze each candidate
    print("\n[3/4] Running technical analysis...")
    signals = []
    for ticker in candidates:
        print(f"  Analyzing {ticker}...", end=" ")
        df = get_stock_data(ticker, period="3mo", interval="1d")
        if df.empty:
            print("no data")
            continue

        signal = analyze_stock(df, ticker)
        if signal:
            # Boost/penalize with news sentiment
            news = get_news_sentiment(ticker)
            signal["news_score"] = news["score"]
            signal["news_headline"] = news["headline"]

            # Social sentiment from X
            social = get_social_sentiment(ticker, "stock")
            signal["social_score"] = social["score"]
            signal["social_consensus"] = social["consensus"]

            # Adjust score based on news
            if news["score"] >= NEWS_SENTIMENT_THRESHOLD and signal["signal"] == "BUY":
                signal["score"] += 0.5
                signal["reasons"].append(f"Positive news sentiment ({news['score']:.1f})")
            elif news["score"] <= -NEWS_SENTIMENT_THRESHOLD and signal["signal"] == "SELL":
                signal["score"] += 0.5
                signal["reasons"].append(f"Negative news sentiment ({news['score']:.1f})")

            # Adjust score based on social sentiment
            if social["score"] > 1 and signal["signal"] == "BUY":
                signal["score"] += 1.0
                signal["reasons"].append(f"🐦 X traders {social['consensus']} ({social['bullish_tweets']} bullish tweets)")
            elif social["score"] < -1 and signal["signal"] == "SELL":
                signal["score"] += 1.0
                signal["reasons"].append(f"🐦 X traders {social['consensus']} ({social['bearish_tweets']} bearish tweets)")
            elif social["consensus"] != "NO DATA":
                # Warn if social disagrees with signal
                if (social["score"] > 1 and signal["signal"] == "SELL") or \
                   (social["score"] < -1 and signal["signal"] == "BUY"):
                    signal["score"] -= 0.5
                    signal["reasons"].append(f"⚠️ X traders disagree ({social['consensus']})")

            signals.append(signal)
            print(f"✓ {signal['signal']} (score: {signal['score']})")
        else:
            print("no signal")

    # Apply feedback: filter out disabled strategies and bad tickers
    adjustments = get_strategy_adjustments()
    auto_adj = get_active_adjustments()
    # Merge auto-tuned disabled strategies
    all_disabled = list(set(adjustments.get("disabled_strategies", []) + auto_adj.get("disabled_strategies", [])))
    all_avoided = list(set(adjustments.get("avoid_tickers", []) + auto_adj.get("avoid_tickers", [])))
    favor = adjustments.get("favor_direction") or auto_adj.get("favor_direction")
    min_score = auto_adj.get("min_score", MIN_SIGNAL_SCORE)

    if all_disabled:
        print(f"  [🧠] Skipping disabled strategies: {all_disabled}")
        signals = [s for s in signals if s.get('strategy') not in all_disabled]
    if all_avoided:
        print(f"  [🧠] Avoiding underperforming tickers: {all_avoided}")
        signals = [s for s in signals if s['ticker'] not in all_avoided]
    if favor:
        print(f"  [🧠] Favoring {favor} signals (based on recent performance)")
        for s in signals:
            if s['signal'] == favor:
                s['score'] += 1

    # Apply auto-tuned min score filter
    signals = [s for s in signals if s['score'] >= min_score]

    # Sort by score
    signals.sort(key=lambda x: x["score"], reverse=True)

    # Limit to top 5 signals
    top_signals = signals[:5]

    # Step 4: Record & Notify
    print(f"\n[4/4] Sending notifications...")
    print(f"  Generated {len(top_signals)} signal(s)")
    record_signals(top_signals)
    notify(top_signals, movers)

    # Show performance stats if available
    report = get_performance_report()
    if "No trade history" not in report:
        print(report)

    print(f"\n{'='*60}")
    print(f"  ✅ Agent complete. {len(top_signals)} signals sent.")
    print(f"{'='*60}\n")

    return top_signals


def run_evaluation():
    """Run end-of-day evaluation of today's signals."""
    print(f"\n{'='*60}")
    print(f"  📊 Signal Evaluation - {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'='*60}")

    stats = evaluate_signals()

    report = get_performance_report()
    print(report)

    # Send report to Telegram
    from notifications import send_telegram
    send_telegram(report)


def run_longterm_stocks():
    """Run long-term stock analysis (weekly swing trades / investments)."""
    from config import LONGTERM_STOCK_WATCHLIST
    from notifications import send_telegram, save_to_file

    print(f"\n{'='*60}")
    print(f"  🌱 Stock Long-Term Agent - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*60}\n")

    signals = []
    for ticker in LONGTERM_STOCK_WATCHLIST:
        print(f"  Analyzing {ticker}...", end=" ")
        df = get_stock_data(ticker, period="6mo", interval="1d")
        if df.empty or len(df) < 50:
            print("insufficient data")
            continue

        signal = analyze_stock(df, ticker)
        if signal:
            # Override timeframe for long-term context
            signal["hold_time"] = "1-4 weeks"
            signals.append(signal)
            print(f"✓ {signal['signal']} ({signal.get('strategy','')})")
        else:
            print("no setup")

    signals.sort(key=lambda x: x["score"], reverse=True)
    top = signals[:5]

    body = f"""
🌱 STOCK LONG-TERM SIGNALS - {datetime.now().strftime('%Y-%m-%d')}
{'═' * 40}
⏰ Hold Time: 1-4 weeks (swing trades)
"""
    if not top:
        body += "\nNo long-term stock setups today.\n"
    else:
        for i, sig in enumerate(top, 1):
            body += f"""
{'─' * 40}
{'🟢' if sig['signal']=='BUY' else '🔴'} #{i} {sig['signal']} {sig['ticker']} — {sig.get('strategy','N/A')}
  Entry:   ${sig['price']}
  Stop:    ${sig['stop_loss']}
  Target:  ${sig['target']}
  R:R:     1:{sig['risk_reward']}
  RSI:     {sig.get('rsi','N/A')}
  Why: {' | '.join(sig.get('reasons',[])) }
"""
    body += f"\n{'═' * 40}\n💡 These are SWING trades — hold for days/weeks, not intraday.\n"

    save_to_file(body)
    send_telegram(body)
    print(f"\n  ✅ {len(top)} long-term stock signal(s) sent.")


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "--evaluate":
        run_evaluation()
    elif len(sys.argv) > 1 and sys.argv[1] == "--longterm":
        run_longterm_stocks()
    else:
        run_agent()
