"""The committed generated artifacts must match what the code currently implies.

`scripts/gen_artifacts.py` derives the UI's architecture metadata, the tool catalogue, and the
gateway CLAUDE.md registry tables from `registry.py`, the agent specs, the FastAPI routes, and the
canonical registry. Without this test those artifacts silently drift the moment a tool, scope,
agent, or route changes — which is exactly what happened before they were generated.

It also covers the two record documents' `## Index` blocks, which are derived from those documents'
own `## ` headings (root CLAUDE.md, "Documentation architecture"). A P-entry appended without
`make gen` leaves an index that omits it, and an index nobody can trust is worse than none.

Failure here is not a broken test: it means an artifact is stale. Run `make gen`.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import gen_artifacts  # noqa: E402


@pytest.fixture(scope="module")
def outputs() -> dict[Path, str]:
    return gen_artifacts.render_all(gen_artifacts.collect())


def test_generated_artifacts_are_up_to_date(outputs: dict[Path, str]) -> None:
    stale = [
        path.relative_to(ROOT)
        for path, content in outputs.items()
        if not path.exists() or path.read_text() != content
    ]
    assert not stale, f"Stale generated artifacts: {stale}. Run `make gen`."


def test_every_registered_tool_reaches_the_generated_artifacts(
    outputs: dict[Path, str],
) -> None:
    """Guards the generator itself: a tool that renders nowhere would drift undetected."""
    model = gen_artifacts.collect()
    assert model.tools, "the registry collected no tools"

    catalogue = outputs[gen_artifacts.TOOL_CATALOGUE]
    gateway_md = outputs[gen_artifacts.GATEWAY_CLAUDE_MD]
    generated_ts = outputs[gen_artifacts.GENERATED_TS]

    for tool in model.tools:
        assert tool.name in catalogue, f"{tool.name} missing from the tool catalogue"
        assert tool.name in gateway_md, f"{tool.name} missing from the gateway registry table"
        assert tool.action in generated_ts, f"{tool.action} missing from the generated TS"


def test_agent_tool_scopes_are_permitted_by_the_gateway_matrix() -> None:
    """Every tool a specialist's build_spec() requests must be inside its AGENT_SCOPES entry.

    A mismatch means the agent asks for a tool the gateway will refuse at runtime — the two
    sources of truth disagreeing is precisely the drift this suite exists to catch.
    """
    registry = gen_artifacts._import_from("mcp/shared-gateway", "gateway_app.registry")
    model = gen_artifacts.collect()

    for agent, tool_names in model.agent_tools.items():
        for name in tool_names:
            spec = registry.TOOLS.get(name)
            assert spec is not None, f"{agent} requests unregistered tool {name}"
            assert registry.agent_can_call(agent, spec), f"{agent} is not scoped for {name}"


def test_every_recorded_decision_reaches_the_decisions_index(
    outputs: dict[Path, str],
) -> None:
    """Guards the index generator: a D/P entry missing from the index would never be found."""
    text = outputs[gen_artifacts.DECISIONS_MD]
    index = text[: text.index("<!-- END GENERATED: decision-index -->")]
    ids = [f"{m.group(1)}{m.group(2)}" for m in gen_artifacts._DECISION_HEADING.finditer(text)]

    assert len(ids) > 50, f"only {len(ids)} decisions parsed — the heading format likely changed"
    assert len(ids) == len(set(ids)), "duplicate decision IDs in the log"
    for decision_id in ids:
        assert f"`{decision_id}`" in index, f"{decision_id} missing from the decisions index"


def test_every_status_section_reaches_the_status_index(outputs: dict[Path, str]) -> None:
    """The index must list the whole history below it, and must not list itself."""
    text = outputs[gen_artifacts.STATUS_MD]
    end = "<!-- END GENERATED: status-index -->"
    index, history = text[: text.index(end)], text[text.index(end) + len(end) :]

    sections = [m.group(1).strip() for m in gen_artifacts._STATUS_HEADING.finditer(history)]
    assert len(sections) > 10, f"only {len(sections)} sections parsed — heading format changed?"
    for raw in sections:
        assert gen_artifacts._section_name(raw) in index, f"{raw!r} missing from the status index"

    # The block sits beneath these two headings; indexing them would be self-reference.
    assert "| Current state |" not in index
    assert "| Index |" not in index
