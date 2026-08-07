"""Path setup for the evaluation suite.

The gateway registry is the authority on tool descriptors and agent scopes, and the suite asserts
against it directly rather than against a fixture copy — so a scope change cannot pass unnoticed.
It lives outside the installed ``chennai_platform`` package, so its directory goes on ``sys.path``
the same way ``tests/evaluation/test_failure_modes.py`` already does for the service apps.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_GATEWAY = str(ROOT / "mcp" / "shared-gateway")
if _GATEWAY not in sys.path:
    sys.path.insert(0, _GATEWAY)


# --- `make eval-fast` must never skip -------------------------------------
# The Stop hook runs the fast scope, and pytest exits 0 when everything skips. A hook that reports
# green because it ran nothing is worse than no hook: it converts "unverified" into "verified".
# `EVAL_FAIL_ON_SKIP=1` turns any skip in that scope into a failure, so the guarantee survives
# someone later adding a skipif to a file the hook depends on.
_FAIL_ON_SKIP = bool(os.environ.get("EVAL_FAIL_ON_SKIP"))
_SKIPPED: list[str] = []


def pytest_runtest_logreport(report):  # noqa: D103
    if _FAIL_ON_SKIP and report.skipped:
        _SKIPPED.append(report.nodeid)


def pytest_sessionfinish(session, exitstatus):  # noqa: D103
    if _FAIL_ON_SKIP and _SKIPPED:
        print(
            "\nEVAL_FAIL_ON_SKIP: the fast evaluation scope must run with zero skips, but "
            f"{len(_SKIPPED)} test(s) skipped:\n  " + "\n  ".join(_SKIPPED)
        )
        session.exitstatus = 1
