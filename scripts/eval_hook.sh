#!/usr/bin/env bash
# Claude Code Stop hook (P52, widened by P65): structural guards, fast evaluation, and the
# generated-artifact staleness check.
#
# The structural guards run when any source tree changed; eval-fast + gen-check run only when
# something under agents/, mcp/ or platform/contracts/ changed, so an ordinary conversation costs
# nothing. Exits 2 — a blocking error — on failure, which feeds the output back to the model to fix
# rather than surfacing it to the user.
#
# Deliberately narrow: `make eval-fast` has no seeds, no stack and no model dependency, and
# EVAL_FAIL_ON_SKIP makes any skip a failure. Anything requiring the stack is excluded on purpose;
# a hook that goes green because every test skipped would convert "unverified" into "verified".
#
# Automates what root CLAUDE.md's working protocol already requires after a component change.
# `gen-check` is here because a stale tool catalogue fails the contract suite anyway — catching
# it at turn end is strictly earlier and cheaper.
set -uo pipefail

cd "$(dirname "$0")/.." || exit 0

# Structural guards (P65) watch EVERY source tree — a layering or config-literal regression can
# start anywhere — so they get the wide filter. They are pure AST + git and take about a second.
if git status --porcelain -- agents mcp platform services knowledge memory interfaces data scripts \
     tests config Makefile ruff.toml pytest.ini 2>/dev/null | grep -q .; then
  if ! out=$(make test-structure 2>&1); then
    printf 'Stop hook: test-structure FAILED (structural guards, P65).\n\n'
    printf '%s\n' "$out" | tail -40
    exit 2
  fi
fi

# Behavioural checks keep their narrow filter: nothing relevant touched → say nothing, cost nothing.
if ! git status --porcelain -- agents mcp platform/contracts 2>/dev/null | grep -q .; then
  exit 0
fi

if ! out=$(make eval-fast gen-check 2>&1); then
  printf 'Stop hook: eval-fast / gen-check FAILED after changes under agents|mcp|platform/contracts.\n\n'
  printf '%s\n' "$out" | tail -40
  exit 2
fi

exit 0
