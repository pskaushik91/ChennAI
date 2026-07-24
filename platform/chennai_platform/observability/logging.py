"""Structured logger with automatic secret redaction.

Every log record's message is passed through security redaction so credentials can
never leak into logs, even if a caller accidentally logs config or an exception text.
"""

from __future__ import annotations

import logging
import sys

from ..security.redaction import redact_text

_CONFIGURED: set[str] = set()


class _RedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:  # noqa: A003
        formatted = super().format(record)
        return redact_text(formatted)


def get_logger(name: str) -> logging.Logger:
    """Return a process-wide structured logger that redacts secrets on every record."""
    logger = logging.getLogger(name)
    if name not in _CONFIGURED:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(
            _RedactingFormatter(
                fmt="%(asctime)s %(levelname)s %(name)s [%(correlation_id)s] %(message)s",
                defaults={"correlation_id": "-"},
            )
        )
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
        _CONFIGURED.add(name)
    return logger
