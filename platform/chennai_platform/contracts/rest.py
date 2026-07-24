"""Shared REST conventions: health/ready and pagination (contracts §3)."""

from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class HealthResponse(BaseModel):
    status: str = Field("ok", description="Liveness marker.")
    service: str


class ReadyResponse(BaseModel):
    ready: bool
    service: str
    checks: dict[str, bool] = Field(default_factory=dict)


class Page(BaseModel, Generic[T]):
    """Generic pagination envelope (``limit``/``offset`` + ``total``)."""

    items: list[T]
    total: int
    limit: int
    offset: int
