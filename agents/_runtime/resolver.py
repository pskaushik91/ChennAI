"""Entity resolution over the canonical registry (the fast, deterministic resolution path).

Reads `data/canonical/registry.json` — static reference CONTEXT, not live data and not any
service datastore, so layering rule 2 holds. Originally the Phase-1 stand-in for the Atlatica
retrieval API; since Phase 2 both paths coexist deliberately (decision **P21**): the
orchestrator confirms ambiguous aliases through the Atlatica retrieval service and falls back
to this resolver when retrieval is unreachable, while the synthetic `resolve_counterparty`
runtime tool uses this resolver directly (fast, deterministic, same canonical data — so the two
always agree).

Resolution never fabricates: ambiguous names return candidates and are never auto-picked.
"""

from __future__ import annotations

from data.canonical import load_registry
from data.canonical.loader import Registry, Resolution


class RegistryResolver:
    def __init__(self, registry: Registry | None = None) -> None:
        self._reg = registry or load_registry()

    def resolve(self, name_or_id: str) -> Resolution:
        return self._reg.resolve(name_or_id)

    def display_name(self, counterparty_id: str) -> str | None:
        return self._reg.display_name(counterparty_id)

    def find_ambiguous(self, text: str) -> list[tuple[str, list[dict]]]:
        """Ambiguous aliases present in the text → [(alias, [{counterparty_id, display_name}])].

        Used by the orchestrator to raise an F2 clarification instead of auto-picking.
        """
        lowered = text.lower()
        out: list[tuple[str, list[dict]]] = []
        alias_to_ids: dict[str, set[str]] = {}
        for cp in self._reg.counterparties:
            for alias in cp.get("aliases", []):
                alias_to_ids.setdefault(alias.lower(), set()).add(cp["counterparty_id"])
        for alias in sorted(alias_to_ids, key=len, reverse=True):
            if len(alias) < 3 or len(alias_to_ids[alias]) < 2:
                continue
            if alias in lowered:
                ids = sorted(alias_to_ids[alias])
                out.append((alias, [{"counterparty_id": i, "display_name": self.display_name(i)} for i in ids]))
        return out

    def scan_message(self, text: str) -> list[Resolution]:
        """Find counterparty references present in free text (aliases + IDs).

        Returns distinct resolutions (resolved or ambiguous) for aliases that appear as
        whole-word-ish substrings, longest alias first to prefer the most specific match.
        """
        lowered = text.lower()
        hits: dict[str, Resolution] = {}
        # Collect (alias, ids) pairs, longest alias first.
        pairs: list[tuple[str, list[str]]] = []
        for cp in self._reg.counterparties:
            for alias in cp.get("aliases", []) + [cp["counterparty_id"]]:
                pairs.append((alias, [cp["counterparty_id"]]))
        # Merge alias -> ids for ambiguity.
        alias_to_ids: dict[str, set[str]] = {}
        for alias, ids in pairs:
            alias_to_ids.setdefault(alias.lower(), set()).update(ids)
        for alias in sorted(alias_to_ids, key=len, reverse=True):
            if len(alias) < 2:
                continue
            if alias in lowered:
                ids = sorted(alias_to_ids[alias])
                key = ",".join(ids)
                if key in hits:
                    continue
                if len(ids) == 1:
                    hits[key] = Resolution(status="resolved", counterparty_id=ids[0])
                else:
                    hits[key] = Resolution(status="ambiguous", candidates=ids)
        return list(hits.values())
