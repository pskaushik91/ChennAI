"""Shared pytest configuration.

The agent runtime, orchestrator, and API are async (P45), so their tests are coroutines.
We drive them with **anyio**, whose pytest plugin ships with the already-installed `anyio`
dependency — no new test dependency, and `make test` is unchanged.

Async tests opt in with `pytestmark = pytest.mark.anyio` (module scope) or the per-test
marker. This fixture pins the backend to asyncio; ChennAI has no trio path.
"""

from __future__ import annotations

import pytest


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def _isolated_agent_config(monkeypatch, tmp_path):
    """Every test gets its own empty Agent Canvas store (P81): saved edits persist across runs,
    so no test may ever read a developer's own configuration."""
    monkeypatch.setenv("AGENT_CONFIG_DB", str(tmp_path / "agent_config.db"))
