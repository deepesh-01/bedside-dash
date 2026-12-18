#!/bin/bash
# bedside-dash launcher: start server.py (or reuse one already running), then
# open the dashboard in Brave as an app window (no tabs, no address bar).
# Option+F (T-021) fills the screen and Esc returns to the window.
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
# argparse also expands --p, --po and --por to --port, so refuse those too.
for arg in "$@"; do
  case "$arg" in
    --p|--po|--por|--port|--p=*|--po=*|--por=*|--port=*)
      echo "run.sh: set the port with PORT=<n> ./run.sh, not --port" >&2
      exit 2
      ;;
  esac
done

up() {
  # 200 on /web/feed.js means a bedside-dash server is answering. Any HTTP
  # server answers 200 on /, so / alone could make us reuse the wrong thing.
  [ "$(curl -s -o /dev/null -w '%{http_code}' --max-time 1 "$URL/web/feed.js" 2>/dev/null)" = "200" ]
}

profile_owner() {
  # Prints the pid of a browser still running on $PROFILE (say, left over after
  # an earlier run.sh was SIGKILLed). Chromium keeps SingletonLock as a symlink
  # to "<host>-<pid>". A stale link, or a pid since reused by another program,
  # doesn't count: the live process must carry our --user-data-dir.
  local target pid
  target="$(readlink "$PROFILE/SingletonLock" 2>/dev/null)" || return 0
  pid="${target##*-}"
  case "$pid" in ''|*[!0-9]*) return 0 ;; esac
  kill -0 "$pid" 2>/dev/null || return 0
  case "$(ps -ww -o command= -p "$pid" 2>/dev/null)" in
    *"--user-data-dir=$PROFILE"*) echo "$pid" ;;
  esac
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

CLEANED=""
cleanup() {
  # Ignore INT and TERM from here on, so a second Ctrl-C can't kill this script
  # before the server is stopped. The flag keeps a second call a no-op.
  trap '' INT TERM
  [ -z "$CLEANED" ] || return 0
  CLEANED=1
  # 2>/dev/null hides bash's "Terminated: 15" job notice for our own kill.
  if [ -n "$BRAVE_PID" ]; then stop_pid "$BRAVE_PID" 2>/dev/null; fi
  # Only stop a server we started; a reused one belongs to someone else.
  # caffeinate was started by server.py with -w <pid>, so it exits on its own.
  if [ -n "$SERVER_PID" ]; then stop_pid "$SERVER_PID" 2>/dev/null; fi
}
trap cleanup EXIT
# Ignore repeats first, so a second signal can't land before cleanup does it.
trap "trap '' INT TERM; exit 130" INT
trap "trap '' INT TERM; exit 143" TERM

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
# A Brave already on this profile takes the URL from the one we launch, which
# then exits within a second. Without this check run.sh would read that as
# Cmd+Q and stop the server the window is about to load.
OLD_BRAVE="$(profile_owner)"
if [ -n "$OLD_BRAVE" ]; then
  echo "run.sh: a Brave from an earlier run is still open on the dashboard profile (pid $OLD_BRAVE)."
  echo "run.sh: handing it the dashboard URL instead of starting a new instance."
elif [ -n "$SERVER_PID" ]; then
  echo "run.sh: opening the dashboard in an app window. Option+F for full screen, Esc to leave it, Cmd+Q to quit (the server stops too)."
else
  echo "run.sh: opening the dashboard in an app window. Option+F for full screen, Esc to leave it, Cmd+Q to quit."
fi
# Backgrounded and then waited on, so a Ctrl-C or TERM to this script runs the
# trap right away instead of after Brave exits. Brave's own chatter goes to
# /dev/null so the server's URL and token lines stay readable.
"$BRAVE" \
  --app="$URL" \
  --user-data-dir="$PROFILE" \
  --no-first-run \
  --no-default-browser-check \
  >/dev/null 2>&1 &
BRAVE_PID=$!
wait "$BRAVE_PID" || true
BRAVE_PID=""

# After a hand-off, Brave exiting says nothing about the window, so keep our
# server up until Ctrl-C. A reused server isn't ours to wait on.
if [ -n "$OLD_BRAVE" ] && [ -n "$SERVER_PID" ]; then
  echo "run.sh: the server keeps running until you press Ctrl-C here (Cmd+Q in Brave won't stop it this time)."
  wait "$SERVER_PID" || true
  SERVER_PID=""
fi
