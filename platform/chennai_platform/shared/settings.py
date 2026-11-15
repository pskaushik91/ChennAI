"""The one reader of non-LLM runtime settings: endpoints, timeouts, paths (refactor plan T1.1, P66).

Every value has its default in the committed ``config/services.toml`` and an environment override.
:func:`load_settings` reads both **on every call** — nothing is cached at import — so a test or a
process that changes the environment before building a client gets the new value. Callers build
settings once, at construction, and pass the typed values inward ("read config at the edge").

LLM secrets and model names stay in ``.config`` (``.env`` + ``config/models.toml``); this module
never touches them. It imports nothing first-party, so anything may depend on it.

The shell scripts, which cannot import it, read the processes through ``settings_cli``.
"""

from __future__ import annotations

import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

# shared -> chennai_platform -> platform -> repo root
REPO_ROOT = Path(__file__).resolve().parents[3]
SERVICES_TOML = REPO_ROOT / "config" / "services.toml"

Transport = Literal["http", "stdio"]


@dataclass(frozen=True)
class ProcessSpec:
    """One local process from ``config/services.toml``."""

    name: str
    port: int
    app_dir: str
    target: str
    group: str
    env_prefix: str
    kind: Literal["uvicorn", "npm"] = "uvicorn"
    host: str = "127.0.0.1"   # the UI entry is "localhost": Vite binds ::1 first on macOS
    health_path: str = "/health"
    source_system: str | None = None
    db_file: str | None = None
    seed_artifacts: Mapping[str, str] | None = None

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"


@dataclass(frozen=True)
class Timeouts:
    """Seconds. See ``[timeouts]`` in ``config/services.toml`` for what each bounds."""

    llm: float
    specialist: float
    evaluator: float
    gateway_http: float
    gateway_stdio: float
    gateway_upstream: float
    retrieval: float
    ingestion: float


@dataclass(frozen=True)
class Settings:
    processes: Mapping[str, ProcessSpec]
    timeouts: Timeouts
    gateway_transport: Transport
    max_concurrent_specialists: int
    chat_memory_db: Path
    atlatica_graph_db: Path
    agent_config_db: Path
    seed_out_dir: Path
    cors_origins: tuple[str, ...]
    # False makes the Agent Canvas read-only for this deployment (there is no auth, root rule 10).
    agent_config_writable: bool = True
    # stdio MCP gateway process identity (T2.4): the caller the scope guard checks (None = unscoped
    # discovery/tests), and the correlation-ID fallback for a single-turn process.
    gateway_agent: str | None = None
    gateway_correlation_id: str | None = None

    def url(self, name: str) -> str:
        """Base URL of process ``name``: ``<ENV_PREFIX>_BASE_URL`` wins, else host:port from config."""
        spec = self.processes[name]
        return os.environ.get(f"{spec.env_prefix}_BASE_URL") or spec.base_url

    def by_source_system(self, source_system: str) -> ProcessSpec:
        """The simulator that serves canonical ``source_system`` (e.g. ``"lms"`` → limmon)."""
        for spec in self.processes.values():
            if spec.source_system == source_system:
                return spec
        raise KeyError(f"no process serves source system {source_system!r} in {SERVICES_TOML.name}")


# ---- reading ------------------------------------------------------------------------------------
# Existing environment names, kept exactly so no deployment or test has to change (T1.1).
_TIMEOUT_ENV = {
    "llm": "LLM_TIMEOUT_SECONDS",
    "specialist": "SPECIALIST_TIMEOUT_SECONDS",
    "evaluator": "EVALUATOR_TIMEOUT_SECONDS",
    "gateway_upstream": "GATEWAY_UPSTREAM_TIMEOUT",
}


def _read_toml() -> dict[str, Any]:
    try:
        with SERVICES_TOML.open("rb") as fh:
            return tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise RuntimeError(
            f"Could not read process configuration at config/{SERVICES_TOML.name}: {type(e).__name__}."
        ) from e


