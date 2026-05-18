#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: ./scripts/attach_hereo_screen.sh <gateway|log|status|request|list>

Detach from a screen with: Ctrl+A then D
EOF
}

target="${1:-}"
if [[ -z "$target" || "$target" == "-h" || "$target" == "--help" ]]; then
  usage
  exit 0
fi

if [[ "$target" == "list" ]]; then
  screen -ls | grep hereo || true
  exit 0
fi

case "$target" in
  gateway|log|status|request)
    name="hereo_$target"
    ;;
  hereo_gateway|hereo_log|hereo_status|hereo_request)
    name="$target"
    ;;
  *)
    echo "Unknown screen: $target" >&2
    usage >&2
    exit 1
    ;;
esac

if ! screen -ls | grep -Eq "[[:space:]][0-9]+[.]${name}[[:space:]]"; then
  echo "Screen is not running: $name" >&2
  echo "Run ./scripts/start_hereo_screens.sh first." >&2
  exit 1
fi

exec screen -d -r "$name"
