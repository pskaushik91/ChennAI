"""Redaction helpers: values from env are never logged, printed, or serialized.

Applied to any config dump and to log records. Error messages name a missing variable,
never its value.
"""

from __future__ import annotations

import re
from typing import Any

# Env keys whose *values* are secrets and must never be emitted.
SECRET_ENV_KEYS = frozenset(
    {
        "OPENAI_API_KEY", "OPENAI_MODEL", "OPENAI_BASE_URL", "API_KEY", "AUTHORIZATION",
        # P58 — the evaluator provider. Many provider keys already trip the `sk-` pattern in
        # redact_text, but redact_config matches env names exactly, so name them here.
        # OPENROUTER_API_KEY is accepted as a fallback for EVALUATOR_API_KEY, so it needs the
        # same protection. EVALUATOR_MODEL is deliberately ABSENT: P59 shows it to the user, so
        # redacting it here would contradict the product.
        "EVALUATOR_API_KEY", "EVALUATOR_BASE_URL", "OPENROUTER_API_KEY",
    }
)

_REDACTED = "***REDACTED***"

# Common secret token shapes (OpenAI-style keys, bearer tokens). Each starts at a word boundary:
# without it, ordinary prose such as "Risk-Weighted Assets" matched as `sk-Weighted…` (P85).
_SECRET_PATTERNS = [
    re.compile(r"\bsk-[A-Za-z0-9_\-]{8,}"),
    re.compile(r"\bBearer\s+[A-Za-z0-9._\-]{8,}", re.IGNORECASE),
]


def redact_text(text: str) -> str:
    """Mask secret-looking substrings in an arbitrary string (logs, exceptions)."""
    if not text:
        return text
    out = text
    for pat in _SECRET_PATTERNS:
        out = pat.sub(_REDACTED, out)
    return out


def redact_config(data: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of a config-like mapping with secret values masked."""
    redacted: dict[str, Any] = {}
    for key, value in data.items():
        if key.upper() in SECRET_ENV_KEYS:
            redacted[key] = _REDACTED if value not in (None, "") else value
        elif isinstance(value, str):
            redacted[key] = redact_text(value)
        else:
            redacted[key] = value
    return redacted
