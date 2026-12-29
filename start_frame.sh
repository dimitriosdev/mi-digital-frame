#!/bin/bash
# Digital Frame — Start Server Script (bash 3.2 safe)

set -u

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PID_FILE="$SCRIPT_DIR/frame.pid"
LOG_FILE="$SCRIPT_DIR/frame.log"
SERVER_SCRIPT="$SCRIPT_DIR/server.py"

if [ ! -f "$SERVER_SCRIPT" ]; then
  echo "ERROR: server.py not found in $SCRIPT_DIR"
  exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: python3 not found. Install Xcode Command Line Tools on your Mac: xcode-select --install"
  exit 1
fi

PYTHON_BIN="$(command -v python3)"

# Check if already running (verify PID actually belongs to server.py)
if [ -f "$PID_FILE" ]; then
  OLD_PID="$(cat "$PID_FILE" 2>/dev/null || true)"
  case "$OLD_PID" in
    ''|*[!0-9]*)
      rm -f "$PID_FILE"
      ;;
    *)
      if kill -0 "$OLD_PID" 2>/dev/null; then
        CMD_LINE="$(ps -p "$OLD_PID" -o command= 2>/dev/null || true)"
        case "$CMD_LINE" in
          *server.py*)
            echo "Digital Frame server is already running (PID $OLD_PID)."
            echo "Log file: $LOG_FILE"
            exit 0
            ;;
          *)
            echo "Removing stale frame.pid (PID $OLD_PID belongs to another process)."
            rm -f "$PID_FILE"
            ;;
        esac
      else
        rm -f "$PID_FILE"
      fi
      ;;
  esac
fi

cd "$SCRIPT_DIR" || exit 1
echo "Starting Digital Frame server..."
nohup "$PYTHON_BIN" -u "$SERVER_SCRIPT" >> "$LOG_FILE" 2>&1 < /dev/null &
NEW_PID=$!
echo "$NEW_PID" > "$PID_FILE"

sleep 1
if ! kill -0 "$NEW_PID" 2>/dev/null; then
  echo "ERROR: Server failed to start. Last log lines:"
  tail -n 20 "$LOG_FILE" 2>/dev/null || true
  rm -f "$PID_FILE"
  exit 1
fi

PORT="8080"
if [ -f "$SCRIPT_DIR/config.json" ]; then
  PORT="$("$PYTHON_BIN" -c '
import json, sys
try:
    with open(sys.argv[1], "r", encoding="utf-8") as fh:
        print(int(json.load(fh).get("port", 8080)))
except Exception:
    print(8080)
' "$SCRIPT_DIR/config.json")"
fi

echo "Started! (PID $NEW_PID)"
echo "  Mac URL:  http://localhost:$PORT"

if command -v ipconfig >/dev/null 2>&1; then
  WIFI_IP="$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || true)"
  if [ -n "$WIFI_IP" ]; then
    echo "  iPad URL: http://$WIFI_IP:$PORT"
  fi
fi

echo "  Log file: $LOG_FILE"