def _env(name: str) -> str | None:
    value = os.environ.get(name, "").strip()
    return value or None


def _processes(raw: dict[str, Any]) -> dict[str, ProcessSpec]:
    return {
        name: ProcessSpec(name=name, **{k: v for k, v in body.items()})
        for name, body in raw.get("processes", {}).items()
    }


def _flag(env_name: str, configured: Any, default: bool) -> bool:
    raw = _env(env_name)
    if raw is None:
        return bool(configured) if configured is not None else default
    return raw.lower() in ("1", "true", "yes", "on")


def _repo_path(env_name: str, configured: str) -> Path:
    return Path(_env(env_name) or REPO_ROOT / configured)


def _cors_origins(processes: Mapping[str, ProcessSpec]) -> tuple[str, ...]:
    """The UI origin under both host spellings: browsers send whichever the user typed."""
    ui = next((p for p in processes.values() if p.group == "ui"), None)
    if ui is None:
        return ()
    return (f"http://localhost:{ui.port}", f"http://127.0.0.1:{ui.port}")


def load_settings() -> Settings:
    """Read ``config/services.toml`` plus environment overrides. Never cached — call at construction."""
    raw = _read_toml()
    processes = _processes(raw)
    t = raw.get("timeouts", {})
    timeouts = Timeouts(**{
        field: float(_env(_TIMEOUT_ENV[field]) or t[field]) if field in _TIMEOUT_ENV else float(t[field])
        for field in Timeouts.__dataclass_fields__
    })
    runtime = raw.get("runtime", {})
    transport = (_env("GATEWAY_TRANSPORT") or runtime.get("gateway_transport", "http")).lower()
    paths = raw.get("paths", {})
    return Settings(
        processes=processes,
        timeouts=timeouts,
        gateway_transport="stdio" if transport == "stdio" else "http",
        max_concurrent_specialists=int(
            _env("MAX_CONCURRENT_SPECIALISTS") or runtime.get("max_concurrent_specialists", 4)),
        chat_memory_db=_repo_path("CHAT_MEMORY_DB", paths["chat_memory_db"]),
        atlatica_graph_db=_repo_path("ATLATICA_GRAPH_DB", paths["atlatica_graph_db"]),
        agent_config_db=_repo_path("AGENT_CONFIG_DB", paths["agent_config_db"]),
        agent_config_writable=_flag("AGENT_CONFIG_WRITABLE", runtime.get("agent_config_writable"), True),
        seed_out_dir=REPO_ROOT / paths["seed_out_dir"],
        cors_origins=_cors_origins(processes),
        gateway_agent=_env("GATEWAY_AGENT"),
        gateway_correlation_id=_env("GATEWAY_CORRELATION_ID"),
    )


def service_db_path(service: str) -> Path:
    """A simulator's private SQLite file: ``<PREFIX>_DB_PATH``, else ``<app_dir>/<db_file>``."""
    spec = load_settings().processes[service]
    if spec.db_file is None:
        raise KeyError(f"process {service!r} has no db_file in {SERVICES_TOML.name}")
    return Path(_env(f"{spec.env_prefix}_DB_PATH") or REPO_ROOT / spec.app_dir / spec.db_file)


def service_seed_artifact(service: str, kind: str = "seed") -> Path:
    """A simulator's seed JSON: ``<PREFIX>_SEED_ARTIFACT`` (or ``<PREFIX>_<KIND>_SEED_ARTIFACT``),
    else ``data/seeds/_out/<file>``."""
    settings = load_settings()
    spec = settings.processes[service]
    filename = (spec.seed_artifacts or {}).get(kind)
    if filename is None:
        raise KeyError(f"process {service!r} has no {kind!r} seed artifact in {SERVICES_TOML.name}")
    env_name = (f"{spec.env_prefix}_SEED_ARTIFACT" if kind == "seed"
                else f"{spec.env_prefix}_{kind.upper()}_SEED_ARTIFACT")
    return Path(_env(env_name) or settings.seed_out_dir / filename)
