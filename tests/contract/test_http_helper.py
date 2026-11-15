"""The one HTTP helper (refactor plan T2.2, R-16): body reading, error parsing, header building."""

from __future__ import annotations

import httpx
from chennai_platform.contracts.faults import FAULT_HEADER
from chennai_platform.shared import CORRELATION_HEADER
from chennai_platform.shared.http import correlation_headers, parse_error, safe_json


def _resp(content: bytes, status: int = 200) -> httpx.Response:
    return httpx.Response(status, content=content, headers={"content-type": "application/json"})


def test_safe_json_object_non_json_and_non_object() -> None:
    assert safe_json(_resp(b'{"a": 1}')) == {"a": 1}
    assert safe_json(_resp(b"<html>oops</html>")) == {}
    assert safe_json(_resp(b"[1, 2]")) == {}


def test_parse_error_reads_the_canonical_envelope() -> None:
    body = {"error": {"code": "NOT_FOUND", "message": "Unknown counterparty_id 'X'."}}
    assert parse_error(body, 404) == ("NOT_FOUND", "Unknown counterparty_id 'X'.")
    assert parse_error({"error": {"code": "VALIDATION_ERROR"}}, 422) == ("VALIDATION_ERROR", "upstream error")


def test_parse_error_defaults_by_status() -> None:
    assert parse_error({}, 404) == ("NOT_FOUND", "Upstream returned HTTP 404.")
    assert parse_error({"detail": "x"}, 500) == ("UPSTREAM_UNAVAILABLE", "Upstream returned HTTP 500.")


def test_correlation_headers_with_and_without_fault() -> None:
    assert correlation_headers("cid") == {CORRELATION_HEADER: "cid"}
    assert correlation_headers("cid", "unavailable") == {CORRELATION_HEADER: "cid", FAULT_HEADER: "unavailable"}
    assert correlation_headers("cid", "") == {CORRELATION_HEADER: "cid"}
