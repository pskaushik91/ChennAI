"""A counterparty resolves by the name the app itself prints (P79).

Two defects, one cause. The registry resolver behind the ``resolve_counterparty`` runtime tool
indexed only ``aliases`` and the exact-case ID — never ``display_name`` — while Atlatica's
``/entities/resolve`` also matched the node name. So:

1. "Golden State Securities" (the printed name minus its "(demo)" marker) resolved nowhere, and
2. on a follow-up turn — where the question names nobody and the specialist's only handle is the
   display name in conversation memory — ``resolve_counterparty("Northwind Manufacturing (demo)")``
   was NOT_FOUND although Atlatica RESOLVED the same string. The turn ended in a limitation.

Both resolvers now take their lookup keys from ``data.canonical.lookup_keys``; the parity check
against a real Atlatica graph is in ``tests/integration/test_atlatica.py``.

**Dependency-free** — no seeds, no stack, no model. Part of the `make eval-fast` scope.
"""

from __future__ import annotations

import pytest
from doubles import EvalLLM, FakeGateway, envelope

from agents._runtime import RegistryResolver
from agents._runtime.tools import resolve_counterparty
from agents.load import load_agent_module
from tests._helpers import answer_via

_NORTHWIND = "COR_017_NYC"
_CANNED = {
    "credit_risk.get_nse": envelope(
        "madrisk-credit", counterparty_id=_NORTHWIND,
        display_name="Northwind Manufacturing (demo)", nse_usd=140000000.0,
        limit_usd=157500000.0, utilization_pct=88.8889, collateral_usd=40000000.0,
        currency="USD",
    ),
}


@pytest.mark.parametrize(("name", "expected"), [
    ("Golden State Securities (demo)", "GS_001_NYC"),
    ("Golden State Securities", "GS_001_NYC"),
    ("golden  state securities", "GS_001_NYC"),          # case and whitespace are not identity
    ("Northwind Manufacturing (demo)", _NORTHWIND),
    ("Northwind Manufacturing", _NORTHWIND),
    ("Northwind", _NORTHWIND),                           # the alias path is untouched
    ("cor_017_nyc", _NORTHWIND),                         # Atlatica already accepted a lowercased ID
    ("Meridian Global Markets", "MGM_011_LON"),          # a full name is specific, unlike "Meridian"
    ("Japan Sov", "SOV_015_JPN"),                        # an alias that carries the marker itself
])
def test_a_printed_name_resolves_with_or_without_the_demo_marker(name, expected):
    res = RegistryResolver().resolve(name)
    assert (res.status, res.counterparty_id) == ("resolved", expected)


def test_ambiguity_is_never_auto_picked():
    """F2 holds for the alias AND for a display name two entities share."""
    resolver = RegistryResolver()
    meridian = resolver.resolve("Meridian")
    assert meridian.status == "ambiguous" and meridian.counterparty_id is None
    assert meridian.candidates == ["MGM_011_LON", "MRF_012_SGP"]
    shared = resolver.resolve("Acme Holdings")          # two padded entities carry this name
    assert shared.status == "ambiguous" and shared.counterparty_id is None
    assert shared.candidates and len(shared.candidates) == 2
    assert resolver.resolve("Acme Holdings (demo)").status == "ambiguous"


def test_an_unknown_name_is_still_not_found():
    assert RegistryResolver().resolve("Nonesuch Bank").status == "not_found"
    assert RegistryResolver().resolve("(demo)").status == "not_found"
    assert RegistryResolver().resolve("").status == "not_found"


def test_the_runtime_tool_resolves_the_display_name_memory_hands_it():
    res = resolve_counterparty(RegistryResolver(), {"name": "Northwind Manufacturing (demo)"})
    assert res.invocation.ok, res.invocation.error_code
    assert res.entity is not None and res.entity.counterparty_id == _NORTHWIND


@pytest.mark.anyio
@pytest.mark.parametrize("named", ["Northwind Manufacturing (demo)", "Northwind Manufacturing"])
async def test_a_follow_up_turn_resolves_the_counterparty_from_memory(named):
    """The reported conversation's second turn, with the model's tool calls pinned.

    The question names nobody, so the orchestrator pre-resolves nothing; the specialist resolves
    the display name it was given in CONVERSATION MEMORY and must then be able to fetch data.
    """
    result = await answer_via(
        load_agent_module("nse-stress"),
        question="How has that utilization moved over the last three month-ends?",
        history=None,
        llm=EvalLLM(tool_plan={"nse-stress": [
            ("resolve_counterparty", {"name": named}),
            ("credit_risk.get_nse", {"counterparty_id": _NORTHWIND}),
        ]}),
        model="none", correlation_id="follow-up", gateway=FakeGateway(_CANNED),
        resolver=RegistryResolver(),
        memory_context="- Counterparties discussed so far (most recent first): "
                       "Northwind Manufacturing (demo).",
    )
    failed = [(c.tool, c.error_code) for c in result.tool_calls if not c.ok]
    assert not failed, f"the display name did not resolve: {failed}"
    assert result.status.value == "OK", result.limitations
    assert result.claims and not result.limitations
