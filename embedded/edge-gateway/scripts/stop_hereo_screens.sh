#!/usr/bin/env bash
set -euo pipefail

names=("$@")
if [[ "${#names[@]}" -eq 0 ]]; then
  names=(gateway log status smoke request)
fi

for short_name in "${names[@]}"; do
  name="$short_name"
  if [[ "$name" != hereo_* ]]; then
    name="hereo_$name"
  fi
  echo "[stop] $name"
  screen -S "$name" -X quit >/dev/null 2>&1 || true
done

screen -ls | grep hereo || true
