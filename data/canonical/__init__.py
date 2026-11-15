"""Canonical entity & reference model: the single source of IDs and aliases."""

from .loader import (
    REGISTRY_PATH,
    Registry,
    Resolution,
    default_lineage_anchor,
    load_registry,
)

__all__ = ["REGISTRY_PATH", "Registry", "Resolution", "default_lineage_anchor", "load_registry"]
