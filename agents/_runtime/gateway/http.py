"""HTTP transport: the gateway's JSON tool surface (P24; the transport the deterministic tests use)."""

from __future__ import annotations

from typing import Any

import httpx
from chennai_platform.contracts import ErrorCode
from chennai_platform.shared.http import async_client, correlation_headers, safe_json
from chennai_platform.shared.settings import load_settings

from .types import ToolDescriptor, ToolInvocation


class GatewayToolClient:
    """Thin wrapper over the gateway's discovery + execution HTTP endpoints."""

    def __init__(self, base_url: str | None = None, timeout: float | None = None) -> None:
        # Settings are read here, at construction, never at import (P66).
        settings = load_settings()
        self.base_url = (base_url or settings.url("mcp-gateway")).rstrip("/")
        self.timeout = timeout if timeout is not None else settings.timeouts.gateway_http

    async def list_tools(self, agent: str | None = None) -> list[ToolDescriptor]:
        params = {"agent": agent} if agent else {}
        async with async_client(self.timeout) as client:
            resp = await client.get(f"{self.base_url}/tools", params=params)
            resp.raise_for_status()
            return resp.json()["tools"]

    async def invoke(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        agent: str | None,
        correlation_id: str,
    ) -> ToolInvocation:
        payload = {"agent": agent, "arguments": arguments, "correlation_id": correlation_id}
        try:
            async with async_client(self.timeout) as client:
                resp = await client.post(
                    f"{self.base_url}/tools/{tool_name}/invoke",
                    json=payload,
                    headers=correlation_headers(correlation_id),
                )
        except httpx.HTTPError as e:
            return ToolInvocation(
                tool=tool_name, ok=False, error_code=ErrorCode.UPSTREAM_UNAVAILABLE.value,
                error_message=f"gateway unreachable: {type(e).__name__}",
            )
        body = safe_json(resp)
        if resp.status_code == 200 and "data" in body:
            return ToolInvocation(tool=tool_name, ok=True, data=body["data"])
        err = body.get("error", {}) if isinstance(body, dict) else {}
        return ToolInvocation(
            tool=tool_name,
            ok=False,
            error_code=err.get("code", ErrorCode.UPSTREAM_UNAVAILABLE.value),
            error_message=err.get("message", f"HTTP {resp.status_code}"),
        )

    async def aclose(self) -> None:
        """No-op: this client opens a short-lived httpx client per call.

        Present so callers (the API lifespan) can shut either transport down identically.
        """
