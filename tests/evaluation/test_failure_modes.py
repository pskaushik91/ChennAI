"""Failure-mode evaluation F1–F5 (deterministic; no live model).

F1 unavailable service, F2 ambiguous alias, F3 stale data, F4 malformed upstream, F5 conflict.
Also proves the tool-first guard blocks synthesis without a grounded result (agents rule 1).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from pydantic import ValidationError as PydanticValidationError

ROOT = Path(__file__).resolve().parents[2]

import madrisk_app.main as madrisk_main  # noqa: E402
import marina_app.main as marina_main  # noqa: E402
from chennai_platform.contracts import HvarResponse, NseResponse  # noqa: E402
from chennai_platform.contracts.agent_result import (  # noqa: E402
    AgentResult,
    AgentStatus,
    Claim,
    ClaimFact,
    ClaimMetric,
)
from chennai_platform.contracts.faults import FAULT_ENV_FLAG, FAULT_HEADER  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from madrisk_app import db as madrisk_db  # noqa: E402
from marina_app import db as marina_db  # noqa: E402

from agents._runtime import RegistryResolver, ToolFirstGuard  # noqa: E402
from agents._runtime.gateway import ToolInvocation  # noqa: E402
from agents.load import load_agent_module  # noqa: E402
from agents.orchestrator.conflicts import detect_conflicts  # noqa: E402
from agents.orchestrator.entities import detect_ambiguous  # noqa: E402
from tests._helpers import answer_via  # noqa: E402

MANIFEST = ROOT / "data" / "seeds" / "_out" / "manifest.json"
pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(
        not (madrisk_db.db_ready() and marina_db.db_ready() and MANIFEST.exists()),
        reason="DBs not seeded; run `make seeds`.",
    ),
]

madrisk = TestClient(madrisk_main.app)
marina = TestClient(marina_main.app)


# ---- F1: unavailable service ----------------------------------------------
def test_f1_unavailable_via_fault_hook():
    os.environ[FAULT_ENV_FLAG] = "1"
    try:
        r = madrisk.get("/api/v1/nse", params={"counterparty_id": "GS_001_NYC"},
                        headers={FAULT_HEADER: "unavailable"})
        assert r.status_code == 503
        assert r.json()["error"]["code"] == "UPSTREAM_UNAVAILABLE"
    finally:
        os.environ.pop(FAULT_ENV_FLAG, None)


def test_f1_fault_hook_off_by_default():
    # Without the env flag, the fault header is ignored (normal 200).
    os.environ.pop(FAULT_ENV_FLAG, None)
    r = madrisk.get("/api/v1/nse", params={"counterparty_id": "GS_001_NYC"},
                    headers={FAULT_HEADER: "unavailable"})
    assert r.status_code == 200


# ---- F2: ambiguous alias --------------------------------------------------
async def test_f2_ambiguous_alias_not_autopicked():
    amb = await detect_ambiguous("How exposed are we to Meridian?", RegistryResolver(), retrieval=None)
    assert amb is not None and len(amb[1]) >= 2


# ---- F3: stale data -------------------------------------------------------
def test_f3_hvar_marked_stale():
    body = marina.get("/api/v1/hvar").json()
    HvarResponse.model_validate(body)
    assert body["data_quality"] == "STALE"


# ---- F4: malformed upstream -----------------------------------------------
def test_f4_malformed_body_fails_schema_validation():
    os.environ[FAULT_ENV_FLAG] = "1"
    try:
        r = madrisk.get("/api/v1/nse", params={"counterparty_id": "GS_001_NYC"},
                        headers={FAULT_HEADER: "malformed"})
        assert r.status_code == 200  # 200 but schema-invalid
        # Named rather than blind: the gateway maps exactly this failure to MALFORMED_UPSTREAM,
        # so a different exception type here would mean the fault took a different path.
        with pytest.raises(PydanticValidationError):
            NseResponse.model_validate(r.json())
    finally:
        os.environ.pop(FAULT_ENV_FLAG, None)


# ---- F5: cross-system conflict --------------------------------------------
def test_f5_conflict_detected_and_flagged():
    f5 = json.loads(MANIFEST.read_text())["scenarios"]["F5"]
    nse = f5["expected"]["madrisk_nse_usd"]
    util = f5["expected"]["lms_utilized_usd"]
    name = "Thames Energy PLC (demo)"
    # T7.1 (P72): conflicts are detected from the structured facts the builders set, never from the
    # claim prose — so the fixture carries them. The assertion is unchanged.
    cp = f5["counterparty_id"]
    nse_result = AgentResult(agent="nse-stress", status=AgentStatus.OK, correlation_id="c",
                             claims=[Claim(text=f"{name} NSE is $0.23B as of 2026-07-01.", value=nse,
                                           unit="USD", source_system="madrisk-credit",
                                           tool="credit_risk.get_nse", as_of_date="2026-07-01",
                                           data_quality="COMPLETE",
                                           fact=ClaimFact(entity_id=cp, entity_name=name,
                                                          metric=ClaimMetric.NSE, value=nse))])
    limmon_result = AgentResult(agent="limmon", status=AgentStatus.OK, correlation_id="c",
                             claims=[Claim(text=f"{name} — Entity limit [ENTITY] — limit $0.50B, "
                                                f"utilized ${util/1e9:.2f}B (X%).", value=100.0,
                                           unit="%", source_system="lms", tool="limits.get_status",
                                           as_of_date="2026-07-01", data_quality="COMPLETE",
                                           fact=ClaimFact(entity_id=cp, entity_name=name,
                                                          metric=ClaimMetric.LIMIT_UTILIZED, value=util))])
    conflicts = detect_conflicts([nse_result, limmon_result])
    assert conflicts and "conflict" in conflicts[0].lower()


# ---- tool-first guard (agents rule 1) -------------------------------------
async def test_guard_blocks_synthesis_without_tool_result():
    """An LLM that tries to answer without calling any data tool yields FAILED, no claims."""
    from types import SimpleNamespace

    class NoToolLLM:
        def __init__(self):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

        async def _create(self, **kwargs):
            # Never emits a tool call — just tries to answer directly.
            msg = SimpleNamespace(content="Goldman utilization is 87%.", tool_calls=None)
            return SimpleNamespace(choices=[SimpleNamespace(message=msg)])

    class DeadGateway:
        async def list_tools(self, agent=None):
            return []

        async def invoke(self, *a, **k):
            return ToolInvocation(tool="x", ok=False, error_code="UPSTREAM_UNAVAILABLE")

    mod = load_agent_module("nse-stress")
    result = await answer_via(mod, question="What is Goldman utilization?", history=None, llm=NoToolLLM(),
                        model="none", correlation_id="c", gateway=DeadGateway(),
                        resolver=RegistryResolver(), guard=ToolFirstGuard())
    # No tool result recorded -> no grounded claims (conversational OK, never a fabricated figure).
    assert result.claims == []
