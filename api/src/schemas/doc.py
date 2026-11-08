"""Docs responses (Phase 5, D-03, D-07, D-08, D-14, D-19)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class DocSectionRef(BaseModel):
    anchor: str  # the GitHub-style heading slug: /docs/<path>#<anchor>
    heading: str
    level: int  # 1-4


class DocAuthor(BaseModel):
    id: int
    username: str
    name: str


class DocLink(BaseModel):
    """A `/docs/<path>#<anchor>` link found in a ticket's description or comments (D-09).
    `exists` is false for a missing page or section, and for a page hidden from the reader (D-19:
    then `page_title` and `section_heading` are null, exactly like a missing page)."""

    path: str
    anchor: str | None
    page_title: str | None
    section_heading: str | None
    exists: bool


class DocRef(BaseModel):
    path: str
    title: str


class DocTreeRow(BaseModel):
    path: str
    title: str
    source: str  # repo | team
    kind: str  # page | adr
    status: str | None  # proposed | accepted | superseded (ADRs), else null
    visibility: str  # team | lead (D-19; members never receive lead rows)
    spec_labels: list[str]
    position: int


class DocTreeResponse(BaseModel):
    pages: list[DocTreeRow]


class DocPageResponse(BaseModel):
    id: int
    path: str
    title: str
    source: str
    kind: str
    status: str | None
    visibility: str
    superseded_by: DocRef | None
    supersedes: list[DocRef]
    spec_labels: list[str]
    # Repo pages: links between repo docs are rewritten to /docs/… on read (the stored version
    # keeps the raw source).
    body_md: str
    sections: list[DocSectionRef]
    version: int
    revision: int
    author: DocAuthor | None  # null = the repo sync ("Repo")
    updated_at: datetime
    archived: bool
    archived_at: datetime | None


class DocSearchHit(BaseModel):
    path: str
    page_title: str
    anchor: str  # "" = a hit before the first heading (link to the page itself)
    heading: str
    # The FTS5 snippet: matches between U+0002 and U+0003, which doc text never contains. Clients
    # split on them and render the parts as text (never parse it as HTML).
    snippet: str
    visibility: str  # team | lead


class DocSearchResponse(BaseModel):
    q: str
    hits: list[DocSearchHit]


# ── Writes (team pages, D-05, D-14, D-19) ────────────────────────────────────
# No length or pattern rules here: `docs_service.validate_fields` owns them, so REST and MCP
# answer with the same codes (invalid_doc_title, doc_too_long, invalid_doc_status, …).


class DocCreateRequest(BaseModel):
    path: str
    title: str
    body_md: str
    # A status makes the page an ADR (proposed | accepted | superseded); the kind is fixed then.
    status: str | None = None
    superseded_by: str | None = None  # the path of the ADR that replaces this one
    spec_labels: list[str] = []
    visibility: str = "team"  # team | lead (D-19)
    change_note: str | None = None


class DocSaveRequest(BaseModel):
    """A save of a team page. Every omitted (null) field keeps its current value; `""` clears
    `status` / `superseded_by`. `revision` is the one the client loaded: a stale one is 409
    `stale_doc`, whose body carries the current `revision`."""

    title: str | None = None
    body_md: str | None = None
    status: str | None = None
    superseded_by: str | None = None
    spec_labels: list[str] | None = None
    visibility: str | None = None
    change_note: str | None = None
    revision: int


class DocSaveResponse(BaseModel):
    changed: bool  # false: nothing differed, so no version was written and revision is unchanged
    page: DocPageResponse


class DocVersionRow(BaseModel):
    version: int
    title: str
    author: DocAuthor | None  # null = the repo sync ("Repo")
    created_at: datetime
    change_note: str | None
    source_ref: str | None  # the bundle key of a repo version
    status: str | None
    visibility: str


class DocVersionListResponse(BaseModel):
    page_id: int
    path: str
    title: str
    current_version: int
    versions: list[DocVersionRow]  # newest first


class DocVersionResponse(BaseModel):
    page_id: int
    path: str
    source: str
    kind: str
    version: int
    current_version: int
    title: str
    body_md: str
    status: str | None
    superseded_by: DocRef | None
    spec_labels: list[str]
    visibility: str
    sections: list[DocSectionRef]  # this version's own outline
    author: DocAuthor | None
    created_at: datetime
    change_note: str | None
    source_ref: str | None


# ── Comments (D-06, D-07) ─────────────────────────────────────────────────────
# The body rules (1..100,000 characters after trimming, 422 `invalid_comment`) live in
# `docs_service`, like every other docs rule.


class DocCommentCreate(BaseModel):
    body_md: str


class DocCommentPatch(BaseModel):
    body_md: str


class DocCommentResponse(BaseModel):
    id: int
    page_id: int
    author: DocAuthor
    body_md: str
    created_at: datetime
    updated_at: datetime
    edited: bool  # updated after it was written


class DocCommentListResponse(BaseModel):
    items: list[DocCommentResponse]  # oldest first; deleted comments never appear


# ── Linked from tickets (D-09) ────────────────────────────────────────────────


class DocBacklink(BaseModel):
    id: int
    key: str  # UL-42
    title: str


class DocBacklinksResponse(BaseModel):
    items: list[DocBacklink]  # newest first, at most 20; only for pages the caller may see
