"""Work-management FastAPI app: read-only issues, epics, sprints, releases over SQLite."""

from __future__ import annotations

from fastapi import FastAPI, Query, Request

from chennai_platform.contracts import (
    CommentRecord,
    CommentsResponse,
    DocumentDetailResponse,
    DocumentRecord,
    DocumentsResponse,
    EpicResponse,
    EpicRollup,
    Issue,
    IssuesResponse,
    ReleaseDetailResponse,
    ReleaseRecord,
    ReleasesResponse,
    SprintRecord,
    SprintsResponse,
)
from chennai_platform.shared.errors import NotFoundError, ValidationError
from chennai_platform.shared.service import envelope_kwargs, install_common

from . import db
from .settings import SOURCE_SYSTEM


def _issue(r) -> Issue:
    return Issue(
        key=r["key"], type=r["type"], summary=r["summary"], description=r["description"],
        status=r["status"], assignee=r["assignee"], sprint=r["sprint"], epic_key=r["epic_key"],
        labels=db.labels(r), category=r["category"], is_blocker=bool(r["is_blocker"]),
        blocker_reason=r["blocker_reason"], release_id=r["release_id"], updated_at=r["updated_at"],
    )


def _release(r) -> ReleaseRecord:
    return ReleaseRecord(release_id=r["release_id"], version=r["version"], name=r["name"],
                         date=r["date"], status=r["status"], linked_issue_keys=db.linked(r))


def _document(r) -> DocumentRecord:
    import json as _json
    return DocumentRecord(
        doc_id=r["doc_id"], title=r["title"], space=r["space"], author=r["author"], body=r["body"],
        created_at=r["created_at"], updated_at=r["updated_at"],
        linked_issue_keys=_json.loads(r["linked_json"]), labels=_json.loads(r["labels_json"]),
    )


def _comment(r) -> CommentRecord:
    return CommentRecord(comment_id=r["comment_id"], parent_type=r["parent_type"],
                         parent_id=r["parent_id"], author=r["author"], body=r["body"],
                         created_at=r["created_at"])


