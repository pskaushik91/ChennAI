#!/usr/bin/env bash
# Start the full ChennAI stack locally in dependency order:
#   six simulators (8101-8106) -> Atlatica ingestion -> retrieval (8200) ->
#   MCP gateway (8300) -> public API (8400) -> chat UI (5173).
# Idempotent-ish: a port already serving is left alone. Logs + pidfiles go to .run/.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PY="$ROOT/.venv/bin/python"
RUN_DIR="$ROOT/.run"
mkdir -p "$RUN_DIR"

port_up() { curl -sf "http://127.0.0.1:$1$2" >/dev/null 2>&1; }

wait_for() { # host_port path name
  for _ in $(seq 1 40); do
    port_up "$1" "$2" && { echo "  ✓ $3 ready"; return 0; }
    sleep 0.5
  done
  echo "  ✗ $3 did not become ready" >&2
  return 1
}

start_py() { # name port app-dir uvicorn-target
  local name="$1" port="$2" appdir="$3" target="$4"
  if port_up "$port" "/health"; then echo "  • $name already up on $port"; return 0; fi
  echo "  ↑ starting $name on $port"
  ( cd "$ROOT" && PYTHONPATH="$ROOT" nohup "$PY" -m uvicorn "$target" \
      --app-dir "$appdir" --port "$port" --log-level info \
      > "$RUN_DIR/$name.log" 2>&1 & echo $! > "$RUN_DIR/$name.pid" )
}

# The seed databases are GENERATED, not committed (deterministic — see data/seeds/generate.py).
# Without them the simulators start but serve nothing, and the failure surfaces much later as an
# empty/500 answer in the chat. Fail here instead, with the command that fixes it.
missing=()
for f in \
  data/seeds/_out/manifest.json \
  services/madrisk-credit/madrisk_credit.sqlite \
  services/stress-analyzer/stress_analyzer.sqlite \
  services/limmon/lms.sqlite \
  services/marina/marina.sqlite \
  services/atlas-lineage/atlas_lineage.sqlite \
  services/work-management/work_management.sqlite
do
  [ -f "$ROOT/$f" ] || missing+=("$f")
done
if [ ${#missing[@]} -gt 0 ]; then
  echo "  ✗ seed data missing (${#missing[@]} file(s), e.g. ${missing[0]})" >&2
  echo "    Run 'make seeds' first — the databases are generated, not committed." >&2
  exit 1
fi

echo "ChennAI dev-up:"
start_py madrisk-credit   8101 services/madrisk-credit  madrisk_app.main:app
start_py stress-analyzer  8102 services/stress-analyzer  stress_app.main:app
start_py limmon           8103 services/limmon           limmon_app.main:app
start_py marina           8104 services/marina           marina_app.main:app
start_py atlas-lineage    8105 services/atlas-lineage    atlas_app.main:app
start_py work-management  8106 services/work-management  work_app.main:app

wait_for 8101 /health madrisk-credit
wait_for 8102 /health stress-analyzer
wait_for 8103 /health limmon
wait_for 8104 /health marina
wait_for 8105 /health atlas-lineage
wait_for 8106 /health work-management

# Build the Atlatica graph from the live atlas-lineage REST API (idempotent).
echo "  ↻ Atlatica ingestion (atlas-lineage → graph)"
PYTHONPATH="$ROOT" "$PY" -m knowledge.atlatica.ingestion.ingest > "$RUN_DIR/ingestion.log" 2>&1 \
  && echo "  ✓ Atlatica graph built" || { echo "  ✗ ingestion failed (see .run/ingestion.log)" >&2; exit 1; }

start_py atlatica-retrieval 8200 knowledge/atlatica/retrieval main:app
start_py mcp-gateway        8300 mcp/shared-gateway        gateway_app.main:app

# Phase 3 (P24): the running stack's agents drive tools over the stdio MCP server;
# the HTTP gateway (8300) stays up for the deterministic contract tests.
export GATEWAY_TRANSPORT="${GATEWAY_TRANSPORT:-stdio}"
echo "  • agent gateway transport: $GATEWAY_TRANSPORT"
start_py chennai-api        8400 interfaces/api            api_app.main:app

wait_for 8200 /health atlatica-retrieval
wait_for 8300 /health mcp-gateway
wait_for 8400 /health chennai-api

# UI dev server (only if node_modules present).
# Probed on `localhost`, not 127.0.0.1: Vite binds the `localhost` name, which resolves to ::1
# first on macOS, so the IPv4-only `port_up` reports it down even when it is serving. That made
# every re-run of this script launch a second Vite, which then died on `strictPort: true` and
# overwrote .run/analyst-ui.pid with a dead pid — leaving `dev-down` unable to stop the real one.
ui_up() { curl -sf "http://localhost:5173/" >/dev/null 2>&1; }
if [ -d "$ROOT/interfaces/analyst-ui/node_modules" ]; then
  if ui_up; then
    echo "  • analyst-ui already up on 5173"
  else
    echo "  ↑ starting analyst-ui on 5173"
    ( cd "$ROOT/interfaces/analyst-ui" && nohup npm run dev > "$RUN_DIR/analyst-ui.log" 2>&1 \
        & echo $! > "$RUN_DIR/analyst-ui.pid" )
  fi
else
  echo "  ! analyst-ui deps not installed (run: cd interfaces/analyst-ui && npm install)"
fi

echo "Stack is up. UI: http://localhost:5173  API: http://127.0.0.1:8400"
