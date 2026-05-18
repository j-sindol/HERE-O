#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-$PROJECT_DIR/.venv/bin/python}"
if [[ ! -x "$PYTHON_BIN" ]]; then
  PYTHON_BIN="${PYTHON_BIN_FALLBACK:-python3}"
fi
UI_URL="${UI_URL:-http://127.0.0.1:8765}"

echo "HERE:O screens"
screen -ls | grep hereo || echo "  no hereo screens"

echo
echo "Ports"
ss -ltnp 2>/dev/null | grep ':8765' || echo "  tcp 8765: not listening"
ss -lunp 2>/dev/null | grep -E ':9000|:5001' || echo "  udp 9000/5001: not listening"

echo
echo "Gateway process"
pgrep -af 'python.*src/main.py' || echo "  not running"

echo
echo "API summary"
if ! status_json="$(curl -fsS --max-time 2 "$UI_URL/api/status" 2>/dev/null)"; then
  echo "  status API is not reachable: $UI_URL/api/status"
  exit 0
fi

STATUS_JSON="$status_json" "$PYTHON_BIN" <<'PY'
import json
import os

s = json.loads(os.environ["STATUS_JSON"])
c = s.get("connectivity") or {}
raw = s.get("raw") or {}
session = s.get("active_session") or {}

print(f"  mode={s.get('mode')} readiness={c.get('readiness')} can_start={c.get('can_start_collection')}")
print(f"  nodes={c.get('live_count')}/{c.get('registered_count')} min={c.get('min_required')} active_csi={c.get('active_csi_count')}")
print(f"  raw_live={raw.get('is_live')} files={raw.get('file_count')} latest_age={raw.get('latest_age_seconds')}s")
if session:
    print(f"  session={session.get('session_id')} scenario={session.get('scenario_name')}")
else:
    print("  session=none")
PY
