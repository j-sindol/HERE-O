#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EDGE_DIR="${EDGE_DIR:-$(cd "$SCRIPT_DIR/.." && pwd)}"
cd "$EDGE_DIR"

if [[ "$(id -u)" == "0" ]]; then
  echo "ERROR: do not run this script with sudo." >&2
  echo "Run as pi; the script asks sudo only for time commands." >&2
  echo "Running as root changes STORE_DIR to /root/.local/state and breaks ESP pairing restore." >&2
  exit 1
fi

if [[ ! -f .env ]]; then
  echo "ERROR: .env not found in $EDGE_DIR" >&2
  exit 1
fi

if [[ ! -d .venv ]]; then
  echo "ERROR: .venv not found. Run python3 -m venv .venv and install requirements first." >&2
  exit 1
fi

if pgrep -af "python.*src/main.py" >/dev/null 2>&1; then
  echo "ERROR: python src/main.py is already running." >&2
  pgrep -af "python.*src/main.py" >&2 || true
  echo "Stop the old process first with Ctrl+C, then rerun this script." >&2
  exit 1
fi
if ss -lunp 2>/dev/null | grep -E ':5001|:9000' >/dev/null || ss -ltnp 2>/dev/null | grep ':8765' >/dev/null; then
  echo "ERROR: gateway ports are already in use (:5001/:9000/:8765)." >&2
  ss -lunp 2>/dev/null | grep -E ':5001|:9000' >&2 || true
  ss -ltnp 2>/dev/null | grep ':8765' >&2 || true
  echo "Stop the old gateway process first, then rerun this script." >&2
  exit 1
fi

channel="$(grep -E '^CHANNEL=' .env | tail -1 | cut -d= -f2- | tr -d '[:space:]' || true)"
ssid="$(grep -E '^SSID=' .env | tail -1 | cut -d= -f2- | tr -d '[:space:]' || true)"
channel="${channel:-6}"
ssid="${ssid:-CSI_TEST_AP}"

case "$channel" in
  1) freq_mhz=2412 ;;
  2) freq_mhz=2417 ;;
  3) freq_mhz=2422 ;;
  4) freq_mhz=2427 ;;
  5) freq_mhz=2432 ;;
  6) freq_mhz=2437 ;;
  7) freq_mhz=2442 ;;
  8) freq_mhz=2447 ;;
  9) freq_mhz=2452 ;;
  10) freq_mhz=2457 ;;
  11) freq_mhz=2462 ;;
  *) freq_mhz="" ;;
esac

input_time="${1:-}"
http_epoch=""
http_source=""

read_http_epoch() {
  local url="$1"
  local date_header
  date_header="$(
    curl -fsSI --max-time 6 "$url" 2>/dev/null \
      | tr -d '\r' \
      | awk 'tolower($1)=="date:" {$1=""; sub(/^ /, ""); print; exit}'
  )"
  if [[ -z "$date_header" ]]; then
    return 1
  fi
  python3 - "$date_header" <<'PY'
import sys
from email.utils import parsedate_to_datetime

try:
    dt = parsedate_to_datetime(sys.argv[1])
    print(int(dt.timestamp()))
except Exception:
    raise SystemExit(1)
PY
}

