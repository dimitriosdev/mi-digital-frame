#!/bin/bash
# Digital Frame — Stop Server Script (kills only frame.pid, bash 3.2 safe)

set -u

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PID_FILE="$SCRIPT_DIR/frame.pid"

if [ ! -f "$PID_FILE" ]; then
  echo "No frame.pid found. Digital Frame server is not running."
  exit 0
fi

PID="$(cat "$PID_FILE" 2>/dev/null || true)"
case "$PID" in
  ''|*[!0-9]*)
    echo "Invalid PID in frame.pid. Removing stale file."
    rm -f "$PID_FILE"
    exit 0
    ;;
esac

if ! kill -0 "$PID" 2>/dev/null; then
  echo "Process $PID is not running. Removing stale frame.pid."
  rm -f "$PID_FILE"
  exit 0
fi

CMD_LINE="$(ps -p "$PID" -o command= 2>/dev/null || true)"
case "$CMD_LINE" in
  *server.py*) ;;
  *)
    echo "WARNING: PID $PID does not look like server.py ($CMD_LINE)."
    echo "Refusing to kill it. Removing stale frame.pid."
    rm -f "$PID_FILE"
    exit 1
    ;;
esac

echo "Stopping Digital Frame server (PID $PID)..."
kill "$PID" 2>/dev/null || true

count=0
while kill -0 "$PID" 2>/dev/null && [ "$count" -lt 10 ]; do
  sleep 0.5
  count=$((count + 1))
done

if kill -0 "$PID" 2>/dev/null; then
  echo "Server still running; sending SIGKILL..."
  kill -9 "$PID" 2>/dev/null || true
fi

rm -f "$PID_FILE"
echo "Stopped cleanly."
