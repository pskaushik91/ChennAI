"""`chennai_platform.shared.settings` — defaults equal the pre-refactor literals; every env name works.

Refactor plan T1.1 (P66). The defaults below are the literals that were scattered across 14 modules
before ``config/services.toml`` existed; asserting them here is what proves the move changed no
behaviour. No stack, no network.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from chennai_platform.shared.settings import (
    REPO_ROOT,
    load_settings,
    service_db_path,
    service_seed_artifact,
)

SIMULATORS = {
    "madrisk-credit": (8101, "MADRISK", "madrisk_credit.sqlite", "madrisk_credit.json"),
    "stress-analyzer": (8102, "STRESS", "stress_analyzer.sqlite", "stress_analyzer.json"),
    "limmon": (8103, "LIMMON", "lms.sqlite", "lms.json"),
    "marina": (8104, "MARINA", "marina.sqlite", "marina.json"),
    "atlas-lineage": (8105, "ATLAS", "atlas_lineage.sqlite", "atlas_lineage.json"),
    "work-management": (8106, "WORK", "work_management.sqlite", "work_management.json"),
}
_ALL_ENV = [
    "GATEWAY_BASE_URL", "RETRIEVAL_BASE_URL", "GATEWAY_UPSTREAM_TIMEOUT", "SPECIALIST_TIMEOUT_SECONDS",
    "MAX_CONCURRENT_SPECIALISTS", "EVALUATOR_TIMEOUT_SECONDS", "LLM_TIMEOUT_SECONDS",
    "GATEWAY_TRANSPORT", "CHAT_MEMORY_DB", "ATLATICA_GRAPH_DB", "MARINA_FX_SEED_ARTIFACT",
    "AGENT_CONFIG_DB", "AGENT_CONFIG_WRITABLE",
    "API_BASE_URL", "UI_BASE_URL",
    *(f"{p}_{s}" for _, p, _, _ in SIMULATORS.values() for s in ("BASE_URL", "DB_PATH", "SEED_ARTIFACT")),
]


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for name in _ALL_ENV:
        monkeypatch.delenv(name, raising=False)


def test_defaults_equal_the_pre_refactor_literals() -> None:
    s = load_settings()
    for name, (port, *_rest) in SIMULATORS.items():
        assert s.url(name) == f"http://127.0.0.1:{port}"
    assert s.url("atlatica-retrieval") == "http://127.0.0.1:8200"
    assert s.url("mcp-gateway") == "http://127.0.0.1:8300"
    assert s.url("chennai-api") == "http://127.0.0.1:8400"
    assert s.url("analyst-ui") == "http://localhost:5173"
    t = s.timeouts
    assert (t.llm, t.specialist, t.evaluator, t.gateway_http, t.gateway_stdio,
            t.gateway_upstream, t.retrieval, t.ingestion) == (60, 90, 20, 15, 30, 10, 5, 10)
    assert s.max_concurrent_specialists == 4
    assert s.gateway_transport == "http"
    assert s.chat_memory_db == REPO_ROOT / "memory" / "_data" / "chat_memory.db"
    assert s.atlatica_graph_db == REPO_ROOT / "knowledge" / "atlatica" / "_data" / "atlatica_graph.db"
    assert s.cors_origins == ("http://localhost:5173", "http://127.0.0.1:5173")


def test_simulator_files_default_to_the_service_local_paths() -> None:
    for name, (_port, _prefix, db_file, seed) in SIMULATORS.items():
        app_dir = REPO_ROOT / load_settings().processes[name].app_dir
        assert service_db_path(name) == app_dir / db_file
        assert service_seed_artifact(name) == REPO_ROOT / "data" / "seeds" / "_out" / seed
    assert service_seed_artifact("marina", "fx") == REPO_ROOT / "data" / "seeds" / "_out" / "fx_rates.json"


def test_every_existing_env_name_still_overrides(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("GATEWAY_BASE_URL", "http://gw.test:1")
    monkeypatch.setenv("RETRIEVAL_BASE_URL", "http://ret.test:2")
    monkeypatch.setenv("GATEWAY_UPSTREAM_TIMEOUT", "1.5")
    monkeypatch.setenv("SPECIALIST_TIMEOUT_SECONDS", "2.5")
    monkeypatch.setenv("EVALUATOR_TIMEOUT_SECONDS", "3.5")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "4.5")
    monkeypatch.setenv("MAX_CONCURRENT_SPECIALISTS", "7")
    monkeypatch.setenv("GATEWAY_TRANSPORT", "STDIO")
    monkeypatch.setenv("CHAT_MEMORY_DB", str(tmp_path / "m.db"))
    monkeypatch.setenv("ATLATICA_GRAPH_DB", str(tmp_path / "g.db"))
    monkeypatch.setenv("MARINA_FX_SEED_ARTIFACT", str(tmp_path / "fx.json"))
    for _port, prefix, _db, _seed in SIMULATORS.values():
        monkeypatch.setenv(f"{prefix}_BASE_URL", f"http://{prefix.lower()}.test")
        monkeypatch.setenv(f"{prefix}_DB_PATH", str(tmp_path / f"{prefix}.sqlite"))
        monkeypatch.setenv(f"{prefix}_SEED_ARTIFACT", str(tmp_path / f"{prefix}.json"))

    s = load_settings()
    assert s.url("mcp-gateway") == "http://gw.test:1"
    assert s.url("atlatica-retrieval") == "http://ret.test:2"
    assert (s.timeouts.gateway_upstream, s.timeouts.specialist, s.timeouts.evaluator,
            s.timeouts.llm) == (1.5, 2.5, 3.5, 4.5)
    assert s.max_concurrent_specialists == 7
    assert s.gateway_transport == "stdio"
    assert s.chat_memory_db == tmp_path / "m.db"
    assert s.atlatica_graph_db == tmp_path / "g.db"
    assert service_seed_artifact("marina", "fx") == tmp_path / "fx.json"
    for name, (_port, prefix, _db, _seed) in SIMULATORS.items():
        assert s.url(name) == f"http://{prefix.lower()}.test"
        assert service_db_path(name) == tmp_path / f"{prefix}.sqlite"
        assert service_seed_artifact(name) == tmp_path / f"{prefix}.json"


def test_api_and_ui_follow_the_same_base_url_rule(monkeypatch) -> None:
    """The two overrides P66 added by making `<PREFIX>_BASE_URL` uniform (used by scripts/_api.py)."""
    monkeypatch.setenv("API_BASE_URL", "http://api.test:9")
    monkeypatch.setenv("UI_BASE_URL", "http://ui.test:8")
    s = load_settings()
    assert (s.url("chennai-api"), s.url("analyst-ui")) == ("http://api.test:9", "http://ui.test:8")


def test_env_change_before_construction_is_honoured(monkeypatch, tmp_path: Path) -> None:
    """Review focus 1: a settings object cached at import would return the first value."""
    monkeypatch.setenv("ATLATICA_GRAPH_DB", str(tmp_path / "first.db"))
    assert load_settings().atlatica_graph_db == tmp_path / "first.db"
    monkeypatch.setenv("ATLATICA_GRAPH_DB", str(tmp_path / "second.db"))
    assert load_settings().atlatica_graph_db == tmp_path / "second.db"


def test_source_system_lookup_maps_lms_to_limmon() -> None:
    assert load_settings().by_source_system("lms").name == "limmon"


def test_cli_prints_one_row_per_process_in_a_group() -> None:
    out = subprocess.run(
        [sys.executable, "-m", "chennai_platform.shared.settings_cli", "--processes", "--group", "simulators"],
        check=True, capture_output=True, text=True,
    ).stdout.splitlines()
    assert [row.split()[0] for row in out] == list(SIMULATORS)
    assert out[0].split() == ["madrisk-credit", "uvicorn", "127.0.0.1", "8101",
                              "services/madrisk-credit", "madrisk_app.main:app", "/health"]


def test_cli_fails_on_an_unknown_group() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "chennai_platform.shared.settings_cli", "--processes", "--group", "nope"],
        capture_output=True, text=True,
    )
    assert proc.returncode == 1
