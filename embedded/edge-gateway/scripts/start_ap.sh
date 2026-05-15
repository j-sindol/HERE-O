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
AP_BSSID="${AP_BSSID:-${BSSID:-D8:3A:DD:E9:2D:84}}"

if ! command -v nmcli >/dev/null 2>&1; then
  echo "nmcli is required" >&2
  exit 1
fi

echo "[start_ap] IFACE=$IFACE SSID=$SSID CHANNEL=$CHANNEL AP_BSSID=$AP_BSSID"

# 기존 프로필 있으면 재사용, 없으면 신규 생성
if nmcli -t -f NAME connection show | grep -Fxq "$PROFILE"; then
  nmcli connection modify "$PROFILE" \
    wifi.ssid "$SSID" \
    802-11-wireless.channel "$CHANNEL" \
    802-11-wireless.cloned-mac-address "$AP_BSSID" \
    802-11-wireless.powersave 2 \
    wifi-sec.psk "$PASSWORD"
else
  nmcli connection add type wifi ifname "$IFACE" con-name "$PROFILE" \
    wifi.mode ap \
    wifi.ssid "$SSID" \
    802-11-wireless.band bg \
    802-11-wireless.channel "$CHANNEL" \
    802-11-wireless.cloned-mac-address "$AP_BSSID" \
    802-11-wireless.powersave 2 \
    wifi-sec.key-mgmt wpa-psk \
    wifi-sec.proto rsn \
    wifi-sec.pairwise ccmp \
    wifi-sec.pmf disable \
    wifi-sec.psk "$PASSWORD" \
    ipv4.method shared \
    connection.autoconnect yes
fi

nmcli connection up "$PROFILE"
iw dev "$IFACE" set power_save off || true
echo "[start_ap] hotspot up: ssid=$SSID channel=$CHANNEL bssid=$AP_BSSID"
nmcli -t -f GENERAL.CONNECTION,IP4.ADDRESS device show "$IFACE" || true


# max_num_sta 검증 (8 초과인지 확인)
HOSTAPD_CONF=$(find /etc/hostapd /tmp/hostapd* /run -name "*.conf" 2>/dev/null | head -1 || true)
if [[ -n "$HOSTAPD_CONF" ]]; then
  CURRENT=$(grep "^max_num_sta=" "$HOSTAPD_CONF" 2>/dev/null | cut -d= -f2 || echo "")
  if [[ -z "$CURRENT" ]]; then
    echo "[start_ap] max_num_sta not set → default unlimited (OK)"
  elif [[ "$CURRENT" -gt 8 ]]; then
    echo "[start_ap] max_num_sta=$CURRENT (OK)"
  else
    echo "[start_ap] WARN: max_num_sta=$CURRENT <= 8, bumping to 9"
    sed -i "s/^max_num_sta=.*/max_num_sta=9/" "$HOSTAPD_CONF"
  fi
else
  echo "[start_ap] hostapd conf not found → max_num_sta default unlimited (OK)"
fi
