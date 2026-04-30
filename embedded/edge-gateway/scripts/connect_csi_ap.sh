#!/usr/bin/env bash
set -euo pipefail

IFACE="${IFACE:-wlan0}"
SSID="${SSID:-CSI_TEST_AP}"
PASSWORD="${PASSWORD:-12345678}"
PROFILE="${PROFILE:-csi-test-ap}"
CHANNEL="${CHANNEL:-1}"

if ! command -v nmcli >/dev/null 2>&1; then
  echo "nmcli is required on the RPi to manage wlan0" >&2
  exit 1
fi

nmcli radio wifi on

if nmcli -t -f NAME connection show | grep -Fxq "$PROFILE"; then
  nmcli connection modify "$PROFILE" \
    connection.interface-name "$IFACE" \
    connection.autoconnect yes \
    wifi.ssid "$SSID" \
    802-11-wireless.band bg \
    802-11-wireless.channel "$CHANNEL" \
    wifi-sec.key-mgmt wpa-psk \
    wifi-sec.psk "$PASSWORD"
else
  nmcli connection add type wifi ifname "$IFACE" con-name "$PROFILE" ssid "$SSID"
  nmcli connection modify "$PROFILE" \
    connection.autoconnect yes \
    802-11-wireless.band bg \
    802-11-wireless.channel "$CHANNEL" \
    wifi-sec.key-mgmt wpa-psk \
    wifi-sec.psk "$PASSWORD"
fi

nmcli connection up "$PROFILE" ifname "$IFACE" || echo "[connect_csi_ap] AP not found yet - profile saved, will connect when TX is up"
nmcli -t -f GENERAL.CONNECTION,IP4.ADDRESS device show "$IFACE" || true
