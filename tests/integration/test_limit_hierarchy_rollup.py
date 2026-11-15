"""Limit-hierarchy status is a CODE-computed classification, not a narration choice.

Regression tests for a real defect: a counterparty whose ENTITY-level limit is clean but whose PRODUCT
sub-limit is in hard breach was narrated as "Limit breach status: NONE (no breach)" while the
code-computed severity badge correctly read BREACH. Two causes, both covered here:

1. Nothing in code ever rolled the hierarchy up, so the claim set was a flat list of rows and "the"
   breach status was genuinely ambiguous — whichever row the narrator read first won.
2. Specialists compute material findings (the HARD BREACH row) into ``warnings``, but neither the
   specialist narration nor the orchestrator's cross-domain synthesis was given them, so the prose
   could contradict a classification the code had already made.

Hermetic: no stack, no live LLM.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from chennai_platform.contracts import AgentResult, AgentStatus, Claim, DataQuality

from agents._runtime import RunContext, TurnRequest, material_findings_directive
from agents._runtime.narration import Grounding, narrate
from agents.domain.claims import hierarchy_status_rollup
from agents.limmon import agent as limmon
from agents.orchestrator import synthesis

pytestmark = pytest.mark.anyio

BREACH_WARNING = "HARD BREACH: Rates Trading utilized $1.10B vs limit $1.00B."


def _row(level: str, status: str, label: str, pct: float, *, limit_type: str = "HARD") -> dict:
    return {
        "limit_id": f"LIM-{level}", "level": level, "breach_status": status, "label": label,
        "limit_type": limit_type, "utilization_pct": pct, "limit_usd": 1_000_000_000.0,
        "utilized_usd": 1_000_000_000.0 * pct / 100.0, "expiry_date": "2027-01-01",
        "approving_authority": "Credit Committee",
    }


# The shape that caused the defect: clean at the top, hard breach underneath.
CLEAN_TOP_BREACHED_PRODUCT = [
    _row("ENTITY", "NONE", "Deutsche Bank (demo)", 70.0),
    _row("SUB_ENTITY", "WARNING", "DB Frankfurt", 88.0),
    _row("PRODUCT", "BREACH", "Rates Trading", 112.4),
]


def _status_payload(rows: list[dict]) -> dict:
    return {
        "source_system": "lms", "as_of_date": "2026-07-01", "data_quality": "COMPLETE",
        "counterparty_id": "DB_002_FRA", "display_name": "Deutsche Bank (demo)", "items": rows,
    }


# ---- the rollup itself -------------------------------------------------------

def test_rollup_reports_the_worst_status_not_the_entity_row():
    roll = hierarchy_status_rollup(CLEAN_TOP_BREACHED_PRODUCT)
    assert roll["status"] == "BREACH"
    assert roll["row"]["level"] == "PRODUCT"
    assert roll["clean"] is False


def test_rollup_is_order_independent():
    """The breached row must win from any position — not merely when it happens to be last."""
    for shift in range(len(CLEAN_TOP_BREACHED_PRODUCT)):
        rows = CLEAN_TOP_BREACHED_PRODUCT[shift:] + CLEAN_TOP_BREACHED_PRODUCT[:shift]
        assert hierarchy_status_rollup(rows)["row"]["level"] == "PRODUCT"


def test_rollup_ranks_critical_above_breach():
    rows = CLEAN_TOP_BREACHED_PRODUCT + [_row("PRODUCT", "CRITICAL", "FX Options", 140.0)]
    assert hierarchy_status_rollup(rows)["status"] == "CRITICAL"


def test_rollup_on_a_genuinely_clean_hierarchy():
    rows = [_row("ENTITY", "NONE", "E", 40.0), _row("PRODUCT", "NONE", "P", 55.0)]
    roll = hierarchy_status_rollup(rows)
    assert roll["status"] == "NONE" and roll["clean"] is True


def test_rollup_ignores_unranked_and_empty_input():
    assert hierarchy_status_rollup([]) is None
    assert hierarchy_status_rollup([{"breach_status": "???"}]) is None


# ---- the claim the rollup produces ------------------------------------------

def test_limmon_leads_with_the_rollup_and_names_the_breached_level():
    claims, warnings = limmon._build_claims(
        {limmon.STATUS_TOOL: _status_payload(CLEAN_TOP_BREACHED_PRODUCT)}
    )
    lead = claims[0].text
    assert lead.startswith("Overall limit status for Deutsche Bank (demo):")
    assert "HARD BREACH" in lead and "Rates Trading [PRODUCT]" in lead
    # The trap that produced the misleading answer must be called out explicitly.
    assert "does NOT clear" in lead and "no breach" in lead
    assert any("BREACH" in w for w in warnings)


def test_rollup_claim_carries_provenance_but_never_moves_the_severity_badge():
    """Severity is computed from % claim VALUES; the rollup is prose, so it must carry neither."""
    claims, _ = limmon._build_claims(
        {limmon.STATUS_TOOL: _status_payload(CLEAN_TOP_BREACHED_PRODUCT)}
    )
    lead = claims[0]
    assert lead.value is None and lead.unit is None
    assert lead.tool == limmon.STATUS_TOOL and lead.source_system == "lms"
    assert lead.as_of_date == "2026-07-01" and lead.data_quality == DataQuality.COMPLETE


def test_clean_hierarchy_rollup_makes_no_breach_claim():
    rows = [_row("ENTITY", "NONE", "E", 40.0), _row("PRODUCT", "NONE", "P", 55.0)]
    claims, warnings = limmon._build_claims({limmon.STATUS_TOOL: _status_payload(rows)})
    assert "NONE" in claims[0].text and "does NOT clear" not in claims[0].text
    assert warnings == []


# ---- the findings directive --------------------------------------------------

def test_directive_is_empty_when_there_is_nothing_to_assert():
    assert material_findings_directive([]) == ""


def test_directive_binds_the_writer_to_the_finding():
    out = material_findings_directive([BREACH_WARNING])
    assert BREACH_WARNING in out and "MUST NOT contradict" in out


# ---- both prose paths actually receive the findings -------------------------

class CapturingLLM:
    """Records the messages it was handed, then returns a fixed answer."""

    def __init__(self, content: str = "answer"):
        self.messages: list[dict] = []
        self._content = content
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        self.messages = kwargs["messages"]
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self._content, tool_calls=None))]
        )

    @property
    def prompt_text(self) -> str:
        return "\n".join(str(m.get("content", "")) for m in self.messages)


async def test_specialist_narration_receives_the_code_computed_findings():
    llm = CapturingLLM()
    ctx = RunContext(correlation_id="c", llm=llm, default_model="m", gateway=None, resolver=None)
    await narrate(
        limmon.build_spec(), TurnRequest("Has Deutsche Bank breached any limits?"), ctx, "m",
        Grounding(data={limmon.STATUS_TOOL: _status_payload(CLEAN_TOP_BREACHED_PRODUCT)},
                  resolutions={}, warnings=[BREACH_WARNING]),
        [],
    )
    assert BREACH_WARNING in llm.prompt_text
    assert "MATERIAL FINDINGS" in llm.prompt_text


async def test_cross_domain_synthesis_receives_the_code_computed_findings():
    """The cross-domain path saw only claim texts, which is how the breach got dropped from prose."""
    limmon_result = AgentResult(
        agent="limmon", status=AgentStatus.OK,
        claims=[Claim(text="Rates Trading [PRODUCT] — status BREACH.", value=112.4, unit="%",
                      source_system="lms", tool=limmon.STATUS_TOOL, as_of_date="2026-07-01",
                      data_quality=DataQuality.COMPLETE)],
        warnings=[BREACH_WARNING], limitations=[], correlation_id="c")
    llm = CapturingLLM()
    await synthesis.synthesize(synthesis.Writer(llm, "m"), "NSE and limits for Deutsche Bank?", [limmon_result])
    assert BREACH_WARNING in llm.prompt_text
    assert "MATERIAL FINDINGS" in llm.prompt_text


async def test_synthesis_prompt_unchanged_when_no_findings_exist():
    """No warnings must mean no added directive — the common case stays byte-identical."""
    result = AgentResult(
        agent="nse-stress", status=AgentStatus.OK,
        claims=[Claim(text="NSE is $2.37B (utilization 70.0%).", value=70.0, unit="%",
                      source_system="madrisk-credit", tool="credit_risk.get_nse",
                      as_of_date="2026-07-01", data_quality=DataQuality.COMPLETE)],
        warnings=[], limitations=[], correlation_id="c")
    llm = CapturingLLM()
    await synthesis.synthesize(synthesis.Writer(llm, "m"), "NSE for Goldman?", [result])
    assert "MATERIAL FINDINGS" not in llm.prompt_text
