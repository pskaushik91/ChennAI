"""Every one of the nine FastAPI apps answers a framework validation failure with the canonical error
envelope (refactor plan T2.1, BUG-1) and echoes ``X-Correlation-ID``.

Before T2.1 the six simulators, the gateway and retrieval returned FastAPI's own
``422 {"detail": [...]}``. No stack, DB or model needed: each request fails validation before a
route body runs (retrieval's graph dependency is overridden — it would otherwise answer first).
"""

from __future__ import annotations

import importlib

import pytest
from chennai_platform.shared import CORRELATION_HEADER
from fastapi.testclient import TestClient

# (module, request path with a missing / out-of-range parameter, method)
CASES = [
    ("madrisk_app.main", "/api/v1/nse", "get"),                         # counterparty_id missing
    ("stress_app.main", "/api/v1/results", "get"),                      # scenario_id missing
    ("limmon_app.main", "/api/v1/breaches?limit=99999", "get"),         # the BUG-1 reproduction
    ("marina_app.main", "/api/v1/query", "get"),                        # metric missing
    ("atlas_app.main", "/api/v1/lineage", "get"),                       # attribute_id missing
    ("work_app.main", "/api/v1/issues?limit=0", "get"),                 # below ge=1
    ("gateway_app.main", "/tools/credit_risk.get_nse/invoke", "post"),  # body missing
    ("knowledge.atlatica.retrieval.main", "/api/v1/concepts/search", "get"),  # q missing
    ("api_app.main", "/api/v1/chat", "post"),                           # body missing
]


def _client(module_name: str) -> TestClient:
    module = importlib.import_module(module_name)
    if module_name.startswith("knowledge."):
        # A fresh app, so the override never leaks into the shared module-level one.
        app = module.create_app(use_default_embedder=False)
        app.dependency_overrides[module.graph_conn] = lambda: None
        return TestClient(app)
    return TestClient(module.app)


@pytest.mark.parametrize(("module_name", "path", "method"), CASES, ids=[c[0] for c in CASES])
def test_validation_failure_is_the_canonical_envelope(module_name: str, path: str, method: str) -> None:
    client = _client(module_name)
    resp = getattr(client, method)(path, headers={CORRELATION_HEADER: "cid-t21"})
    assert resp.status_code == 422, resp.text
    body = resp.json()
    assert set(body) == {"error"}, body
    err = body["error"]
    assert err["code"] == "VALIDATION_ERROR"
    assert err["correlation_id"] == "cid-t21"
    assert resp.headers[CORRELATION_HEADER] == "cid-t21"
    if module_name == "api_app.main":
        # The API's body is unchanged by T2.1 (not in the permitted-change table).
        assert err == {"code": "VALIDATION_ERROR", "message": "Invalid chat request.",
                       "correlation_id": "cid-t21", "details": None}
    else:
        # details.errors names the offending parameter, with no echoed input or ctx.
        errors = err["details"]["errors"]
        assert errors and all(set(e) == {"loc", "msg", "type"} for e in errors)


def test_bad_iso_date_names_the_parameter() -> None:
    """T2.3: a malformed ``as_of_date`` is a canonical VALIDATION_ERROR naming the parameter."""
    client = _client("limmon_app.main")
    resp = client.get("/api/v1/limits", params={"counterparty_id": "X", "as_of_date": "2026/07/01"})
    assert resp.status_code == 422
    err = resp.json()["error"]
    assert err["code"] == "VALIDATION_ERROR"
    assert ["query", "as_of_date"] in [e["loc"] for e in err["details"]["errors"]]


@pytest.mark.parametrize(("service", "env_prefix", "artifact", "path"), [
    ("limmon_app", "LIMMON", {"anchor_as_of_date": "2026-07-01", "limits": []}, "/api/v1/breaches"),
    ("stress_app", "STRESS", {"scenarios": [], "results": []}, "/api/v1/scenarios"),
])
def test_empty_database_is_503_not_a_1970_envelope(service, env_prefix, artifact, path,
                                                   tmp_path, monkeypatch) -> None:
    """T2.3 / BUG-8: no loaded data is UPSTREAM_UNAVAILABLE (503), never an envelope dated 1970."""
    import json  # noqa: PLC0415

    seed_loader = importlib.import_module(f"{service}.seed_loader")
    art = tmp_path / "empty.json"
    art.write_text(json.dumps(artifact))
    db = tmp_path / "empty.sqlite"
    seed_loader.load(db_path=db, artifact_path=art)
    monkeypatch.setenv(f"{env_prefix}_DB_PATH", str(db))  # read per connection (P66)

    resp = _client(f"{service}.main").get(path)
    assert resp.status_code == 503, resp.text
    assert resp.json()["error"]["code"] == "UPSTREAM_UNAVAILABLE"
    assert "1970" not in resp.text
