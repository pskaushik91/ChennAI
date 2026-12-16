# ChennAI — developer entry points.
# Single shared virtualenv at ./.venv (decision P1).

PY := ./.venv/bin/python
PIP := ./.venv/bin/pip
RUFF := ./.venv/bin/ruff

.PHONY: help setup seeds ingest ingest-full dev-up dev-down test test-contract test-structure eval eval-fast eval-live gate model-check gen gen-check agent-config-reset lint lint-fix format format-check typecheck-ui ui-install ui-test clean

help:
	@echo "ChennAI targets:"
	@echo "  setup        create venv, install platform (editable), install UI deps"
	@echo "  seeds        build canonical registry + generate seeds + load all six DBs"
	@echo "  ingest       incremental Atlatica graph refresh (P27; atlas-lineage must be up)"
	@echo "  ingest-full  full wipe-and-rebuild of the Atlatica graph"
	@echo "  dev-up       start sims(8101-8106), retrieval(8200), gateway(8300), api(8400), ui(5173)"
	@echo "               (agents use the stdio MCP transport by default — GATEWAY_TRANSPORT=stdio, P24)"
	@echo "  dev-down     stop the stack"
	@echo "  agent-config-reset  drop every saved Agent Canvas edit (appends a reset revision; P81)"
	@echo "  gen          regenerate the derived architecture/tool artifacts"
	@echo "  gen-check    fail if those artifacts are stale (also asserted by the contract suite)"
	@echo "  lint         ruff lint over the Python tree (config: ruff.toml)"
	@echo "  lint-fix     apply ruff's safe autofixes"
	@echo "  format       normalise Python formatting (opt-in; not run on save — P56)"
	@echo "  format-check report formatting drift without writing"
	@echo "  typecheck-ui tsc --noEmit over the chat UI"
	@echo "  test         run all pytest suites (includes eval)"
	@echo "  test-structure  structural guards: config literals, layering, one client, sizes (P65)"
	@echo "  eval-fast    routing/tool/grounding eval — no seeds, no stack, zero skips (P52)"
	@echo "  eval         full eval incl. S7-S9 cross-domain on real tool output (needs stack)"
	@echo "  eval-live    S7-S9 against the configured model — 3 turns (needs .env + stack)"
	@echo "  ui-test      run UI component tests (vitest)"
	@echo "  gate         run the live-LLM gate smoke (needs .env + stack)"
	@echo "  model-check  live capability probe of every allow-listed model (needs .env; not in gate)"

setup:
	test -d .venv || python3 -m venv .venv
	$(PIP) install --quiet --upgrade pip
	$(PIP) install --quiet -c constraints.txt -e './platform[dev]'
	cd interfaces/analyst-ui && npm install --no-audit --no-fund --loglevel=error

seeds:
	$(PY) -m data.canonical.build
	$(PY) -m data.seeds.generate
	cd services/madrisk-credit   && PYTHONPATH=$(CURDIR) $(CURDIR)/.venv/bin/python -m madrisk_app.seed_loader
	cd services/stress-analyzer  && PYTHONPATH=$(CURDIR) $(CURDIR)/.venv/bin/python -m stress_app.seed_loader
	cd services/limmon              && PYTHONPATH=$(CURDIR) $(CURDIR)/.venv/bin/python -m limmon_app.seed_loader
	cd services/marina           && PYTHONPATH=$(CURDIR) $(CURDIR)/.venv/bin/python -m marina_app.seed_loader
	cd services/atlas-lineage    && PYTHONPATH=$(CURDIR) $(CURDIR)/.venv/bin/python -m atlas_app.seed_loader
	cd services/work-management  && PYTHONPATH=$(CURDIR) $(CURDIR)/.venv/bin/python -m work_app.seed_loader

ingest:  # requires atlas-lineage (8105) running; incremental delta upsert (P27)
	PYTHONPATH=$(CURDIR) $(PY) -m knowledge.atlatica.ingestion.ingest

