"""Source-system display labels used in agent prose (T1.3, R-06).

These are **today's exact strings**, which differ from the canonical registry's display names
(``"Atlas/Lineage"`` here vs ``"Atlas / Lineage"`` there, ``"JIRA/Confluence"`` vs
``"JIRA / Confluence (Quill)"``). Deriving them from the registry would change prompts and
narratives; unifying the two is a text change scheduled for T8.2.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

SOURCE_LABELS: Final[Mapping[str, str]] = MappingProxyType({
    "madrisk-credit": "MadRisk Credit",
    "stress-analyzer": "Stress Analyzer",
    "lms": "LimMon",
    "marina": "Marina Data",
    "atlas-lineage": "Atlas/Lineage",
    "work-management": "JIRA/Confluence",
})


def source_label(source_system_id: str) -> str:
    """Display label for a source system; an unknown id is shown as itself."""
    return SOURCE_LABELS.get(source_system_id, source_system_id)
