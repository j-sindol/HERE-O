#!/usr/bin/env bash
set -euo pipefail

EDGE_DIR="${EDGE_DIR:-$HOME/SSAFY_FINAL/junyeong/S14P31A206_datacollect_csi/embedded/edge-gateway}"
cd "$EDGE_DIR"

if [[ ! -f .env ]]; then
  echo "ERROR: .env not found in $EDGE_DIR" >&2
  exit 1
fi

if [[ ! -d .venv ]]; then
  echo "ERROR: .venv not found. Run python3 -m venv .venv and install requirements first." >&2
  exit 1
fi

if pgrep -f "$EDGE_DIR/src/main.py" >/dev/null 2>&1; then
  echo "ERROR: python src/main.py is already running for this workspace." >&2
  echo "Stop the old process first with Ctrl+C, then rerun this script." >&2
  exit 1
fi

channel="$(grep -E '^CHANNEL=' .env | tail -1 | cut -d= -f2- | tr -d '[:space:]')"
ssid="$(grep -E '^SSID=' .env | tail -1 | cut -d= -f2- | tr -d '[:space:]')"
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

echo "=== restart AP ==="
sudo nmcli connection modify csi-ap 802-11-wireless.ssid "$ssid"
sudo nmcli connection modify csi-ap 802-11-wireless.channel "$channel"
sudo nmcli connection down csi-ap 2>/dev/null || true
sudo nmcli connection up csi-ap
sudo ip neigh flush dev wlan0 2>/dev/null || true

echo "=== AP status ==="
nmcli -f 802-11-wireless.ssid,802-11-wireless.channel connection show csi-ap
ip -br addr show wlan0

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
