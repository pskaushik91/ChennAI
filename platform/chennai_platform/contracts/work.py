"""Work-management (JIRA/Confluence-style) REST response models (contracts §4).

Epics, issues, sprints, releases, blockers. Ticket keys appear on every record for
traceability. Read-only. Blocker reasons come from the data, never inferred.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from .envelope import Envelope


class Issue(BaseModel):
    key: str
    type: str = Field(..., description="EPIC | STORY | BUG | TASK.")
    summary: str
    description: str
    status: str = Field(..., description="e.g. To Do | In Progress | In Review | Done | Blocked.")
    assignee: str
    sprint: Optional[str] = None
    epic_key: Optional[str] = None
    labels: list[str] = Field(default_factory=list)
    category: Optional[str] = Field(
        None, description="Release-note category: Feature | Bug Fix | Enhancement | Known Issue."
    )
    is_blocker: bool = False
    blocker_reason: Optional[str] = None
    release_id: Optional[str] = None
    updated_at: str


class IssuesResponse(Envelope):
    items: list[Issue]
    total: int
    limit: int
    offset: int


class EpicRollup(BaseModel):
    open: int
    in_progress: int
    in_review: int
    done: int
    blocked: int
    total: int


class EpicResponse(Envelope):
    epic: Issue
    rollup: EpicRollup
    child_keys: list[str]


class SprintRecord(BaseModel):
    sprint_id: str
    name: str
    state: str = Field(..., description="active | closed | future.")
    start_date: str
    end_date: str


class SprintsResponse(Envelope):
    items: list[SprintRecord]
    total: int


class ReleaseRecord(BaseModel):
    release_id: str
    version: str
    name: str
    date: str
    status: str = Field(..., description="e.g. Released | Planned.")
    linked_issue_keys: list[str] = Field(default_factory=list)


class ReleasesResponse(Envelope):
    items: list[ReleaseRecord]
    total: int


class ReleaseDetailResponse(Envelope):
    release: ReleaseRecord
    issues: list[Issue]


# ---- Phase 3 (WS4): Confluence-style documents + comments ------------------
class CommentRecord(BaseModel):
    """A read-only comment on an issue or a document."""

    comment_id: str
    parent_type: str = Field(..., description="ISSUE | DOCUMENT.")
    parent_id: str = Field(..., description="Ticket key (ISSUE) or doc_id (DOCUMENT).")
    author: str
    body: str
    created_at: str


class DocumentRecord(BaseModel):
    """A Confluence-style page. Linked issue keys are canonical ticket keys."""

    doc_id: str
    title: str
    space: str = Field(..., description="Confluence-style space key, e.g. 'CHEN'.")
    author: str
    body: str
    created_at: str
    updated_at: str
    linked_issue_keys: list[str] = Field(default_factory=list)
    labels: list[str] = Field(default_factory=list)


class DocumentsResponse(Envelope):
    items: list[DocumentRecord]
    total: int
    limit: int
    offset: int


class DocumentDetailResponse(Envelope):
    document: DocumentRecord
    comments: list[CommentRecord]


class CommentsResponse(Envelope):
    items: list[CommentRecord]
    total: int
    limit: int
    offset: int
