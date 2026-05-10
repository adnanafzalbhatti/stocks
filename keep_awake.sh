#!/bin/bash
# Keep Mac awake from 9 AM to 10 PM daily for trading signals
# Run this once: nohup /Users/adnanafzal/stocks/keep_awake.sh &

while true; do
    HOUR=$(date +%H)
    if [ "$HOUR" -ge 9 ] && [ "$HOUR" -lt 22 ]; then
        # Keep awake for 1 hour, then re-check
        caffeinate -dims -t 3600 &
        CAFE_PID=$!
        sleep 3600
        kill $CAFE_PID 2>/dev/null
    else
        # Outside trading hours, sleep 30 min then check again
        sleep 1800
    fi
done