ingest-full:  # wipe-and-rebuild the Atlatica graph
	PYTHONPATH=$(CURDIR) $(PY) -m knowledge.atlatica.ingestion.ingest --full

dev-up:
	bash scripts/dev_up.sh

dev-down:
	bash scripts/dev_down.sh

agent-config-reset:
	PYTHONPATH=$(CURDIR) $(PY) -m agentconfig reset

# Derive the UI architecture metadata, tool catalogue, and mcp/CLAUDE.md registry tables from
# registry.py + the agent specs + the FastAPI routes, so they cannot drift (see the script docstring).
gen:
	PYTHONPATH=$(CURDIR) $(PY) scripts/gen_artifacts.py
	cd interfaces/analyst-ui && npm run --silent gen:types  # contract types from the schema just written (T6.4)

gen-check:
	PYTHONPATH=$(CURDIR) $(PY) scripts/gen_artifacts.py --check

# Lint & format (P56). Root CLAUDE.md §6 asks for formatting and type checking after every
# component change; before P56 neither existed and the instruction was unenforceable.
#   lint         the gate. Clean tree = zero findings; the PostToolUse hook keeps it that way.
#   format       deliberately NOT run on save. `ruff format` rewrites ~99 of 167 files on a first
#                pass, which would bury real changes and trip the Stop hook's diff scoping.
lint:
	$(RUFF) check .

lint-fix:
	$(RUFF) check --fix .

format:
	$(RUFF) format .

format-check:
	$(RUFF) format --check .

typecheck-ui:
	cd interfaces/analyst-ui && npx tsc -b --noEmit

test:
	PYTHONPATH=$(CURDIR) $(PY) -m pytest tests -q

test-contract:
	PYTHONPATH=$(CURDIR) $(PY) -m pytest tests/contract -q

# Structural guard suite (P65): pure AST + git, no stack, no model, ~1s. Enforces the coding
# standards in CODE_REFACTOR_IMPLEMENTATION_PLAN.md Appendix A; current offenders are listed in
# tests/structure/allowlist.toml with the task that removes each. Also run by the Stop hook.
test-structure:
	PYTHONPATH=$(CURDIR) $(PY) -m pytest tests/structure -q

# Evaluation suite (P52). Three scopes, split by what they depend on — because a suite that can
# silently skip must never be the thing guarding a change.
#   eval-fast  no seeds, no stack, no model, and EVAL_FAIL_ON_SKIP makes any skip a failure.
#              This is what the Stop hook runs.
#   eval       adds S7-S9 cross-domain grading against real tool output; skips without the stack.
#              Already covered by `make test`, which runs all of tests/.
#   eval-live  the only tier where a real model chooses the tools and writes the prose.
eval-fast:
	EVAL_FAIL_ON_SKIP=1 PYTHONPATH=$(CURDIR) $(PY) -m pytest \
	  tests/evaluation/test_grading_unit.py tests/evaluation/test_routing.py \
	  tests/evaluation/test_unresolved_entity.py \
	  tests/evaluation/test_display_name_resolution.py -q -rs

eval:
	PYTHONPATH=$(CURDIR) $(PY) -m pytest tests/evaluation -q -rs

eval-live:
	PYTHONPATH=$(CURDIR):$(CURDIR)/tests/evaluation $(PY) scripts/eval_live.py

gate:
	PYTHONPATH=$(CURDIR) $(PY) scripts/live_smoke.py

# Deliberately separate from `gate` (P51): a per-model capability probe is a different concern
# from product-behaviour smoke, and the live budget in tests/CLAUDE.md is pinned to the latter.
model-check:
	PYTHONPATH=$(CURDIR) $(PY) scripts/live_model_check.py

ui-install:
	cd interfaces/analyst-ui && npm install --no-audit --no-fund --loglevel=error

ui-test:
	cd interfaces/analyst-ui && npx vitest run

clean:
	rm -f services/*/*.sqlite
	rm -rf data/seeds/_out .run
