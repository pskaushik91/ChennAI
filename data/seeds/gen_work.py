"""Work-management seed generation: epics, issues, sprints, releases (S6/S9).

Deterministic ticket set (~60 issues) across 2 epics and 4 sprints, 2 releases with
categorized linked issues, ≥1 known issue, and ≥1 blocker with an explicit reason.
"""

from __future__ import annotations

from typing import Any

from data.canonical.loader import Registry

_ASSIGNEES = ["Asha Menon", "Ravi Prasad", "Lena Fischer", "Tom Whitfield", "Priya Nair",
              "Marco Rossi", "Sara Okoye", "Dan Levent"]
_CATEGORIES = ["Feature", "Bug Fix", "Enhancement", "Known Issue"]
_TYPE_BY_CAT = {"Feature": "STORY", "Bug Fix": "BUG", "Enhancement": "STORY", "Known Issue": "BUG"}

_SPRINTS = [
    {"sprint_id": "SPR-21", "name": "Sprint 21", "state": "closed", "start_date": "2026-04-06", "end_date": "2026-04-19"},
    {"sprint_id": "SPR-22", "name": "Sprint 22", "state": "closed", "start_date": "2026-04-20", "end_date": "2026-05-03"},
    {"sprint_id": "SPR-23", "name": "Sprint 23", "state": "closed", "start_date": "2026-06-15", "end_date": "2026-06-28"},
    {"sprint_id": "SPR-24", "name": "Sprint 24", "state": "active", "start_date": "2026-06-29", "end_date": "2026-07-12"},
]

_EPICS = [
    ("CHEN-100", "ChennAI Agentic AI Platform", "Deliver the ChennAI credit-risk agentic assistant."),
    ("CHEN-200", "Credit Risk Data Quality", "Improve completeness and lineage of credit-risk data."),
]

# Curated stories/bugs so S6/S9 references are stable; padded deterministically after.
_SEED_ISSUES = [
    ("CHEN-712", "Feature", "Add multi-counterparty NSE comparison", "Done", "CHEN-100", "SPR-23", "REL-2026.05"),
    ("CHEN-698", "Feature", "LimMon breach alerts surfaced in chat UI", "Done", "CHEN-100", "SPR-23", "REL-2026.05"),
    ("CHEN-701", "Bug Fix", "Fix date parsing in stress scenario queries", "Done", "CHEN-100", "SPR-23", "REL-2026.05"),
    ("CHEN-664", "Enhancement", "Provenance block redesign", "Done", "CHEN-100", "SPR-23", "REL-2026.05"),
    ("CHEN-730", "Feature", "Cross-domain answer synthesis", "In Progress", "CHEN-100", "SPR-24", "REL-2026.06"),
    ("CHEN-735", "Enhancement", "Streaming progress events", "In Review", "CHEN-100", "SPR-24", "REL-2026.06"),
    ("CHEN-210", "Bug Fix", "Backfill missing collateral lineage", "Done", "CHEN-200", "SPR-22", "REL-2026.05"),
    ("CHEN-245", "Known Issue", "HVAR data latency ~15 min behind real time", "Open", "CHEN-200", "SPR-24", "REL-2026.06"),
]

# The mandated blocker (explicit reason).
_BLOCKER = ("CHEN-741", "Bug Fix", "MRM approval pending for release sign-off", "Blocked",
            "CHEN-100", "SPR-24", "REL-2026.06", "Awaiting MRM sign-off on the model-risk review.")


