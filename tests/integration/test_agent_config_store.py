"""The Agent Canvas store (P81, plan T2.1): append-only revisions with a stale-revision check."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from chennai_platform.contracts import AgentConfigDocument, AgentOverride

from agentconfig import AgentConfigStore, StaleRevision

ROOT = Path(__file__).resolve().parents[2]


def _doc(goal: str = "x") -> AgentConfigDocument:
    from chennai_platform.contracts import PromptOverride

    return AgentConfigDocument(agents={"limmon": AgentOverride(prompt=PromptOverride(sections={"goal": goal}))})


@pytest.fixture()
def store(tmp_path: Path):
    s = AgentConfigStore(tmp_path / "cfg.db")
    yield s
    s.close()


def test_an_empty_store_is_revision_zero(store: AgentConfigStore) -> None:
    assert store.current() == (0, AgentConfigDocument())


def test_save_appends_revision_one(store: AgentConfigStore) -> None:
    assert store.save(_doc(), 0, "save", ["limmon"]) == 1
    assert store.current() == (1, _doc())
    assert store.save(_doc("y"), 1, "save", ["limmon"]) == 2
    assert store.current() == (2, _doc("y"))


def test_a_stale_save_raises_and_writes_nothing(store: AgentConfigStore) -> None:
    store.save(_doc(), 0, "save", ["limmon"])
    with pytest.raises(StaleRevision):
        store.save(_doc("late"), 0, "save", ["limmon"])
    assert store.current() == (1, _doc())


def test_an_explicit_path_beats_the_env_var(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AGENT_CONFIG_DB", str(tmp_path / "env.db"))
    s = AgentConfigStore(tmp_path / "explicit.db")
    s.close()
    assert (tmp_path / "explicit.db").exists() and not (tmp_path / "env.db").exists()


def test_the_env_var_is_the_default(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AGENT_CONFIG_DB", str(tmp_path / "env.db"))
    AgentConfigStore().close()
    assert (tmp_path / "env.db").exists()


def test_a_corrupt_document_makes_current_raise(tmp_path: Path) -> None:
    import libsql_client

    s = AgentConfigStore(tmp_path / "c.db")
    s.save(_doc(), 0, "save", ["limmon"])
    s.close()
    raw = libsql_client.create_client_sync(url=f"file:{tmp_path / 'c.db'}")
    raw.execute("UPDATE revisions SET document = '{not json'")
    raw.close()
    s = AgentConfigStore(tmp_path / "c.db")
    try:
        with pytest.raises(ValueError):
            s.current()
    finally:
        s.close()


def test_the_reset_cli_appends_reset_all_and_exits(tmp_path: Path) -> None:
    db = tmp_path / "cli.db"
    s = AgentConfigStore(db)
    s.save(_doc(), 0, "save", ["limmon"])
    s.close()
    env = {"AGENT_CONFIG_DB": str(db), "PATH": "", "PYTHONPATH": str(ROOT)}
    out = subprocess.run([sys.executable, "-m", "agentconfig", "reset"], cwd=ROOT, env=env,
                         capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    s = AgentConfigStore(db)
    try:
        assert s.current() == (2, AgentConfigDocument())
    finally:
        s.close()
