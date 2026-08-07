"""Test doubles for the evaluation suite (P52).

Deliberately scoped to this suite. The ~13 ``ScriptedLLM`` variants scattered through
``tests/integration/`` are left alone: migrating 313 passing tests onto a shared double is a
separate change, and doing it here would mean this suite's first act was destabilising the very
tests it is meant to protect.

The important design point is ``EvalLLM._agent_from_tools``. The specialist tool loop is driven
by whichever agent is running, and the double has to know which one — but the system prompt is
free prose that could be reworded at any time. The ``tools`` list passed to the model is a much
firmer signal: it comes straight from ``build_spec().gateway_tool_names``, so the double
identifies the caller from the same registry data the product uses.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any, Optional

from agents._runtime.gateway import ToolInvocation

# A tool that only ONE specialist holds, per specialist. Checked in order, so the two pairs with
# overlapping scopes (jira/release-notes over `work.*`, capital-rwa/gsst-hvar over `marina.*`)
# resolve on their distinguishing tool first.
_DISCRIMINATORS: tuple[tuple[str, str], ...] = (
    ("credit_risk__get_nse", "nse-stress"),
    ("limits__get_status", "limmon"),
    ("work__get_releases", "release-notes"),
    ("work__get_issues", "jira"),
    ("marina__get_capital", "capital-rwa"),
    ("marina__get_hvar", "gsst-hvar"),
)


def _message(content: Optional[str] = None, tool_calls: Optional[list] = None) -> SimpleNamespace:
    return SimpleNamespace(content=content, tool_calls=tool_calls)


def _response(msg: SimpleNamespace) -> SimpleNamespace:
    return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


def _tool_call(call_id: str, name: str, args: dict) -> SimpleNamespace:
    return SimpleNamespace(
        id=call_id,
        type="function",
        function=SimpleNamespace(name=name, arguments=json.dumps(args)),
    )


class EvalLLM:
    """Drives a full orchestrator turn deterministically.

    ``tool_plan`` maps a specialist name to the gateway tool calls it should make, in order.
    ``narratives`` maps a specialist name to its narration; ``synthesis`` is the orchestrator's
    final answer. Anything unspecified falls back to a neutral grounded-sounding string.
    """

    def __init__(
        self,
        route_agents: Optional[list[str]] = None,
        tool_plan: Optional[dict[str, list[tuple[str, dict]]]] = None,
        narratives: Optional[dict[str, str]] = None,
        synthesis: str = "Grounded cross-domain answer.",
    ) -> None:
        self.route_agents = route_agents
        self.tool_plan = tool_plan or {}
        self.narratives = narratives or {}
        self.synthesis = synthesis
        self._step: dict[str, int] = {}
        self.calls: list[str] = []          # phase log, for assertions about what ran
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    # -- phase detection ---------------------------------------------------
    @staticmethod
    def _agent_from_tools(tools: Optional[list[dict]]) -> Optional[str]:
        if not tools:
            return None
        names = {t.get("function", {}).get("name") for t in tools}
        for discriminator, agent in _DISCRIMINATORS:
            if discriminator in names:
                return agent
        return None

    @staticmethod
    def _is_narration(tools: Optional[list[dict]]) -> bool:
        if not tools:
            return False
        names = {t.get("function", {}).get("name") for t in tools}
        return names == {"calculate"}

    # -- the double --------------------------------------------------------
    async def _create(self, messages: Optional[list[dict]] = None, tools: Optional[list[dict]] = None,
                      **kwargs: Any) -> SimpleNamespace:
        system = (messages[0]["content"] if messages else "") or ""

        if "triage" in system:
            self.calls.append("route")
            if self.route_agents is None:
                return _response(_message(content=json.dumps({"kind": "conversational"})))
            return _response(_message(
                content=json.dumps({"kind": "data", "agents": self.route_agents})
            ))

        if self._is_narration(tools):
            # Narration loop: answer directly, never call `calculate`, so the phase is bounded.
            agent = self._narrating_agent(system, messages)
            self.calls.append(f"narrate:{agent or '?'}")
            return _response(_message(content=self.narratives.get(agent or "", "Grounded narrative.")))

        agent = self._agent_from_tools(tools)
        if agent is not None:
            plan = self.tool_plan.get(agent, [])
            step = self._step.get(agent, 0)
            self._step[agent] = step + 1
            if step < len(plan):
                name, args = plan[step]
                self.calls.append(f"tool:{agent}:{name}")
                return _response(_message(
                    tool_calls=[_tool_call(f"{agent}-{step}", name.replace(".", "__"), args)]
                ))
            self.calls.append(f"done:{agent}")
            return _response(_message(content=self.narratives.get(agent, "Grounded answer.")))

        if "single answer the user sees" in system:
            self.calls.append("synthesis")
            return _response(_message(content=self.synthesis))

        self.calls.append("other")
        return _response(_message(content="Hi! I'm ChennAI — I can help with exposure and limits."))

    def _narrating_agent(self, system: str, messages: Optional[list[dict]]) -> Optional[str]:
        """Best-effort attribution of a narration call, using the grounded data it was handed."""
        blob = json.dumps(messages or [])
        for discriminator, agent in _DISCRIMINATORS:
            if discriminator.replace("__", ".") in blob:
                return agent
        return None


class FabricatingLLM(EvalLLM):
    """Narrates a figure that appears in no tool output — the whitelist's negative control.

    Used to prove the grader detects fabrication. Without this, a whitelist that always passes and
    a whitelist that works are indistinguishable.
    """

    FABRICATED = "$9.99B"

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.synthesis = (
            f"Exposure stands at {self.FABRICATED} against the approved limit, comfortably placed."
        )


class FakeGateway:
    """A gateway client backed by the REAL tool registry, with canned results.

    Discovery and scope come from ``gateway_app.registry``, so an agent's tool surface here is
    exactly the one the running gateway would serve — a scope change fails the eval without
    anyone updating a fixture. Only the upstream call is canned.
    """

    def __init__(self, responses: Optional[dict[str, dict]] = None) -> None:
        from gateway_app.registry import TOOLS, agent_can_call, scoped_tools

        self._TOOLS = TOOLS
        self._agent_can_call = agent_can_call
        self._scoped_tools = scoped_tools
        self.responses = responses or {}
        self.invocations: list[tuple[str, str, dict]] = []

    async def list_tools(self, agent: Optional[str] = None) -> list[dict[str, Any]]:
        return [
            {
                "name": spec.name,
                "domain": spec.domain,
                "description": spec.description,
                "input_schema": spec.input_model.model_json_schema(),
                "output_schema": spec.output_model.model_json_schema(),
                "source_system": spec.source_system,
            }
            for spec in self._scoped_tools(agent)
        ]

    async def invoke(self, tool_name: str, arguments: dict[str, Any], agent: Optional[str],
                     correlation_id: str) -> ToolInvocation:
        self.invocations.append((agent or "-", tool_name, arguments))
        spec = self._TOOLS.get(tool_name)
        if spec is None:
            return ToolInvocation(tool=tool_name, ok=False, error_code="UNKNOWN_TOOL")
        if not self._agent_can_call(agent, spec):
            return ToolInvocation(tool=tool_name, ok=False, error_code="SCOPE_DENIED")
        data = self.responses.get(tool_name)
        if data is None:
            return ToolInvocation(tool=tool_name, ok=False, error_code="UPSTREAM_UNAVAILABLE")
        return ToolInvocation(tool=tool_name, ok=True, data=data)


def envelope(source_system: str, as_of_date: str = "2026-07-01", **fields: Any) -> dict[str, Any]:
    """A canned response carrying the real envelope fields, plus whatever the tool returns."""
    return {
        "source_system": source_system,
        "as_of_date": as_of_date,
        "data_quality": "COMPLETE",
        "correlation_id": "eval",
        **fields,
    }