def create_app() -> FastAPI:
    app = FastAPI(title="Work-Management Simulator", version="0.1.0")
    install_common(app, SOURCE_SYSTEM, db.db_ready)

    @app.get("/api/v1/issues", response_model=IssuesResponse)
    async def issues(
        request: Request,
        epic_key: str | None = Query(None), sprint: str | None = Query(None),
        status: str | None = Query(None), blocked: bool | None = Query(None),
        release_id: str | None = Query(None),
        limit: int = Query(200, ge=1, le=500), offset: int = Query(0, ge=0),
    ):
        conn = db.connect()
        try:
            filters = {"epic_key": epic_key, "sprint": sprint, "status": status,
                       "blocked": blocked, "release_id": release_id}
            rows, total = db.issues(conn, filters, limit, offset)
            return IssuesResponse(items=[_issue(r) for r in rows], total=total, limit=limit, offset=offset,
                                  **envelope_kwargs(request, SOURCE_SYSTEM, db.anchor(conn)))
        finally:
            conn.close()

    @app.get("/api/v1/issues/{ticket_key}", response_model=IssuesResponse)
    async def issue_detail(request: Request, ticket_key: str):
        conn = db.connect()
        try:
            r = db.issue(conn, ticket_key)
            if r is None:
                raise NotFoundError(f"Unknown ticket '{ticket_key}'.", details={"ticket_key": ticket_key})
            return IssuesResponse(items=[_issue(r)], total=1, limit=1, offset=0,
                                  **envelope_kwargs(request, SOURCE_SYSTEM, db.anchor(conn)))
        finally:
            conn.close()

    @app.get("/api/v1/epics/{ticket_key}", response_model=EpicResponse)
    async def epic(request: Request, ticket_key: str):
        conn = db.connect()
        try:
            r = db.issue(conn, ticket_key)
            if r is None or r["type"] != "EPIC":
                raise NotFoundError(f"Unknown epic '{ticket_key}'.", details={"ticket_key": ticket_key})
            kids = db.children(conn, ticket_key)
            def c(pred):
                return sum(1 for k in kids if pred(k["status"]))
            rollup = EpicRollup(
                open=c(lambda s: s == "To Do"), in_progress=c(lambda s: s == "In Progress"),
                in_review=c(lambda s: s == "In Review"), done=c(lambda s: s == "Done"),
                blocked=c(lambda s: s == "Blocked"), total=len(kids),
            )
            return EpicResponse(epic=_issue(r), rollup=rollup, child_keys=[k["key"] for k in kids],
                                **envelope_kwargs(request, SOURCE_SYSTEM, db.anchor(conn)))
        finally:
            conn.close()

    @app.get("/api/v1/sprints", response_model=SprintsResponse)
    async def sprints(request: Request, state: str | None = Query(None)):
        conn = db.connect()
        try:
            rows = [r for r in db.sprints(conn) if not state or r["state"] == state]
            return SprintsResponse(
                items=[SprintRecord(sprint_id=r["sprint_id"], name=r["name"], state=r["state"],
                                    start_date=r["start_date"], end_date=r["end_date"]) for r in rows],
                total=len(rows), **envelope_kwargs(request, SOURCE_SYSTEM, db.anchor(conn)),
            )
        finally:
            conn.close()

    @app.get("/api/v1/documents", response_model=DocumentsResponse)
    async def documents(
        request: Request,
        linked_issue: str | None = Query(None, description="Return docs linking this ticket key"),
        limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0),
    ):
        conn = db.connect()
        try:
            rows, total = db.documents(conn, linked_issue, limit, offset)
            return DocumentsResponse(items=[_document(r) for r in rows], total=total,
                                     limit=limit, offset=offset,
                                     **envelope_kwargs(request, SOURCE_SYSTEM, db.anchor(conn)))
        finally:
            conn.close()

    @app.get("/api/v1/documents/{doc_id}", response_model=DocumentDetailResponse)
    async def document_detail(request: Request, doc_id: str):
        conn = db.connect()
        try:
            r = db.document(conn, doc_id)
            if r is None:
                raise NotFoundError(f"Unknown document '{doc_id}'.", details={"doc_id": doc_id})
            crows, _ = db.comments(conn, "DOCUMENT", doc_id, 500, 0)
            return DocumentDetailResponse(document=_document(r), comments=[_comment(c) for c in crows],
                                          **envelope_kwargs(request, SOURCE_SYSTEM, db.anchor(conn)))
        finally:
            conn.close()

    @app.get("/api/v1/comments", response_model=CommentsResponse)
    async def comments(
        request: Request,
        parent_type: str | None = Query(None, description="ISSUE | DOCUMENT"),
        parent_id: str | None = Query(None),
        limit: int = Query(200, ge=1, le=500), offset: int = Query(0, ge=0),
    ):
        if parent_type is not None and parent_type.upper() not in ("ISSUE", "DOCUMENT"):
            raise ValidationError("parent_type must be ISSUE or DOCUMENT.",
                                  details={"parent_type": parent_type})
        conn = db.connect()
        try:
            rows, total = db.comments(conn, parent_type, parent_id, limit, offset)
            return CommentsResponse(items=[_comment(r) for r in rows], total=total,
                                    limit=limit, offset=offset,
                                    **envelope_kwargs(request, SOURCE_SYSTEM, db.anchor(conn)))
        finally:
            conn.close()

    @app.get("/api/v1/releases", response_model=ReleasesResponse)
    async def releases(request: Request):
        conn = db.connect()
        try:
            rows = db.releases(conn)
            return ReleasesResponse(items=[_release(r) for r in rows], total=len(rows),
                                    **envelope_kwargs(request, SOURCE_SYSTEM, db.anchor(conn)))
        finally:
            conn.close()

    @app.get("/api/v1/releases/{release_id}", response_model=ReleaseDetailResponse)
    async def release_detail(request: Request, release_id: str):
        conn = db.connect()
        try:
            r = db.release(conn, release_id)
            if r is None:
                raise NotFoundError(f"Unknown release '{release_id}'.", details={"release_id": release_id})
            rows, _ = db.issues(conn, {"release_id": release_id}, 500, 0)
            return ReleaseDetailResponse(release=_release(r), issues=[_issue(x) for x in rows],
                                         **envelope_kwargs(request, SOURCE_SYSTEM, db.anchor(conn)))
        finally:
            conn.close()

    return app


app = create_app()
