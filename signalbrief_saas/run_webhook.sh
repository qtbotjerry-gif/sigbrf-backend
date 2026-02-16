#!/bin/bash
# SignalBrief Webhook Server - Persistent Runner
# Survives SSH disconnect and terminal close

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_DIR="/Users/jerry/logs"
LOG_FILE="$LOG_DIR/sigbrf_webhook.log"
PID_FILE="/tmp/sigbrf_webhook.pid"

# Ensure log directory exists
mkdir -p "$LOG_DIR"

# Check if already running
if [ -f "$PID_FILE" ]; then
    OLD_PID=$(cat "$PID_FILE")
    if ps -p "$OLD_PID" > /dev/null 2>&1; then
        echo "Webhook server already running (PID: $OLD_PID)"
        exit 1
    else
        echo "Stale PID file found, removing..."
        rm "$PID_FILE"
    fi
fi

# Kill any existing webhook_server.py processes
echo "Checking for existing webhook processes..."
ps aux | grep "webhook_server.py" | grep -v grep | awk '{print $2}' | while read pid; do
    echo "Killing existing process: $pid"
    kill "$pid" 2>/dev/null
done

sleep 2

# Start webhook server with nohup
echo "Starting webhook server..."
echo "Log file: $LOG_FILE"

cd "$SCRIPT_DIR"

nohup python3 webhook_server.py >> "$LOG_FILE" 2>&1 &
WEBHOOK_PID=$!

# Save PID
echo "$WEBHOOK_PID" > "$PID_FILE"

# Wait a moment for startup
sleep 3

# Verify it's running
if ps -p "$WEBHOOK_PID" > /dev/null 2>&1; then
    echo "✓ Webhook server started successfully"
    echo "  PID: $WEBHOOK_PID"
    echo "  Log: $LOG_FILE"
    echo ""
    echo "To monitor logs:"
    echo "  tail -f $LOG_FILE"
    echo ""
    echo "To stop:"
    echo "  kill $WEBHOOK_PID"
    echo "  rm $PID_FILE"
else
    echo "✗ Webhook server failed to start"
    rm "$PID_FILE" 2>/dev/null
    exit 1
fi
