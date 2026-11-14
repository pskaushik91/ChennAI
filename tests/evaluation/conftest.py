"""Shared configuration for the evaluation suite.

The gateway registry is the authority on tool descriptors and agent scopes, and the suite asserts
against it directly rather than against a fixture copy — so a scope change cannot pass unnoticed.
Its directory (``mcp/shared-gateway``) is an import root declared in the repo-root ``pytest.ini``.
"""

from __future__ import annotations

import os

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