def generate_work(reg: Registry, anchor: str) -> tuple[dict, dict[str, Any], dict[str, Any], dict[str, Any]]:
    releases_meta = [
        {"release_id": "REL-2026.05", "version": "2026.05", "name": "ChennAI 2026.05",
         "date": "2026-06-28", "status": "Released"},
        {"release_id": "REL-2026.06", "version": "2026.06", "name": "ChennAI 2026.06",
         "date": "2026-07-12", "status": "Planned"},
    ]

    issues: list[dict] = []

    def add(key, cat, summary, status, epic, sprint, release, *, blocker=False, reason=None):
        issues.append({
            "key": key, "type": _TYPE_BY_CAT.get(cat, "STORY"), "summary": summary,
            "description": f"{summary}. Tracked under {epic} for the {sprint} sprint.",
            "status": status, "assignee": _ASSIGNEES[len(issues) % len(_ASSIGNEES)],
            "sprint": sprint, "epic_key": epic, "labels": [cat.lower().replace(" ", "-")],
            "category": cat, "is_blocker": blocker, "blocker_reason": reason,
            "release_id": release, "updated_at": anchor,
        })

    for key, cat, summary, status, epic, sprint, release in _SEED_ISSUES:
        add(key, cat, summary, status, epic, sprint, release)
    add(*_BLOCKER[:7], blocker=True, reason=_BLOCKER[7])

    # Epic records.
    for ekey, ename, edesc in _EPICS:
        issues.append({
            "key": ekey, "type": "EPIC", "summary": ename, "description": edesc,
            "status": "In Progress", "assignee": "Asha Menon", "sprint": None,
            "epic_key": None, "labels": ["epic"], "category": None,
            "is_blocker": False, "blocker_reason": None, "release_id": None, "updated_at": anchor,
        })

    # Deterministic padding to ~60 issues across epics/sprints.
    seq = 300
    statuses = ["To Do", "In Progress", "In Review", "Done"]
    while len(issues) < 62:
        i = seq - 300
        cat = _CATEGORIES[i % 3]  # exclude Known Issue from padding
        epic = _EPICS[i % 2][0]
        sprint = _SPRINTS[i % len(_SPRINTS)]["sprint_id"]
        release = "REL-2026.05" if sprint in ("SPR-21", "SPR-22", "SPR-23") else "REL-2026.06"
        status = "Done" if sprint != "SPR-24" else statuses[i % len(statuses)]
        add(f"CHEN-{seq}", cat, f"{cat}: work item {seq}", status, epic, sprint, release)
        seq += 1

    # Link releases to their issues.
    for rel in releases_meta:
        rel["linked_issue_keys"] = sorted(
            it["key"] for it in issues if it.get("release_id") == rel["release_id"] and it["type"] != "EPIC"
        )

    # ---- Phase 3 (WS4): Confluence-style documents + comments --------------
    documents = [
        {"doc_id": "DOC-001", "title": "ChennAI 2026.05 Release Notes",
         "space": "CHEN", "author": "Asha Menon",
         "body": ("Release notes for ChennAI 2026.05. Headline features: multi-counterparty "
                  "NSE comparison (CHEN-712) and LimMon breach alerts in the chat UI (CHEN-698). "
                  "Includes the provenance block redesign (CHEN-664)."),
         "created_at": "2026-06-27", "updated_at": "2026-06-28",
         "linked_issue_keys": ["CHEN-712", "CHEN-698", "CHEN-664"], "labels": ["release-notes"]},
        {"doc_id": "DOC-002", "title": "Runbook: credit-risk data refresh",
         "space": "CHEN", "author": "Ravi Prasad",
         "body": ("Operational runbook for the daily credit-risk data refresh: SLAM feed cut-off, "
                  "netting-engine run, and MadRisk publication windows. Escalation path documented."),
         "created_at": "2026-05-11", "updated_at": "2026-06-15",
         "linked_issue_keys": ["CHEN-210"], "labels": ["runbook", "operations"]},
        {"doc_id": "DOC-003", "title": "Known issue: HVAR latency",
         "space": "CHEN", "author": "Lena Fischer",
         "body": ("HVAR reporting currently lags real time by roughly 15 minutes (CHEN-245). "
                  "Impact assessment and mitigation options are tracked here."),
         "created_at": "2026-06-20", "updated_at": "2026-07-01",
         "linked_issue_keys": ["CHEN-245"], "labels": ["known-issue"]},
        {"doc_id": "DOC-004", "title": "MRM sign-off checklist for 2026.06",
         "space": "CHEN", "author": "Tom Whitfield",
         "body": ("Checklist tracking the model-risk-management review blocking the 2026.06 "
                  "release sign-off (CHEN-741). Outstanding items and owners listed."),
         "created_at": "2026-06-29", "updated_at": "2026-07-01",
         "linked_issue_keys": ["CHEN-741"], "labels": ["governance"]},
    ]

    comments = [
        {"comment_id": "CMT-001", "parent_type": "ISSUE", "parent_id": "CHEN-741",
         "author": "Priya Nair", "created_at": "2026-06-30",
         "body": "MRM review session booked; sign-off expected within the sprint."},
        {"comment_id": "CMT-002", "parent_type": "ISSUE", "parent_id": "CHEN-741",
         "author": "Asha Menon", "created_at": "2026-07-01",
         "body": "Blocking 2026.06 until the model-risk review lands — see DOC-004 checklist."},
        {"comment_id": "CMT-003", "parent_type": "ISSUE", "parent_id": "CHEN-245",
         "author": "Lena Fischer", "created_at": "2026-06-28",
         "body": "Latency traced to the upstream aggregation window; workaround documented in DOC-003."},
        {"comment_id": "CMT-004", "parent_type": "DOCUMENT", "parent_id": "DOC-001",
         "author": "Dan Levent", "created_at": "2026-06-28",
         "body": "Confirmed the categorized issue list matches the release scope."},
        {"comment_id": "CMT-005", "parent_type": "DOCUMENT", "parent_id": "DOC-002",
         "author": "Marco Rossi", "created_at": "2026-06-16",
         "body": "Added the escalation contact for the netting-engine run."},
        {"comment_id": "CMT-006", "parent_type": "ISSUE", "parent_id": "CHEN-730",
         "author": "Sara Okoye", "created_at": "2026-07-01",
         "body": "Cross-domain synthesis behind a flag; integration tests in review."},
    ]

    artifact = {
        "source_system": "work-management",
        "anchor_as_of_date": anchor,
        "issues": issues,
        "sprints": _SPRINTS,
        "releases": releases_meta,
        "documents": documents,
        "comments": comments,
    }

    # S6 manifest: epic rollup + blocker + release contents.
    epic_children = [it for it in issues if it.get("epic_key") == "CHEN-100"]
    def _count(pred):
        return sum(1 for it in epic_children if pred(it))
    rel05 = next(r for r in releases_meta if r["release_id"] == "REL-2026.05")
    s6_entry = {
        "scenario_id": "S6",
        "description": "Epic rollup + blocker with reason + release with categorized linked issues.",
        "as_of_date": anchor,
        "expected": {
            "epic_key": "CHEN-100",
            "epic_children_total": len(epic_children),
            "epic_done": _count(lambda it: it["status"] == "Done"),
            "blocker_key": "CHEN-741",
            "blocker_reason": _BLOCKER[7],
            "known_issue_key": "CHEN-245",
            "release_id": "REL-2026.05",
            "release_issue_count": len(rel05["linked_issue_keys"]),
        },
        "invariants": [
            "epic rollup counts sum to epic_children_total",
            "blocker CHEN-741 has a non-empty blocker_reason",
            "release REL-2026.05 links ≥1 categorized issue",
        ],
    }
    s9_entry = {
        "scenario_id": "S9",
        "description": "Cross-domain: latest release contents + open blockers (Release Notes + JIRA).",
        "as_of_date": anchor,
        "expected": {
            "release_id": "REL-2026.05",
            "open_blocker_keys": sorted(it["key"] for it in issues if it["is_blocker"]),
        },
        "invariants": ["≥1 open blocker present with a reason"],
    }

    # S14 manifest (Phase 3 WS4): documents + comments with canonical issue links.
    issue_keys = {it["key"] for it in issues}
    s14_entry = {
        "scenario_id": "S14",
        "description": "Confluence-style documents + comments; all linked issue keys resolve.",
        "as_of_date": anchor,
        "expected": {
            "document_count": len(documents),
            "comment_count": len(comments),
            "release_doc_id": "DOC-001",
            "release_doc_linked_keys": documents[0]["linked_issue_keys"],
            "blocker_comment_ids": sorted(c["comment_id"] for c in comments
                                          if c["parent_type"] == "ISSUE" and c["parent_id"] == "CHEN-741"),
        },
        "invariants": [
            "every document linked_issue_key resolves to a real ticket",
            "every ISSUE comment parent_id resolves to a real ticket",
            "every DOCUMENT comment parent_id resolves to a real doc_id",
        ],
    }
    assert all(k in issue_keys for d in documents for k in d["linked_issue_keys"])
    return artifact, s6_entry, s9_entry, s14_entry
