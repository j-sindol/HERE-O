#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONNECT_SCRIPT="$SCRIPT_DIR/connect_csi_ap.sh"
ENV_FILE="${ENV_FILE:-$SCRIPT_DIR/../.env}"

if [[ -f "$ENV_FILE" ]]; then
  set -a
  # shellcheck disable=SC1090
  . "$ENV_FILE"
  set +a
fi

IFACE="${IFACE:-wlan0}"
SSID="${SSID:-CSI_TEST_AP}"
CHANNEL="${CHANNEL:-1}"
INTERVAL_SECS="${INTERVAL_SECS:-5}"
STATUS_EVERY="${STATUS_EVERY:-6}"

if ! command -v iwgetid >/dev/null 2>&1; then
  echo "iwgetid is required to monitor wlan0 association state" >&2
  exit 1
fi

iteration=0
while true; do
  current_ssid="$(iwgetid -r "$IFACE" 2>/dev/null || true)"
  iteration=$((iteration + 1))
  if [[ "$current_ssid" != "$SSID" ]]; then
    echo "[watch_csi_ap] ssid='$current_ssid' expected='$SSID' -> reconnecting $IFACE"
    IFACE="$IFACE" SSID="$SSID" CHANNEL="$CHANNEL" "$CONNECT_SCRIPT" || true
  elif (( iteration % STATUS_EVERY == 0 )); then
    echo "[watch_csi_ap] $IFACE connected to $current_ssid"
  fi
  sleep "$INTERVAL_SECS"
done
