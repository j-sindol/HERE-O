#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-$PROJECT_DIR/.venv/bin/python}"
LOG_FILE="${LOG_FILE:-$PROJECT_DIR/tmp/gateway.screen.log}"
UI_URL="${UI_URL:-http://127.0.0.1:8765}"

RESTART=0
if [[ "${1:-}" == "--restart" ]]; then
  RESTART=1
fi

screen_exists() {
  local name="$1"
  screen -ls 2>/dev/null | grep -Eq "[[:space:]][0-9]+[.]${name}[[:space:]]"
}

stop_screen() {
  local name="$1"
  screen -S "$name" -X quit >/dev/null 2>&1 || true
}

start_screen_if_missing() {
  local name="$1"
  shift
  if screen_exists "$name"; then
    echo "[start] $name already exists"
    return 0
  fi
  echo "[start] starting $name"
  screen -dmS "$name" "$@"
}

api_is_up() {
  curl -fsS --max-time 1 "$UI_URL/api/status" >/dev/null 2>&1
}

mkdir -p "$(dirname "$LOG_FILE")"

if [[ ! -x "$PYTHON_BIN" ]]; then
  echo "[start] Python venv not found or not executable: $PYTHON_BIN" >&2
  exit 1
fi

if [[ "$RESTART" == "1" ]]; then
  echo "[start] restarting HERE:O screens"
  for name in hereo_gateway hereo_log hereo_status hereo_smoke hereo_request; do
    stop_screen "$name"
  done
  sleep 1
else
  # Smoke was an optional 10-minute test view. Keep default screens focused.
  stop_screen hereo_smoke
fi

if screen_exists hereo_gateway && ! api_is_up; then
  echo "[start] hereo_gateway screen exists but API is down; replacing it"
  stop_screen hereo_gateway
  sleep 1
fi

if ! api_is_up; then
  start_screen_if_missing hereo_gateway bash -lc "cd \"$PROJECT_DIR\" && exec \"$PYTHON_BIN\" src/main.py >> \"$LOG_FILE\" 2>&1"
  echo "[start] waiting for gateway API"
  for _ in $(seq 1 12); do
    if api_is_up; then
      break
    fi
    sleep 1
  done
else
  echo "[start] gateway API is already up"
fi

start_screen_if_missing hereo_log bash -lc "cd \"$PROJECT_DIR\" && exec tail -n 80 -F \"$LOG_FILE\""
start_screen_if_missing hereo_status "$SCRIPT_DIR/hereo_status_watch.sh"
start_screen_if_missing hereo_request bash --rcfile "$SCRIPT_DIR/hereo_request_console.sh"

echo
"$SCRIPT_DIR/status_hereo_screens.sh"
