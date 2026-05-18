export UI_URL="${UI_URL:-http://127.0.0.1:8765}"

hereo_control() {
  action="$1"
  curl -sS -X POST "$UI_URL/api/control" \
    -H "Content-Type: application/json" \
    -d "{\"action\":\"$action\"}" | python3 -m json.tool
}

hello() {
  hereo_control hello_probe
}

timesync() {
  hereo_control timesync
}

role_resync() {
  hereo_control role_resync
}

scan_active() {
  hereo_control scan_active
}

esp_stop() {
  hereo_control stop
}

status() {
  curl -sS "$UI_URL/api/status" | python3 -m json.tool | head -n 80
}

events() {
  curl -sS "$UI_URL/api/events" | python3 -m json.tool | tail -n 80
}

clear
echo "HERE:O re-request console"
echo
echo "Available commands:"
echo "  hello        # HELLO probe via timesync + scan-active rebroadcast"
echo "  timesync     # TIMESYNC broadcast"
echo "  role_resync  # SWITCH_ROLE rebroadcast using current alive nodes"
echo "  scan_active  # SET_SCAN_ACTIVE rebroadcast"
echo "  esp_stop     # STOP broadcast to ESP nodes"
echo "  status       # print current gateway status"
echo "  events       # print recent events"
echo
echo "Detach: Ctrl+A then D"
echo
