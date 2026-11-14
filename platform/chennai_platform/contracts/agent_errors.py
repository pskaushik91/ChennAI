"""Error codes the agent layer records on its own calls (refactor plan T1.3, R-08; P66).

`ErrorCode` (``errors.py``) is the REST/MCP vocabulary every service and the gateway return. These
are the codes the agent runtime mints itself — for its synthetic tools and the Atlatica lookups —
and that travel on ``ToolInvocation.error_code`` / ``ToolCallRecord.error_code`` beside them.
Before this enum they were bare strings in four modules. Values are unchanged wire strings.
"""

from __future__ import annotations

from enum import StrEnum


class AgentErrorCode(StrEnum):
    ENTITY_NOT_FOUND = "ENTITY_NOT_FOUND"
    ENTITY_AMBIGUOUS = "ENTITY_AMBIGUOUS"
    CALC_ERROR = "CALC_ERROR"
    UNKNOWN_TOOL = "UNKNOWN_TOOL"
    RETRIEVAL_NO_RESULT = "RETRIEVAL_NO_RESULT"
