"""``python -m agentconfig reset`` — drop every saved agent edit (``make agent-config-reset``).

Appends a ``reset_all`` revision, so it is safe while the stack runs and the history is kept.
"""

from __future__ import annotations

import sys

from chennai_platform.contracts import AgentConfigDocument

from agentconfig.store import AgentConfigStore


def main(argv: list[str]) -> int:
    if argv != ["reset"]:
        print("usage: python -m agentconfig reset", file=sys.stderr)
        return 2
    store = AgentConfigStore()
    try:
        revision, document = store.current()
        if not document.agents:
            print(f"agent configuration already empty (revision {revision})")
            return 0
        new = store.save(AgentConfigDocument(), revision, "reset_all", list(document.agents))
        print(f"agent configuration reset (revision {new})")
        return 0
    finally:
        store.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
