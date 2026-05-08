#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${ENV_FILE:-$SCRIPT_DIR/../.env}"

if [[ -f "$ENV_FILE" ]]; then
  set -a
  # shellcheck disable=SC1090
  . "$ENV_FILE"
  set +a
fi

IFACE="${IFACE:-wlan0}"
SSID="${AP_SSID:-${SSID:-CSI_TEST_AP}}"
PASSWORD="${AP_PASSWORD:-${PASSWORD:-12345678}}"
CHANNEL="${CHANNEL:-6}"
PROFILE="${PROFILE:-csi-ap}"

if ! command -v nmcli >/dev/null 2>&1; then
  echo "nmcli is required" >&2
  exit 1
fi

echo "[start_ap] IFACE=$IFACE SSID=$SSID CHANNEL=$CHANNEL"

# 기존 프로필 있으면 재사용, 없으면 신규 생성
if nmcli -t -f NAME connection show | grep -Fxq "$PROFILE"; then
  nmcli connection modify "$PROFILE" \
    wifi.ssid "$SSID" \
    802-11-wireless.channel "$CHANNEL" \
    wifi-sec.psk "$PASSWORD"
else
  nmcli connection add type wifi ifname "$IFACE" con-name "$PROFILE" \
    wifi.mode ap \
    wifi.ssid "$SSID" \
    802-11-wireless.band bg \
    802-11-wireless.channel "$CHANNEL" \
    wifi-sec.key-mgmt wpa-psk \
    wifi-sec.proto rsn \
    wifi-sec.pairwise ccmp \
    wifi-sec.pmf disable \
    wifi-sec.psk "$PASSWORD" \
    ipv4.method shared \
    connection.autoconnect yes
fi

nmcli connection up "$PROFILE"
echo "[start_ap] hotspot up: ssid=$SSID channel=$CHANNEL"
nmcli -t -f GENERAL.CONNECTION,IP4.ADDRESS device show "$IFACE" || true
