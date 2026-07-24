"""Shared MCP gateway FastAPI app: tool discovery + execution over REST source systems.

The sole agent-facing adapter to the REST services. Validates every upstream response
against contract models; surfaces upstream failure as UPSTREAM_UNAVAILABLE and schema
failure as MALFORMED_UPSTREAM — never a fabricated/passthrough result. Execution is
delegated to the transport-neutral core in ``invoke.py`` shared with the stdio MCP
server (P24), so both transports behave identically by construction.
"""

from __future__ import annotations

from fastapi import FastAPI, Path, Request
from fastapi.responses import JSONResponse

from chennai_platform.contracts import HealthResponse, ReadyResponse, ToolInvokeRequest
from chennai_platform.contracts.faults import FAULT_HEADER
from chennai_platform.observability import get_logger
from chennai_platform.shared import CORRELATION_HEADER, new_correlation_id
from chennai_platform.shared.errors import ChennAIError

from .invoke import execute_tool
from .registry import TOOL_NAME_RE, TOOLS, ToolSpec, scoped_tools

logger = get_logger("mcp-gateway")

# Enforce the namespacing regex for every registered tool at import time.
for _name in TOOLS:
    assert TOOL_NAME_RE.match(_name), f"tool name violates namespacing rule: {_name}"


def _descriptor(spec: ToolSpec) -> dict:
    return {
        "name": spec.name,
        "domain": spec.domain,
        "description": spec.description,
        "input_schema": spec.input_model.model_json_schema(),
        "output_schema": spec.output_model.model_json_schema(),
        "source_system": spec.source_system,
    }


def create_app() -> FastAPI:
    app = FastAPI(title="ChennAI Shared MCP Gateway", version="0.1.0")

    @app.middleware("http")
    async def correlation_mw(request: Request, call_next):
        cid = request.headers.get(CORRELATION_HEADER) or new_correlation_id()
        request.state.correlation_id = cid
        response = await call_next(request)
        response.headers[CORRELATION_HEADER] = cid
        return response

    @app.exception_handler(ChennAIError)
    async def chennai_error_handler(request: Request, exc: ChennAIError):
        cid = getattr(request.state, "correlation_id", new_correlation_id())
        return JSONResponse(
            status_code=exc.http_status,
            content=exc.to_error_response(cid).model_dump(),
            headers={CORRELATION_HEADER: cid},
        )

    @app.get("/health", response_model=HealthResponse)
    async def health():
        return HealthResponse(status="ok", service="mcp-gateway")

    @app.get("/ready", response_model=ReadyResponse)
    async def ready():
        checks = {"registry": len(TOOLS) > 0}
        ok = all(checks.values())
        return JSONResponse(
            status_code=200 if ok else 503,
            content=ReadyResponse(ready=ok, service="mcp-gateway", checks=checks).model_dump(),
        )

    @app.get("/tools")
    async def list_tools(agent: str | None = None):
        return {"tools": [_descriptor(s) for s in scoped_tools(agent)]}

    @app.post("/tools/{tool_name}/invoke")
    async def invoke_tool(
        request: Request,
        body: ToolInvokeRequest,
        tool_name: str = Path(...),
    ):
        cid = body.correlation_id or getattr(request.state, "correlation_id", new_correlation_id())
        request.state.correlation_id = cid
        outcome = await execute_tool(
            tool_name, body.arguments, body.agent, cid, fault=request.headers.get(FAULT_HEADER)
        )
        return JSONResponse(
            status_code=outcome.status_code,
            content=outcome.body,
            headers={CORRELATION_HEADER: cid},
        )

    return app


app = create_app()
