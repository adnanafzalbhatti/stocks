"""
Main Scheduler
Runs the agent daily at 9:30 AM market time.
"""

import schedule
import time
from datetime import datetime
from agent import run_agent


def job():
    """Scheduled job wrapper."""
    print(f"\n⏰ Scheduled run triggered at {datetime.now().strftime('%H:%M:%S')}")
    try:
        run_agent()
    except Exception as e:
        print(f"[!] Agent error: {e}")


def main():
    print("╔══════════════════════════════════════════════╗")
    print("║   📈 Day Trading Signal Agent - Scheduler   ║")
    print("╠══════════════════════════════════════════════╣")
    print("║  Signals will be sent daily at 9:30 AM      ║")
    print("║  Press Ctrl+C to stop                       ║")
    print("╚══════════════════════════════════════════════╝")
    print()

    # Schedule for 9:30 AM every day
    schedule.every().monday.at("09:30").do(job)
    schedule.every().tuesday.at("09:30").do(job)
    schedule.every().wednesday.at("09:30").do(job)
    schedule.every().thursday.at("09:30").do(job)
    schedule.every().friday.at("09:30").do(job)

    print(f"[✓] Scheduler started at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"[i] Next run: {schedule.next_run()}")

    while True:
        schedule.run_pending()
        time.sleep(30)


if __name__ == "__main__":
    main()
