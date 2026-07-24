"""Platform-package unit/contract tests: config leak-safety, redaction, contract models.

Deterministic, no LLM, no network. Uses fake env vars only (never the real key).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError as PydanticValidationError

from chennai_platform.contracts import (
    AgentResult,
    AgentStatus,
    ChatResponse,
    Claim,
    DataQuality,
    ErrorResponse,
    NseResponse,
)
from chennai_platform.security import redact_config, redact_text
from chennai_platform.shared import format_pct, format_usd_billions, new_correlation_id
from chennai_platform.shared.config import load_config


def test_format_helpers():
    assert format_usd_billions(2_090_000_000.0) == "$2.09B"
    assert format_pct(87.34) == "87.3%"


def test_correlation_id_unique():
    assert new_correlation_id() != new_correlation_id()


def test_redaction_masks_secrets():
    assert "sk-" not in redact_text("token sk-abcdefgh12345 tail")
    cfg = redact_config({"OPENAI_API_KEY": "sk-secretvalue", "port": 8101})
    assert cfg["OPENAI_API_KEY"] == "***REDACTED***"
    assert cfg["port"] == 8101


def test_load_config_missing_var_names_but_does_not_leak(monkeypatch):
    # Fake env with a secret value present but MODEL missing.
    monkeypatch.setenv("OPENAI_API_KEY", "sk-fake-should-not-leak-XYZ")
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    # Prevent .env fallback from supplying the missing var during this test.
    monkeypatch.setattr("chennai_platform.shared.config._ENV_PATH", Path("/nonexistent/.env"))
    with pytest.raises(RuntimeError) as exc:
        load_config()
    text = str(exc.value)
    assert "OPENAI_MODEL" in text
    assert "sk-fake-should-not-leak-XYZ" not in text


def test_config_repr_hides_secrets(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-fake-repr-XYZ")
    monkeypatch.setenv("OPENAI_MODEL", "test-model-name")
    monkeypatch.setattr("chennai_platform.shared.config._ENV_PATH", Path("/nonexistent/.env"))
    cfg = load_config()
    r = repr(cfg)
    assert "sk-fake-repr-XYZ" not in r
    assert "test-model-name" not in r


def test_nse_response_requires_envelope():
    ok = NseResponse(
        source_system="madrisk-credit",
        as_of_date="2026-07-01",
        data_quality=DataQuality.COMPLETE,
        correlation_id="cid-1",
        counterparty_id="GS_001_NYC",
        display_name="Goldman Sachs Intl (demo)",
        nse_usd=2_090_000_000.0,
        limit_usd=2_400_000_000.0,
        utilization_pct=87.08,
        collateral_usd=350_000_000.0,
    )
    assert ok.data_quality == DataQuality.COMPLETE
    with pytest.raises(PydanticValidationError):
        NseResponse(counterparty_id="GS_001_NYC")  # missing envelope + fields


def test_agent_result_and_chat_response_shapes():
    claim = Claim(
        text="NSE utilization 87.1%",
        value=87.08,
        unit="%",
        source_system="madrisk-credit",
        tool="credit_risk.get_nse",
        as_of_date="2026-07-01",
        data_quality=DataQuality.COMPLETE,
    )
    result = AgentResult(
        agent="nse-stress",
        status=AgentStatus.OK,
        claims=[claim],
        correlation_id="cid-2",
    )
    assert result.claims[0].source_system == "madrisk-credit"

    resp = ChatResponse(message_markdown="hello", correlation_id="cid-3")
    assert resp.provenance == []


def test_error_response_shape():
    err = ErrorResponse.model_validate(
        {"error": {"code": "NOT_FOUND", "message": "no such counterparty", "correlation_id": "c"}}
    )
    assert err.error.code == "NOT_FOUND"
