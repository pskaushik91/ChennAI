#!/usr/bin/env bash
# Stop the Phase-1 stack started by dev_up.sh (by pidfile, then by port fallback).
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_DIR="$ROOT/.run"

PY="$ROOT/.venv/bin/python"

# Every process (name + port) comes from config/services.toml through the settings CLI (P66);
# captured and checked, so a failure to read it is reported instead of stopping nothing silently.
if ! rows="$(PYTHONPATH="$ROOT" "$PY" -m chennai_platform.shared.settings_cli --processes)"; then
  echo "  ✗ could not read config/services.toml; nothing stopped" >&2
  exit 1
fi

while read -r name _kind _host _port _rest; do
  pf="$RUN_DIR/$name.pid"
  if [ -f "$pf" ]; then
    pid="$(cat "$pf")"
    if kill "$pid" >/dev/null 2>&1; then echo "  ✓ stopped $name (pid $pid)"; fi
    rm -f "$pf"
  fi
done <<< "$rows"

# Port fallback for anything left listening.
while read -r _name _kind _host port _rest; do
  pids="$(lsof -ti tcp:"$port" 2>/dev/null || true)"
  if [ -n "$pids" ]; then kill $pids >/dev/null 2>&1 && echo "  ✓ freed port $port"; fi
done <<< "$rows"

echo "Stack stopped."
