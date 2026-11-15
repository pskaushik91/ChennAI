"""Source-system display labels used in agent prose (T1.3, R-06; collapsed onto the registry in T8.2).

The canonical registry (``data/canonical/registry.json``, written by ``data/canonical/build.py``) is
the one owner of each source system's display name; this module only reads it (P76). Agents may
read the registry — it is static reference context, as ``RegistryResolver`` already does.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from data.canonical import load_registry

SOURCE_LABELS: Final[Mapping[str, str]] = MappingProxyType(
    {s["source_system_id"]: s["display_name"] for s in load_registry().source_systems}
)


def source_label(source_system_id: str) -> str:
    """Display label for a source system; an unknown id is shown as itself."""
    return SOURCE_LABELS.get(source_system_id, source_system_id)
