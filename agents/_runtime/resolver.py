"""Entity resolution over the canonical registry (the fast, deterministic resolution path).

Reads `data/canonical/registry.json` — static reference CONTEXT, not live data and not any
service datastore, so layering rule 2 holds. Originally the Phase-1 stand-in for the Atlatica
retrieval API; since Phase 2 both paths coexist deliberately (decision **P21**): the
orchestrator confirms ambiguous aliases through the Atlatica retrieval service and falls back
to this resolver when retrieval is unreachable, while the synthetic `resolve_counterparty`
runtime tool uses this resolver directly (fast, deterministic). The two agree because both match
a name against `data.canonical.lookup_keys` — ID, display name with or without "(demo)", alias
(**P79**; before it this resolver ignored display names and the paths disagreed).

Resolution never fabricates: ambiguous names return candidates and are never auto-picked.
"""

from __future__ import annotations

import re

from data.canonical import load_registry
from data.canonical.loader import Registry, Resolution

_SHORT_ALIAS = 3  # aliases this short are acronyms: matched case-sensitively by find_resolved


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

    def find_resolved(self, text: str) -> list[tuple[str, str]]:
        """Unambiguous counterparty mentions in ``text`` → ``[(alias as typed, counterparty_id)]``.

        Whole words only (``GS`` must not match inside ``GSST``), longest alias first, one entry per
        counterparty, in order of first appearance. Ambiguous aliases are skipped — they are the
        F2 clarification's job, never an auto-pick. Used by the orchestrator to resolve in code,
        once, before fan-out (T7.3, P74).
        """
        alias_to_ids: dict[str, set[str]] = {}
        for cp in self._reg.counterparties:
            for alias in [*cp.get("aliases", []), cp["counterparty_id"]]:
                alias_to_ids.setdefault(alias.lower(), set()).add(cp["counterparty_id"])
        exact = {a.lower(): a for cp in self._reg.counterparties for a in cp.get("aliases", [])
                 if len(a) <= _SHORT_ALIAS}
        found: dict[str, tuple[int, str]] = {}   # counterparty_id -> (position, alias as typed)
        taken: list[tuple[int, int]] = []
        for alias in sorted(alias_to_ids, key=len, reverse=True):
            ids = alias_to_ids[alias]
            if len(alias) < 2 or len(ids) != 1:
                continue
            # A short alias ("DB", "GS", "PIM") must match its exact case: "which db does RWA come
            # from?" names no counterparty.
            pattern, flags = (exact[alias], 0) if alias in exact else (alias, re.IGNORECASE)
            for m in re.finditer(rf"(?<![\w]){re.escape(pattern)}(?![\w])", text, flags=flags):
                if any(s <= m.start() < e for s, e in taken):
                    continue  # inside a longer alias already matched ("Goldman" in "Goldman Sachs")
                taken.append((m.start(), m.end()))
                (cid,) = ids
                if cid not in found or m.start() < found[cid][0]:
                    found[cid] = (m.start(), m.group(0))
        return [(alias, cid) for cid, (_, alias) in sorted(found.items(), key=lambda kv: kv[1][0])]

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
