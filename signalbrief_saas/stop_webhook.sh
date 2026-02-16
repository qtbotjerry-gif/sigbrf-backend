#!/bin/bash
# Stop SignalBrief Webhook Server

PID_FILE="/tmp/sigbrf_webhook.pid"

if [ ! -f "$PID_FILE" ]; then
    echo "No PID file found. Looking for running processes..."
    ps aux | grep "webhook_server.py" | grep -v grep | awk '{print $2}' | while read pid; do
        echo "Killing process: $pid"
        kill "$pid" 2>/dev/null
    done
    echo "Done."
    exit 0
fi

PID=$(cat "$PID_FILE")

if ps -p "$PID" > /dev/null 2>&1; then
    echo "Stopping webhook server (PID: $PID)..."
    kill "$PID"
    sleep 2
    
    if ps -p "$PID" > /dev/null 2>&1; then
        echo "Process still running, forcing kill..."
        kill -9 "$PID"
    fi
    
    rm "$PID_FILE"
    echo "✓ Webhook server stopped"
else
    echo "Process $PID not running (stale PID file)"
    rm "$PID_FILE"
fi
