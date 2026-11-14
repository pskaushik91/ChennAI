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

# Every process row (name kind host port app_dir target health_path) comes from
# config/services.toml through the settings CLI (P66) — this script holds no port or host literal.
# Captured into a variable and checked, because a failed `< <(cmd)` would pass silently under set -e.
# (bash 3.2 on macOS: no mapfile / associative arrays.)
procs() { # group -> rows on stdout
  local out
  if ! out="$(PYTHONPATH="$ROOT" "$PY" -m chennai_platform.shared.settings_cli --processes --group "$1")"; then
    echo "  ✗ could not read process group '$1' from config/services.toml" >&2
    exit 1
  fi
  printf '%s\n' "$out"
}

port_up() { curl -sf "http://$1:$2$3" >/dev/null 2>&1; }  # host port path

wait_for() { # host port path name
  for _ in $(seq 1 40); do
    port_up "$1" "$2" "$3" && { echo "  ✓ $4 ready"; return 0; }
    sleep 0.5
  done
  echo "  ✗ $4 did not become ready" >&2
  return 1
}

start_py() { # name host port app-dir uvicorn-target health-path
  local name="$1" host="$2" port="$3" appdir="$4" target="$5" health="$6"
  if port_up "$host" "$port" "$health"; then echo "  • $name already up on $port"; return 0; fi
  echo "  ↑ starting $name on $port"
  ( cd "$ROOT" && PYTHONPATH="$ROOT" nohup "$PY" -m uvicorn "$target" \
      --app-dir "$appdir" --port "$port" --log-level info \
      > "$RUN_DIR/$name.log" 2>&1 & echo $! > "$RUN_DIR/$name.pid" )
}

start_group() { # group
  local rows name kind host port appdir target health
  rows="$(procs "$1")" || exit 1
  while read -r name kind host port appdir target health; do
    if [ "$kind" = "uvicorn" ]; then
      start_py "$name" "$host" "$port" "$appdir" "$target" "$health"
    fi
  done <<< "$rows"
}

wait_group() { # group
  local rows name kind host port appdir target health
  rows="$(procs "$1")" || exit 1
  while read -r name kind host port appdir target health; do
    wait_for "$host" "$port" "$health" "$name" || exit 1
  done <<< "$rows"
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
start_group simulators
wait_group simulators

# Build the Atlatica graph from the live atlas-lineage REST API (idempotent).
echo "  ↻ Atlatica ingestion (atlas-lineage → graph)"
PYTHONPATH="$ROOT" "$PY" -m knowledge.atlatica.ingestion.ingest > "$RUN_DIR/ingestion.log" 2>&1 \
  && echo "  ✓ Atlatica graph built" || { echo "  ✗ ingestion failed (see .run/ingestion.log)" >&2; exit 1; }

start_group knowledge
start_group gateway

# Phase 3 (P24): the running stack's agents drive tools over the stdio MCP server;
# the HTTP gateway stays up for the deterministic contract tests.
export GATEWAY_TRANSPORT="${GATEWAY_TRANSPORT:-stdio}"
echo "  • agent gateway transport: $GATEWAY_TRANSPORT"
start_group api

wait_group knowledge
wait_group gateway
wait_group api

# UI dev server (only if node_modules present). Probed on its own configured host (`localhost`, not
# 127.0.0.1): Vite binds the `localhost` name, which resolves to ::1 first on macOS, so an IPv4-only
# probe reports it down even when it is serving. That made every re-run of this script launch a
# second Vite, which then died on `strictPort: true` and overwrote .run/analyst-ui.pid with a dead
# pid — leaving `dev-down` unable to stop the real one.
read -r ui_name ui_kind ui_host ui_port ui_dir ui_script ui_health <<< "$(procs ui)"
if [ -d "$ROOT/$ui_dir/node_modules" ]; then
  if port_up "$ui_host" "$ui_port" "$ui_health"; then
    echo "  • $ui_name already up on $ui_port"
  else
    echo "  ↑ starting $ui_name on $ui_port"
    ( cd "$ROOT/$ui_dir" && nohup npm run "$ui_script" > "$RUN_DIR/$ui_name.log" 2>&1 \
        & echo $! > "$RUN_DIR/$ui_name.pid" )
  fi
else
  echo "  ! $ui_name deps not installed (run: cd $ui_dir && npm install)"
fi

read -r _n _k api_host api_port _rest <<< "$(procs api)"
echo "Stack is up. UI: http://$ui_host:$ui_port  API: http://$api_host:$api_port"
