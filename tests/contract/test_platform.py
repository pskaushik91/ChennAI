"""Platform-package unit/contract tests: config leak-safety, redaction, contract models.

Deterministic, no LLM, no network. Uses fake env vars only (never the real key).
"""

from __future__ import annotations

from pathlib import Path

import pytest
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
from chennai_platform.shared.config import (
    allowed_models,
    load_config,
    load_models_file,
    model_call_kwargs_table,
)
from chennai_platform.shared.llm import model_call_kwargs
from pydantic import ValidationError as PydanticValidationError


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


@pytest.mark.parametrize("text", [
    "key=sk-proj-abcdefgh12345", "(sk-or-v1-abcdef123456)", "\"sk-abcdefgh12345\"",
    "Authorization: Bearer abcdefgh.1234",
])
def test_redaction_masks_keys_after_any_separator(text):
    assert redact_text(text) != text


def test_redaction_leaves_prose_containing_sk_dash_alone():
    # P85: Muse Ember narrates "Risk-Weighted Assets"; the unanchored pattern read `sk-Weighted`
    # as a key and failed live S8 on a correct answer.
    for prose in ("RWA is Risk-Weighted Assets", "desk-level-limits-breached", "a task-specific note"):
        assert redact_text(prose) == prose


def test_load_config_missing_var_names_but_does_not_leak(monkeypatch):
    """A missing KEY still raises, naming the variable and never its value.

    P61 changed which variables are required: the model now comes from `config/models.toml`, so
    only the API key must be in the environment. The key is the thing that can leak, and it is the
    thing this test guards.
    """
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_MODEL", "model-name-should-not-leak")
    # Prevent .env fallback from supplying the missing var during this test.
    monkeypatch.setattr("chennai_platform.shared.config._ENV_PATH", Path("/nonexistent/.env"))
    with pytest.raises(RuntimeError) as exc:
        load_config()
    text = str(exc.value)
    assert "OPENAI_API_KEY" in text
    assert "model-name-should-not-leak" not in text


