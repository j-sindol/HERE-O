#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
LOG_FILE="${LOG_FILE:-$PROJECT_DIR/tmp/gateway.screen.log}"

mkdir -p "$(dirname "$LOG_FILE")"
touch "$LOG_FILE"

echo "[run_log] following $LOG_FILE"
echo "[run_log] detach screen with: Ctrl+A then D"
echo

exec tail -n 80 -F "$LOG_FILE"
