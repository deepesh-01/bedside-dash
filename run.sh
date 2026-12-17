#!/bin/bash
# bedside-dash launcher: start server.py (or reuse one already running), then
# open the dashboard in Brave as a full-screen kiosk app window.
#
#   ./run.sh                      # port 8099
#   PORT=9000 ./run.sh            # another port (use PORT, not --port)
#   ./run.sh --no-caffeinate      # extra args go to server.py
#   BRAVE=/path/to/brave ./run.sh # another Chromium binary
#
# Written for macOS bash 3.2: no associative arrays, no mapfile, no ${v,,}.
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORT="${PORT:-8099}"
URL="http://127.0.0.1:${PORT}"
BRAVE="${BRAVE:-/Applications/Brave Browser.app/Contents/MacOS/Brave Browser}"
# Own profile, so the mic grant and app-window state never touch the main Brave
# profile. A different user-data-dir is also what makes Brave start a separate
# instance instead of handing the URL to an already-open Brave.
PROFILE="$HOME/.config/bedside-dash/browser-profile"

SERVER_PID=""
BRAVE_PID=""

# --port would make server.py listen somewhere this script isn't polling.
for arg in "$@"; do
  case "$arg" in
    --port|--port=*)
      echo "run.sh: set the port with PORT=<n> ./run.sh, not --port" >&2
      exit 2
      ;;
  esac
done

up() {
  # 200 on / means a dashboard is answering. -o /dev/null: the body is the page.
  [ "$(curl -s -o /dev/null -w '%{http_code}' --max-time 1 "$URL/" 2>/dev/null)" = "200" ]
}

stop_pid() {
  # TERM, give it up to ~5 s, then KILL. wait reaps it so nothing is left behind.
  local pid="$1" i=0
  kill -0 "$pid" 2>/dev/null || { wait "$pid" 2>/dev/null || true; return 0; }
  kill -TERM "$pid" 2>/dev/null || true
  while kill -0 "$pid" 2>/dev/null && [ "$i" -lt 50 ]; do
    sleep 0.1
    i=$((i + 1))
  done
  kill -KILL "$pid" 2>/dev/null || true
  wait "$pid" 2>/dev/null || true
}

cleanup() {
  trap - EXIT INT TERM
  # 2>/dev/null hides bash's "Terminated: 15" job notice for our own kill.
  if [ -n "$BRAVE_PID" ]; then stop_pid "$BRAVE_PID" 2>/dev/null; fi
  # Only stop a server we started; a reused one belongs to someone else.
  # caffeinate was started by server.py with -w <pid>, so it exits on its own.
  if [ -n "$SERVER_PID" ]; then stop_pid "$SERVER_PID" 2>/dev/null; fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

if up; then
  echo "run.sh: reusing the server already answering on $URL"
else
  # Output goes straight to the terminal, never a file: the first run prints
  # the new ingest token.
  python3 "$DIR/server.py" --port "$PORT" "$@" &
  SERVER_PID=$!

  i=0
  until up; do
    if ! kill -0 "$SERVER_PID" 2>/dev/null; then
      rc=0
      wait "$SERVER_PID" || rc=$?
      SERVER_PID=""
      echo "run.sh: server.py exited (code $rc) before $URL came up." >&2
      echo "run.sh: is something else using port $PORT? Try: lsof -nP -iTCP:$PORT" >&2
      exit 1
    fi
    if [ "$i" -ge 40 ]; then
      echo "run.sh: $URL did not answer 200 within 10 s; stopping server.py." >&2
      echo "run.sh: is something else using port $PORT? Try: lsof -nP -iTCP:$PORT" >&2
      exit 1
    fi
    sleep 0.25
    i=$((i + 1))
  done
fi

if [ ! -x "$BRAVE" ]; then
  echo "run.sh: Brave not found at: $BRAVE" >&2
  echo "run.sh: open $URL in a browser yourself (use 127.0.0.1, not the LAN IP)."
  if [ -n "$SERVER_PID" ]; then
    echo "run.sh: the server keeps running until you press Ctrl-C."
    wait "$SERVER_PID" || true
    SERVER_PID=""
  fi
  exit 0
fi

mkdir -p "$PROFILE"
if [ -n "$SERVER_PID" ]; then
  echo "run.sh: opening the dashboard full screen. To leave kiosk mode press Cmd+Q (the server stops too)."
else
  echo "run.sh: opening the dashboard full screen. To leave kiosk mode press Cmd+Q."
fi
# Backgrounded and then waited on, so a Ctrl-C or TERM to this script runs the
# trap right away instead of after Brave exits. Brave's own chatter goes to
# /dev/null so the server's URL and token lines stay readable.
"$BRAVE" \
  --app="$URL" \
  --kiosk \
  --user-data-dir="$PROFILE" \
  --no-first-run \
  --no-default-browser-check \
  >/dev/null 2>&1 &
BRAVE_PID=$!
wait "$BRAVE_PID" || true
BRAVE_PID=""
