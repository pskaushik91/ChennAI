"""Contract + behaviour tests for DELETE /api/v1/conversations/{id} (P49).

A separate module from test_api_chat.py on purpose: this route touches neither the gateway nor an
LLM, so it must not inherit that module's stack-dependent skip. `_STATE` is pre-seeded with stubs
for every key so `_ensure_ready()` short-circuits and no real client is ever constructed.
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "interfaces" / "api"))

from api_app.main import _STATE, app  # noqa: E402
from chennai_platform.contracts import ConversationDeleteResponse  # noqa: E402
from chennai_platform.security import redact_text  # noqa: E402
from chennai_platform.shared import CORRELATION_HEADER  # noqa: E402


class _Mem:
    """Recording memory double. `removed` is what delete_conversation reports back."""

    def __init__(self, removed: int = 3, raises: bool = False):
        self.removed = removed
        self.raises = raises
        self.deleted: list[str] = []

    def delete_conversation(self, conversation_id: str) -> int:
        self.deleted.append(conversation_id)
        if self.raises:
            raise RuntimeError("libsql exploded: /secret/path/chat_memory.db is locked")
        return self.removed


@pytest.fixture()
def seeded():
    """Fill every _STATE key so _ensure_ready() builds nothing real, and restore afterwards."""
    saved = dict(_STATE)

    def _seed(memory):
        _STATE.clear()
        _STATE.update({
            "resolver": SimpleNamespace(), "gateway": SimpleNamespace(),
            "retrieval": SimpleNamespace(), "memory": memory,
            "config": SimpleNamespace(openai_model="scripted"), "model": "scripted",
            "llm": SimpleNamespace(),
        })
        return TestClient(app)

    yield _seed
    _STATE.clear()
    _STATE.update(saved)


def test_delete_purges_the_conversation_and_returns_the_contract_shape(seeded):
    mem = _Mem(removed=4)
    r = seeded(mem).delete("/api/v1/conversations/abc-123")
    assert r.status_code == 200
    body = ConversationDeleteResponse.model_validate(r.json())  # contract conformance
    assert body.conversation_id == "abc-123"
    assert body.deleted is True
    assert body.nodes_removed == 4
    assert body.correlation_id
    assert mem.deleted == ["abc-123"]


def test_an_unknown_id_is_a_success_not_a_404(seeded):
    """Idempotency: the UI deletes locally first, so a never-seen id must not look like a failure."""
    r = seeded(_Mem(removed=0)).delete("/api/v1/conversations/never-existed")
    assert r.status_code == 200
    assert r.json()["deleted"] is True
    assert r.json()["nodes_removed"] == 0


def test_repeating_the_delete_stays_successful(seeded):
    client = seeded(_Mem(removed=0))
    for _ in range(3):
        assert client.delete("/api/v1/conversations/abc-123").status_code == 200


def test_a_store_failure_reports_deleted_false_at_200_and_leaks_nothing(seeded):
    r = seeded(_Mem(raises=True)).delete("/api/v1/conversations/abc-123")
    assert r.status_code == 200, "a memory failure must not surface as a 5xx the UI cannot act on"
    assert r.json()["deleted"] is False
    assert r.json()["nodes_removed"] == 0
    # No stack trace, no exception text, no internal path.
    for leak in ("Traceback", "libsql exploded", "/secret/path", "RuntimeError", "chat_memory.db"):
        assert leak not in r.text, f"response leaked {leak!r}"


def test_absent_memory_is_a_vacuous_success(seeded):
    r = seeded(None).delete("/api/v1/conversations/abc-123")
    assert r.status_code == 200
    assert r.json()["deleted"] is True


def test_correlation_id_is_echoed_and_matches_the_body(seeded):
    client = seeded(_Mem())
    r = client.delete("/api/v1/conversations/abc-123", headers={CORRELATION_HEADER: "cid-fixed-1"})
    assert r.headers[CORRELATION_HEADER] == "cid-fixed-1"
    assert r.json()["correlation_id"] == "cid-fixed-1"


def test_a_malformed_id_returns_the_canonical_error_envelope(seeded):
    client = seeded(_Mem())
    # A `str` path param never trips FastAPI's own validation, so the route produces this itself.
    r = client.delete("/api/v1/conversations/" + "x" * 400)
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "VALIDATION_ERROR"
    assert err["correlation_id"]
    assert "message" in err


def test_a_blank_id_is_rejected(seeded):
    r = seeded(_Mem()).delete("/api/v1/conversations/%20")
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_no_secrets_in_any_delete_response(seeded):
    r = seeded(_Mem()).delete("/api/v1/conversations/abc-123")
    assert redact_text(r.text) == r.text
    assert "OPENAI_API_KEY" not in r.text
