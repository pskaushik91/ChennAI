"""API chat-contract test with a scripted LLM (no live calls).

Exercises the full public API -> nse-stress agent -> gateway -> madrisk path and asserts
the outbound payload conforms to the chat contract with populated provenance.
Requires gateway (8300) + madrisk-credit (8101) running with seeds loaded.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "interfaces" / "api"))

from api_app.main import _STATE, app  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from agents._runtime import GatewayToolClient, RegistryResolver  # noqa: E402
from agents.load import load_agent_module  # noqa: E402


def _tc(cid, name, args):
    return SimpleNamespace(id=cid, type="function",
                           function=SimpleNamespace(name=name, arguments=json.dumps(args)))


def _msg(content=None, tool_calls=None):
    return SimpleNamespace(content=content, tool_calls=tool_calls)


class _Resp:
    def __init__(self, message):
        self.choices = [SimpleNamespace(message=message)]


class ScriptedLLM:
    def __init__(self, script):
        self._script = list(script)
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        if not self._script:
            return _Resp(_msg(content="Golden State Securities (demo) NSE is $2.37B as of 2026-07-01; "
                                      "utilization 86.99% — WARNING, above the 85% threshold; limit $2.73B."))
        return _Resp(self._script.pop(0))


def _inject_scripted():
    _STATE["agent"] = load_agent_module("nse-stress")
    _STATE["resolver"] = RegistryResolver()
    _STATE["gateway"] = GatewayToolClient()
    _STATE["config"] = SimpleNamespace(openai_model="scripted")
    _STATE["model"] = "scripted"
    _STATE["llm"] = ScriptedLLM([
        _msg(tool_calls=[_tc("c1", "resolve_counterparty", {"name": "Goldman"})]),
        _msg(tool_calls=[_tc("c2", "credit_risk.get_nse",
                             {"counterparty_id": "GS_001_NYC", "as_of_date": "2026-07-01"})]),
        _msg(content="I have the data."),
    ])


def test_chat_s1_contract_payload():
    _inject_scripted()
    client = TestClient(app)
    r = client.post("/api/v1/chat", json={"message": "What is our Goldman Sachs NSE utilization?"})
    assert r.status_code == 200
    body = r.json()
    # Contract fields present.
    for key in ("message_markdown", "provenance", "source_systems", "tools_used",
                "as_of_date", "data_quality", "correlation_id", "warnings", "limitations"):
        assert key in body, f"missing chat-contract field {key}"
    assert body["source_systems"] == ["madrisk-credit"]
    assert "credit_risk.get_nse" in body["tools_used"]
    assert body["as_of_date"] == "2026-07-01"
    assert body["data_quality"] == "COMPLETE"
    assert body["provenance"] and body["provenance"][0]["source_system"] == "madrisk-credit"
    assert any("WARNING" in w for w in body["warnings"])
    assert body["severity"] == "WARNING"  # GS utilization is in the warning band
    assert body["error_state"] is None
    assert "X-Correlation-ID" in r.headers


def test_severity_from_values_not_prose():
    # Severity is computed from grounded utilization VALUES, not from any text. The scripted LLM
    # says nothing about severity; the code derives it from the % values. At the anchor the
    # overview contains the S16 FX-driven breach (BNP_008_PAR > 100%), so severity is BREACH.
    _STATE["agent"] = load_agent_module("nse-stress")
    _STATE["resolver"] = RegistryResolver()
    _STATE["gateway"] = GatewayToolClient()
    _STATE["config"] = SimpleNamespace(openai_model="scripted")
    _STATE["model"] = "scripted"
    _STATE["llm"] = ScriptedLLM([
        _msg(tool_calls=[_tc("c1", "credit_risk.get_utilization_overview", {"as_of_date": "2026-07-01"})]),
        _msg(content="Here is the overview."),
    ])
    client = TestClient(app)
    # Phrase routes to nse-stress (utilization overview); severity is derived from the % values.
    r = client.post("/api/v1/chat", json={"message": "show the utilization overview for all counterparties"})
    body = r.json()
    assert body["severity"] == "BREACH"  # from values: the S16 FX breach (>100%) is present
    assert body["error_state"] is None


def test_chat_validation_error():
    _inject_scripted()
    client = TestClient(app)
    r = client.post("/api/v1/chat", json={"message": ""})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert "X-Correlation-ID" in r.headers


def test_chat_no_secrets_in_payload():
    from chennai_platform.security import redact_text

    _inject_scripted()
    client = TestClient(app)
    r = client.post("/api/v1/chat", json={"message": "Goldman exposure?"})
    text = r.text
    # No secret-shaped token (e.g. sk-XXXXXXXX) leaks: redaction is a no-op on clean text.
    assert redact_text(text) == text
    assert "OPENAI_API_KEY" not in text