def test_load_config_raises_when_no_model_is_configured_anywhere(monkeypatch):
    """With neither the env override nor the file supplying one, the error says where to put it."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-fake-should-not-leak-XYZ")
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    monkeypatch.setattr("chennai_platform.shared.config._ENV_PATH", Path("/nonexistent/.env"))
    from chennai_platform.shared import config

    monkeypatch.setattr(config, "load_models_file", lambda: config.ModelsFile(
        default_model=None, selectable=frozenset({"m"}), call_kwargs={},
        evaluator_model=None, evaluator_reasoning_effort=None))
    with pytest.raises(RuntimeError) as exc:
        load_config()
    text = str(exc.value)
    assert "OPENAI_MODEL" in text and "models.toml" in text
    assert "sk-fake-should-not-leak-XYZ" not in text


def test_model_roster_comes_from_the_committed_file_not_source(monkeypatch):
    """P61: the names live in config/models.toml, so the file is what the code reflects."""
    import tomllib

    from chennai_platform.shared.config import _MODELS_PATH

    with _MODELS_PATH.open("rb") as fh:
        raw = tomllib.load(fh)
    assert set(allowed_models()) == set(raw["selectable"]["models"])
    assert model_call_kwargs_table() == raw["selectable"]["call_kwargs"]
    # Every model carrying a capability quirk must actually be selectable, or the quirk is dead.
    assert set(model_call_kwargs_table()) <= set(allowed_models())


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


# --- Model allowlist + per-model provider quirks (P29, P50) ---------------------------------


def test_allowed_models_is_the_fixed_ui_selectable_set():
    # The UI reads this set from GET /api/v1/models; nothing in the UI names a model.
    assert allowed_models() == frozenset({"meta/muse-ember-1.1", "openai/gpt-6-luna"})


def test_the_default_model_is_selectable():
    assert load_models_file().default_model in allowed_models()


def test_no_selectable_model_carries_a_quirk_today():
    # Both drive function tools bare on OpenRouter (P85). In particular Muse Ember refuses
    # reasoning_effort="none" with a 400 — P50's Luna fix would break it.
    assert model_call_kwargs_table() == {}
    assert model_call_kwargs("meta/muse-ember-1.1") == {}
    assert model_call_kwargs("openai/gpt-6-luna") == {}


def test_a_quirk_in_the_table_is_returned_and_others_get_none(monkeypatch):
    from chennai_platform.shared import llm as llm_module
    monkeypatch.setattr(llm_module, "model_call_kwargs_table",
                        lambda: {"quirked-test-model": {"reasoning_effort": "none"}})
    assert model_call_kwargs("quirked-test-model") == {"reasoning_effort": "none"}
    assert model_call_kwargs("some-future-model") == {}


def test_every_quirked_model_is_allow_listed():
    # A quirk for a model nobody can select would be dead code hiding a mistake.
    assert set(model_call_kwargs_table()) <= set(allowed_models())


def test_model_call_kwargs_returns_a_copy_callers_cannot_corrupt(monkeypatch):
    from chennai_platform.shared import llm as llm_module
    table = {"quirked-test-model": {"reasoning_effort": "none"}}
    monkeypatch.setattr(llm_module, "model_call_kwargs_table", lambda: table)
    first = model_call_kwargs("quirked-test-model")
    first["reasoning_effort"] = "high"
    first["injected"] = True
    assert model_call_kwargs("quirked-test-model") == {"reasoning_effort": "none"}


# --- T1.2 / BUG-9: no import-time model state, and no silent default model ---------------------


def test_empty_selectable_list_is_an_error_not_a_default(monkeypatch):
    """BUG-9: an empty `[selectable].models` used to fall back to a model name written in source,
    contradicting root §4 / P61. It must now fail, naming the file to fix."""
    from chennai_platform.shared import config

    empty = config.ModelsFile(default_model="m", selectable=frozenset(), call_kwargs={},
                              evaluator_model=None, evaluator_reasoning_effort=None)
    monkeypatch.setattr(config, "load_models_file", lambda: empty)
    with pytest.raises(RuntimeError) as exc:
        config.allowed_models()
    assert "config/models.toml" in str(exc.value)


def test_models_file_is_read_on_every_call_not_cached_at_import(monkeypatch, tmp_path):
    from chennai_platform.shared import config

    alt = tmp_path / "models.toml"
    alt.write_text('[selectable]\nmodels = ["only-this-one"]\n')
    monkeypatch.setattr(config, "_MODELS_PATH", alt)
    assert config.allowed_models() == frozenset({"only-this-one"})
    alt.write_text('[selectable]\nmodels = ["a", "b"]\n')
    assert config.allowed_models() == frozenset({"a", "b"})


def test_llm_timeout_comes_from_settings(monkeypatch):
    from chennai_platform.shared.llm import _client_kwargs

    monkeypatch.setenv("OPENAI_API_KEY", "sk-fake-timeout")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "12.5")
    monkeypatch.setattr("chennai_platform.shared.config._ENV_PATH", Path("/nonexistent/.env"))
    cfg = load_config()
    assert cfg.timeout_seconds == 12.5
    assert _client_kwargs(cfg)["timeout"] == 12.5


def test_model_file_values_are_overridden_by_env(monkeypatch):
    """T1.2 moved these reads onto `load_models_file()`; env must still win over the file (P61)."""
    from chennai_platform.shared import config

    monkeypatch.setenv("OPENAI_API_KEY", "sk-fake-precedence")
    monkeypatch.setattr(config, "_ENV_PATH", Path("/nonexistent/.env"))
    monkeypatch.setattr(config, "load_models_file", lambda: config.ModelsFile(
        default_model="file-default", selectable=frozenset({"file-default"}), call_kwargs={},
        evaluator_model="file-eval", evaluator_reasoning_effort="low"))
    for name in ("OPENAI_MODEL", "EVALUATOR_MODEL", "EVALUATOR_REASONING_EFFORT"):
        monkeypatch.delenv(name, raising=False)
    cfg = load_config()
    assert (cfg.openai_model, cfg.evaluator_model, cfg.evaluator_reasoning_effort) == (
        "file-default", "file-eval", "low")
    monkeypatch.setenv("OPENAI_MODEL", "env-default")
    monkeypatch.setenv("EVALUATOR_MODEL", "env-eval")
    monkeypatch.setenv("EVALUATOR_REASONING_EFFORT", "high")
    cfg = load_config()
    assert (cfg.openai_model, cfg.evaluator_model, cfg.evaluator_reasoning_effort) == (
        "env-default", "env-eval", "high")
