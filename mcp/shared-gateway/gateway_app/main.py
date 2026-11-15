"""Shared MCP gateway FastAPI app: tool discovery + execution over REST source systems.

The sole agent-facing adapter to the REST services. Validates every upstream response
against contract models; surfaces upstream failure as UPSTREAM_UNAVAILABLE and schema
failure as MALFORMED_UPSTREAM — never a fabricated/passthrough result. Execution is
delegated to the transport-neutral core in ``invoke.py`` shared with the stdio MCP
server (P24), so both transports behave identically by construction.
"""

from __future__ import annotations

from chennai_platform.contracts import ToolInvokeRequest
from chennai_platform.contracts.faults import FAULT_HEADER
from chennai_platform.observability import get_logger
from chennai_platform.shared import CORRELATION_HEADER
from chennai_platform.shared.service import correlation_id_of, install_common
from fastapi import FastAPI, Path, Request
from fastapi.responses import JSONResponse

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

    install_common(app, "mcp-gateway", ready_checks={"registry": lambda: len(TOOLS) > 0})

    @app.get("/tools")
    async def list_tools(agent: str | None = None):
        return {"tools": [_descriptor(s) for s in scoped_tools(agent)]}

    @app.post("/tools/{tool_name}/invoke")
    async def invoke_tool(
        request: Request,
        body: ToolInvokeRequest,
        tool_name: str = Path(...),
    ):
        cid = body.correlation_id or correlation_id_of(request)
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
