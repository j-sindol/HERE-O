#!/usr/bin/env bash
set -u

UI_URL="${UI_URL:-http://127.0.0.1:8765}"

while true; do
  clear
  echo "HERE:O status monitor"
  date '+%F %T %Z'
  echo

  if ! status_json="$(curl -fsS --max-time 2 "$UI_URL/api/status" 2>/dev/null)"; then
    echo "UI status API is not reachable: $UI_URL/api/status"
    sleep 2
    continue
  fi

  STATUS_JSON="$status_json" python3 <<'PY'
import json
import os
import time

s = json.loads(os.environ["STATUS_JSON"])
c = s.get("connectivity") or {}
raw = s.get("raw") or {}
session = s.get("active_session") or {}

print(f"home={s.get('home_id')} room={s.get('room_id')}")
print(f"mode={s.get('mode')} readiness={c.get('readiness')} can_start={c.get('can_start_collection')}")
print(f"nodes live={c.get('live_count')} registered={c.get('registered_count')} min={c.get('min_required')} active_csi={c.get('active_csi_count')}")
print(f"raw live={raw.get('is_live')} files={raw.get('file_count')} latest_age={raw.get('latest_age_seconds')}s")
print(f"raw latest={raw.get('latest_path') or '-'}")
if session:
    target_ms = int(session.get("target_ended_at_ms") or 0)
    remaining = max(0, int((target_ms - int(time.time() * 1000)) / 1000)) if target_ms else None
    print(f"session={session.get('session_id')} scenario={session.get('scenario_name')} step={session.get('current_step_index')} remaining={remaining}s")
else:
    print("session=none")

print()
print("ESP nodes:")
nodes = c.get("matched_nodes") or c.get("alive_nodes") or s.get("registered_nodes") or []
for n in nodes:
    print(
        f"  #{n.get('esp_num', '?')} {n.get('role', '-'):>2} "
        f"{n.get('mac', '-')} {n.get('ip', '-')} "
        f"hello_age={n.get('last_seen_age_seconds', '-')}s csi={n.get('has_recent_csi', False)}"
    )
missing = c.get("missing_registered_nodes") or []
if missing:
    print("missing:")
    for n in missing:
        print(f"  #{n.get('esp_num', '?')} {n.get('mac', '-')}")
PY

  echo
  echo "Detach: Ctrl+A then D"
  sleep 2
done
