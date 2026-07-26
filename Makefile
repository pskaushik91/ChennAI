# ChennAI POC — developer entry points (Phases 1–3).
# Single shared virtualenv at ./.venv (decision P1).

PY := ./.venv/bin/python
PIP := ./.venv/bin/pip

.PHONY: help setup seeds ingest ingest-full dev-up dev-down test test-contract gate gen gen-check ui-install ui-test clean

help:
	@echo "ChennAI targets:"
	@echo "  setup        create venv, install platform (editable), install UI deps"
	@echo "  seeds        build canonical registry + generate seeds + load all six DBs"
	@echo "  ingest       incremental Atlatica graph refresh (P27; atlas-lineage must be up)"
	@echo "  ingest-full  full wipe-and-rebuild of the Atlatica graph"
	@echo "  dev-up       start sims(8101-8106), retrieval(8200), gateway(8300), api(8400), ui(5173)"
	@echo "               (agents use the stdio MCP transport by default — GATEWAY_TRANSPORT=stdio, P24)"
	@echo "  dev-down     stop the stack"
	@echo "  gen          regenerate the derived architecture/tool artifacts"
	@echo "  gen-check    fail if those artifacts are stale (also asserted by the contract suite)"
	@echo "  test         run all pytest suites"
	@echo "  ui-test      run UI component tests (vitest)"
	@echo "  gate         run the live-LLM gate smoke (needs .env + stack)"

setup:
	test -d .venv || python3 -m venv .venv
	$(PIP) install --quiet --upgrade pip
	$(PIP) install --quiet -e ./platform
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

# Derive the UI architecture metadata, tool catalogue, and mcp/CLAUDE.md registry tables from
# registry.py + the agent specs + the FastAPI routes, so they cannot drift (see the script docstring).
gen:
	PYTHONPATH=$(CURDIR) $(PY) scripts/gen_artifacts.py

gen-check:
	PYTHONPATH=$(CURDIR) $(PY) scripts/gen_artifacts.py --check

test:
	PYTHONPATH=$(CURDIR) $(PY) -m pytest tests -q

test-contract:
	PYTHONPATH=$(CURDIR) $(PY) -m pytest tests/contract -q

gate:
	PYTHONPATH=$(CURDIR) $(PY) scripts/live_smoke.py

ui-install:
	cd interfaces/analyst-ui && npm install --no-audit --no-fund --loglevel=error

ui-test:
	cd interfaces/analyst-ui && npx vitest run

clean:
	rm -f services/*/*.sqlite
	rm -rf data/seeds/_out .run
