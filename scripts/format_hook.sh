#!/usr/bin/env bash
# Claude Code PostToolUse hook (P56): keep edited Python lint-clean, one file at a time.
#
# Root CLAUDE.md's working protocol requires formatting and type checking after every component
# change. Before P56 no linter was installed and there was no target to run, so the instruction
# could not be enforced.
# This closes the lint half at the cheapest possible moment — the edit itself.
#
# Scope is deliberately one file:
#   * `ruff check --fix` applies only ruff's SAFE fixes (import order, f-strings). Unsafe fixes
#     (removing an unused import that may be a re-export) are never applied behind the author's back.
#   * `ruff format` is NOT run. It would rewrite ~99 of the repo's 167 Python files on first touch,
#     burying the actual change and tripping the Stop hook's `git status` scoping on pure whitespace.
#     `make format` exists for when that normalisation is wanted deliberately.
#
# Exits 2 — a blocking error — when findings remain that ruff cannot fix itself, so the output goes
# back to the model to correct rather than to the user as noise.
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RUFF="$ROOT/.venv/bin/ruff"

# No linter installed (a fresh clone before `make setup`) → do nothing, cost nothing.
[ -x "$RUFF" ] || exit 0

# The hook payload arrives on stdin: {"tool_name": ..., "tool_input": {"file_path": ...}, ...}
payload="$(cat)"
file="$(
  printf '%s' "$payload" | "$ROOT/.venv/bin/python" -c \
    'import json,sys
try:
    print(json.load(sys.stdin).get("tool_input", {}).get("file_path", "") or "")
except Exception:
    print("")' 2>/dev/null
)"

[ -n "$file" ] || exit 0
[ -f "$file" ] || exit 0
case "$file" in
  *.py) ;;
  *) exit 0 ;;
esac
# Only files inside this repo; ruff.toml governs nothing outside it.
case "$file" in
  "$ROOT"/*) ;;
  *) exit 0 ;;
esac

cd "$ROOT" || exit 0

"$RUFF" check --fix --quiet "$file" >/dev/null 2>&1

if ! remaining="$("$RUFF" check --output-format concise "$file" 2>&1)"; then
  printf 'Lint findings ruff could not fix automatically in %s:\n\n' "${file#"$ROOT"/}"
  printf '%s\n' "$remaining"
  printf '\nFix these before finishing (`make lint` checks the whole tree).\n'
  exit 2
fi

exit 0