if [[ -z "$input_time" ]]; then
  echo "=== HTTP time sync probe ==="
  for url in ${HTTP_TIME_URLS:-https://k14a206.p.ssafy.io https://lab.ssafy.com https://www.google.com https://www.cloudflare.com}; do
    echo "try $url"
    if http_epoch="$(read_http_epoch "$url")"; then
      http_source="$url"
      break
    fi
  done
fi

if [[ -z "$input_time" && -z "$http_epoch" ]]; then
  echo "HTTP time sync failed. Enter current KST time manually."
  echo "Format: YYYY-MM-DD HH:MM:SS"
  read -r -p "KST time: " input_time
fi

if [[ -z "$input_time" && -z "$http_epoch" ]]; then
  echo "ERROR: time input is required when HTTP time sync is unavailable." >&2
  exit 1
fi

echo "=== sudo auth ==="
sudo -v

echo "=== set RPI time ==="
sudo timedatectl set-ntp false 2>/dev/null || true
sudo timedatectl set-timezone Asia/Seoul 2>/dev/null || true
if [[ -n "$http_epoch" ]]; then
  echo "HTTP time source: $http_source"
  sudo date -u -s "@$http_epoch"
else
  sudo date -s "$input_time"
fi
date -Ins
date -u -Ins

echo "=== AP check ==="
ap_state="$(nmcli -t -f GENERAL.STATE device show wlan0 2>/dev/null | cut -d: -f2- || true)"
ap_conn="$(nmcli -t -f GENERAL.CONNECTION device show wlan0 2>/dev/null | cut -d: -f2- || true)"
registered_station_summary="$(
  python3 - <<'PY'
import json
import subprocess
from pathlib import Path

state_dir = Path.home() / ".local/state/edge-gateway"
try:
    home_id = (state_dir / "home_id.txt").read_text(encoding="utf-8").strip()
    pairings = json.loads((state_dir / "esp_pairings.json").read_text(encoding="utf-8"))
    items = pairings.get("homes", {}).get(home_id, {}).get("mac_mappings", [])
    paired = {str(item.get("mac", "")).strip().upper() for item in items}
except Exception:
    paired = set()

try:
    output = subprocess.check_output(
        ["iw", "dev", "wlan0", "station", "dump"],
        text=True,
        stderr=subprocess.DEVNULL,
    )
except Exception:
    output = ""

stations = {
    line.split()[1].strip().upper()
    for line in output.splitlines()
    if line.startswith("Station ") and len(line.split()) >= 2
}
matched = sorted(paired & stations)
print(f"{len(matched)} {len(paired)}" + (" " + ",".join(matched) if matched else ""))
PY
)"
read -r registered_station_count registered_pairing_count registered_station_macs <<< "$registered_station_summary"
registered_station_count="${registered_station_count:-0}"
registered_pairing_count="${registered_pairing_count:-0}"
registered_station_macs="${registered_station_macs:-}"

if [[ "${FORCE_AP_RESTART:-0}" == "1" || "${RESTART_AP:-0}" == "1" ]]; then
  echo "WARN: AP restart flags are ignored by this script. Start/reset AP manually if needed."
fi

if [[ "$ap_conn" == "csi-ap" && "$ap_state" == 100* ]]; then
  echo "AP already active on csi-ap - keeping current station associations"
else
  echo "WARN: AP is not active on csi-ap. This script will not start or reset AP."
  echo "Start AP manually before running collection if ESP nodes must reconnect."
fi

if [[ "$registered_pairing_count" =~ ^[1-9][0-9]*$ ]]; then
  echo "Registered occupancy ESP pairing exists ($registered_station_count/$registered_pairing_count associated): $registered_station_macs"
  if [[ "$registered_station_count" -lt "$registered_pairing_count" ]]; then
    echo "WARN: not all registered occupancy ESPs are associated yet; baseline may wait or abort until missing nodes reconnect."
  fi
fi

echo "=== AP status ==="
nmcli -f 802-11-wireless.ssid,802-11-wireless.channel connection show csi-ap
ip -br addr show wlan0
iw dev wlan0 station dump 2>/dev/null | awk '/^Station / {print "station " $2}' || true

if [[ -n "$freq_mhz" ]]; then
  if grep -q '^FREQ_MHZ=' .env; then
    current_freq="$(grep -E '^FREQ_MHZ=' .env | tail -1 | cut -d= -f2- | tr -d '[:space:]')"
    if [[ "$current_freq" != "$freq_mhz" ]]; then
      echo "WARN: .env FREQ_MHZ=$current_freq but CHANNEL=$channel expects $freq_mhz"
    fi
  else
    echo "WARN: .env has no FREQ_MHZ. For CHANNEL=$channel, add FREQ_MHZ=$freq_mhz if raw metadata matters."
  fi
fi

echo "=== ports before main.py ==="
ss -lunp | grep -E ':5001|:5002|:9000' || true
ss -ltnp | grep ':8765' || true

echo "=== start main.py ==="
echo "ESP time sync is sent by main.py via TIMESYNC on boot/HELLO/mode change."
echo "Press Ctrl+C here to stop collection gracefully."
source .venv/bin/activate
exec python src/main.py
