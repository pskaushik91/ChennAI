#!/usr/bin/env bash
# Stop the Phase-1 stack started by dev_up.sh (by pidfile, then by port fallback).
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_DIR="$ROOT/.run"

for name in madrisk-credit stress-analyzer limmon marina atlas-lineage work-management \
            atlatica-retrieval mcp-gateway chennai-api analyst-ui; do
  pf="$RUN_DIR/$name.pid"
  if [ -f "$pf" ]; then
    pid="$(cat "$pf")"
    if kill "$pid" >/dev/null 2>&1; then echo "  ✓ stopped $name (pid $pid)"; fi
    rm -f "$pf"
  fi
done

# Port fallback for anything left listening.
for port in 8101 8102 8103 8104 8105 8106 8200 8300 8400 5173; do
  pids="$(lsof -ti tcp:"$port" 2>/dev/null || true)"
  if [ -n "$pids" ]; then kill $pids >/dev/null 2>&1 && echo "  ✓ freed port $port"; fi
done

echo "Stack stopped."
