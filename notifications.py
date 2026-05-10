"""
Notification Module
Sends email alerts with trading signals.
"""

import os
import smtplib
import requests
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()


def format_signals_email(signals, movers=None) -> str:
    """Format signals into a readable email body."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    
    body = f"""
═══════════════════════════════════════════════════════
  📊 DAY TRADING SIGNALS - {now}
═══════════════════════════════════════════════════════

"""
    if not signals:
        body += "No strong signals found today. Stay patient.\n"
        return body

    for i, sig in enumerate(signals, 1):
        emoji = "🟢" if sig["signal"] == "BUY" else "🔴"
        action = "Short/Sell" if sig["signal"] == "SELL" else "Buy/Long"
        risk = abs(sig['price'] - sig['stop_loss'])
        reward = abs(sig['target'] - sig['price'])
        body += f"""
{'─' * 50}
{emoji} {sig['signal']} Signal #{i}: {sig['ticker']}
   Strategy: {sig.get('strategy', 'N/A')}
{'─' * 50}
  ⏰ SCALP: 9:30 AM - 11:00 AM (EXIT by 11 AM!)
  
  Action:       {action} at market open
  Entry:        ${sig['price']}
  Stop Loss:    ${sig['stop_loss']} (risk: ${risk:.2f})
  Target:       ${sig['target']} (reward: ${reward:.2f})
  Risk/Reward:  1:{sig['risk_reward']}
  RSI:          {sig.get('rsi', 'N/A')}
  ADX:          {sig.get('adx', 'N/A')} {'(trending)' if sig.get('adx', 0) > 25 else '(choppy)'}
  Stoch %K:     {sig.get('stoch_k', 'N/A')}
  BB Width:     {sig.get('bb_width', 'N/A')}%
  ATR:          ${sig['atr']}
  
  📋 SCALP PLAN:
    1. Enter at 9:30-9:35 AM at market price
    2. Set stop-loss at ${sig['stop_loss']} IMMEDIATELY
    3. Trail stop: move to breakeven after +0.5% move
    4. Take full profit at ${sig['target']}
    5. If target not hit by 10:50 AM, close at market
    6. DO NOT HOLD past 11:00 AM — this is a scalp!

  Reasons:
"""
        for reason in sig["reasons"]:
            body += f"    • {reason}\n"

        if sig.get("news_headline"):
            body += f"\n  📰 News: {sig['news_headline']}\n"

    if movers:
        body += f"\n\n{'═' * 50}\n  🔥 PRE-MARKET MOVERS\n{'═' * 50}\n\n"
        for m in movers[:10]:
            direction = "↑" if m["gap_pct"] > 0 else "↓"
            body += f"  {m['ticker']:6s} {direction} {m['gap_pct']:+.1f}%  Vol: {m['relative_volume']:.1f}x  ${m['price']}\n"

    body += f"""
\n{'═' * 50}
⚠️  RISK MANAGEMENT RULES:
  • Never risk more than 1-2% of capital per trade
  • Always use stop-loss orders
  • Exit all positions by 11:00 AM
  • Max 3 trades per day
{'═' * 50}
"""
    return body


def send_email(subject: str, body: str) -> bool:
    """Send email notification."""
    smtp_server = os.getenv("SMTP_SERVER", "smtp.gmail.com")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    email_addr = os.getenv("EMAIL_ADDRESS", "")
    email_pass = os.getenv("EMAIL_PASSWORD", "")
    recipient = os.getenv("RECIPIENT_EMAIL", email_addr)

    if not email_addr or not email_pass:
        print("  [!] Email not configured. Printing to console instead.")
        print(body)
        return False

    try:
        msg = MIMEMultipart()
        msg["From"] = email_addr
        msg["To"] = recipient
        msg["Subject"] = subject

        msg.attach(MIMEText(body, "plain"))

        with smtplib.SMTP(smtp_server, smtp_port) as server:
            server.starttls()
            server.login(email_addr, email_pass)
            server.send_message(msg)

        print(f"  [✓] Email sent to {recipient}")
        return True

    except Exception as e:
        print(f"  [!] Failed to send email: {e}")
        print(body)
        return False


def send_telegram(body: str) -> bool:
    """Send signal via Telegram bot."""
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "")

    if not bot_token or not chat_id:
        print("  [!] Telegram not configured.")
        return False

    try:
        # Telegram has 4096 char limit, split if needed
        url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        chunks = [body[i:i+4000] for i in range(0, len(body), 4000)]
        for chunk in chunks:
            resp = requests.post(url, json={
                "chat_id": chat_id,
                "text": chunk,
                "parse_mode": "HTML",
            }, timeout=10)
            if resp.status_code != 200:
                print(f"  [!] Telegram error: {resp.text[:100]}")
                return False
        print(f"  [✓] Telegram message sent!")
        return True
    except Exception as e:
        print(f"  [!] Telegram failed: {e}")
        return False


def save_to_file(body: str):
    """Save signals to a local file."""
    import os
    signals_dir = os.path.join(os.path.dirname(__file__), "signals")
    os.makedirs(signals_dir, exist_ok=True)
    filename = os.path.join(signals_dir, f"signals_{datetime.now().strftime('%Y-%m-%d')}.txt")
    with open(filename, "w") as f:
        f.write(body)
    print(f"  [✓] Signals saved to {filename}")


def notify(signals, movers=None):
    """Main notification function."""
    body = format_signals_email(signals, movers)
    today = datetime.now().strftime("%m/%d")

    # Always save to file
    save_to_file(body)

    # Try Telegram first, then email as fallback
    if not send_telegram(body):
        if signals:
            subject = f"🚨 {len(signals)} Trading Signal(s) - {today}"
        else:
            subject = f"📊 No Signals Today - {today}"
        send_email(subject, body)
