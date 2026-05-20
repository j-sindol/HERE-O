#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
LOG_FILE="${LOG_FILE:-$PROJECT_DIR/tmp/gateway.screen.log}"
INIT_SCRIPT="${INIT_SCRIPT:-$SCRIPT_DIR/init_collection_run.sh}"

if [[ ! -x "$INIT_SCRIPT" ]]; then
  echo "[run_gateway] init script not found or not executable: $INIT_SCRIPT" >&2
  exit 1
fi

mkdir -p "$(dirname "$LOG_FILE")"
cd "$PROJECT_DIR"

echo "[run_gateway] starting gateway through init_collection_run.sh"
echo "[run_gateway] project=$PROJECT_DIR"
echo "[run_gateway] log=$LOG_FILE"
echo "[run_gateway] init=$INIT_SCRIPT"
echo "[run_gateway] detach screen with: Ctrl+A then D"
echo

"$INIT_SCRIPT" "$@" 2>&1 | tee -a "$LOG_FILE"
