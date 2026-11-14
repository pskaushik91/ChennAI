"""Standard 2 — exactly one way to call each external system (refactor plan T0.4; R-14, R-15, R-16, R-30)."""

from __future__ import annotations

import ast

from ._scan import assert_allowlisted, parse, python_sources, rel, sites_key

LLM_CALL_SITES = {"platform/chennai_platform/shared/llm.py", "scripts/live_model_check.py"}
GATEWAY_FACTORY_CALLERS = {"agents/public.py"}
HTTPX_CLIENTS = {
    "platform/chennai_platform/shared/http.py",
    "agents/_runtime/gateway.py",            # today: both transports; T4.5 splits it into the package
    "agents/_runtime/gateway/http.py",
    "agents/_runtime/gateway/stdio.py",
    "agents/_runtime/retrieval_client.py",
    "mcp/shared-gateway/gateway_app/invoke.py",
    "knowledge/atlatica/ingestion/ingest.py",
    "scripts/_api.py",
}


def _is_chat_create(node: ast.AST) -> bool:
    """``<anything>.chat.completions.create`` as an attribute chain."""
    return (isinstance(node, ast.Attribute) and node.attr == "create"
            and isinstance(node.value, ast.Attribute) and node.value.attr == "completions"
            and isinstance(node.value.value, ast.Attribute) and node.value.value.attr == "chat")


def _count(path, predicate) -> list[int]:
    return sorted(n.lineno for n in ast.walk(parse(path)) if predicate(n))


def _offenders(allowed: set[str], predicate) -> dict[str, str]:
    out: dict[str, str] = {}
    for path in python_sources():
        r = rel(path)
        if r in allowed:
            continue
        lines = _count(path, predicate)
        if lines:
            out[sites_key(r, lines)] = f"lines {lines}"
    return out


def llm_call_offenders() -> dict[str, str]:
    return _offenders(LLM_CALL_SITES, _is_chat_create)


def _is_factory_call(node: ast.AST) -> bool:
    if not isinstance(node, ast.Call):
        return False
    f = node.func
    return (isinstance(f, ast.Name) and f.id == "make_gateway_client") or (
        isinstance(f, ast.Attribute) and f.attr == "make_gateway_client")


def gateway_factory_offenders() -> dict[str, str]:
    return _offenders(GATEWAY_FACTORY_CALLERS, _is_factory_call)


def _imports_httpx(node: ast.AST) -> bool:
    if isinstance(node, ast.Import):
        return any(a.name == "httpx" or a.name.startswith("httpx.") for a in node.names)
    return isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "httpx"


def httpx_offenders() -> dict[str, str]:
    return _offenders(HTTPX_CLIENTS, _imports_httpx)


def _body_fingerprint(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    """Arguments + body, docstring and names stripped: formatting and comments do not hide a copy."""
    body = fn.body
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
            and isinstance(body[0].value.value, str):
        body = body[1:]
    return ast.dump(fn.args) + "".join(ast.dump(s) for s in body)


def _accepted_duplicate(files: set[str]) -> bool:
    """Two duplications the plan accepts on purpose (§8), so they are exempt in code, not listed:

    * one copy per simulator — the six services must not share code (root rule 1, P5), and
      ``platform`` may not hold DB access, so their ``connect``/``anchor`` stay duplicated;
    * inside ``data/seeds/`` — deterministic generators whose byte-identical output is the contract.
    """
    services = {f.split("/")[1] for f in files if f.startswith("services/")}
    if len(services) == len(files):
        return True
    return all(f.startswith("data/seeds/") for f in files)


def duplicate_helper_offenders() -> dict[str, str]:
    seen: dict[str, list[str]] = {}
    for path in python_sources():
        for node in parse(path).body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                seen.setdefault(_body_fingerprint(node), []).append(f"{rel(path)}::{node.name}")
    out: dict[str, str] = {}
    for sites in seen.values():
        files = {s.split("::")[0] for s in sites}
        if len(files) < 2 or _accepted_duplicate(files):
            continue
        for s in sites:
            out[s] = "same body as " + ", ".join(x for x in sites if x != s)
    return out


def test_single_llm_call_site() -> None:
    assert_allowlisted("single_llm_call_site", llm_call_offenders())


def test_single_gateway_factory_call() -> None:
    assert_allowlisted("single_gateway_factory_call", gateway_factory_offenders())


def test_httpx_only_in_clients() -> None:
    assert_allowlisted("httpx_only_in_clients", httpx_offenders())


def test_no_duplicate_helpers() -> None:
    assert_allowlisted("no_duplicate_helpers", duplicate_helper_offenders())
