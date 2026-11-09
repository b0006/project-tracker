"""Friday report shapes (D-04..D-12). Sections are plain text, one line per `UL-n` ticket;
`revision` is the optimistic-concurrency counter (a stale one is 409 `stale_draft`).

`week` is where the report's cycle sits: `current` and `previous` are editable, `past` is
read-only. `status` is `not_started` (never opened), `draft`, `submitted` (the latest snapshot
equals the draft) or `edited_after_submit`.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

# A hard schema cap far above the service limits (4000 per section, 10000 in total), so an
# oversized body is refused before it reaches the service (422 `report_too_long`).
_FIELD_MAX = 50_000


class ReportCycleInfo(BaseModel):
    key: str
    first_day: date
    last_day: date


class TicketRef(BaseModel):
    key: str
    title: str


class GithubHint(BaseModel):
    """A GitHub fact offered next to «Сложности» (D-27), never written into it: `PR #12 ждёт
    ревью 3 дня` or `PR #14: CI падает`, with the PR's URL."""

    text: str
    url: str | None


class DailyHintOut(BaseModel):
    """One of the member's own Blocker texts from a daily of the report's cycle (D-15), on one
    line, with the `UL-n` keys it named. Shown next to «Сложности», never written into it."""

    day: date
    text: str
    tickets: list[str]


class ReportSubmission(BaseModel):
    version: int
    submitted_at: datetime
    done: str
    planned: str
    problems: str
    rendered_text: str


class ReportResponse(BaseModel):
    id: int | None  # None for a past week the member never opened
    cycle: ReportCycleInfo
    week: Literal["current", "previous", "past"]
    editable: bool
    status: Literal["not_started", "draft", "submitted", "edited_after_submit"]
    done: str
    planned: str
    problems: str
    revision: int
    problems_hint: str
    blocked_hints: list[TicketRef]
    github_hints: list[GithubHint]
    daily_hints: list[DailyHintOut]
    generated_at: datetime | None
    updated_at: datetime | None
    submitted_at: datetime | None
    latest_submission: ReportSubmission | None


class ReportSaveRequest(BaseModel):
    done: str = Field(max_length=_FIELD_MAX)
    planned: str = Field(max_length=_FIELD_MAX)
    problems: str = Field(max_length=_FIELD_MAX)
    revision: int


class ReportRegenerateRequest(BaseModel):
    revision: int  # the version the member confirmed the regenerate against


class ReportSubmitRequest(ReportSaveRequest):
    confirm: bool = False  # false: validate and return the rendered block, write nothing


class ReportSubmitResponse(BaseModel):
    applied: bool
    rendered_text: str
    ticket_refs: list[TicketRef]
    version: int | None
    revision: int
    submitted_at: datetime | None


class MissingMember(BaseModel):
    """A roster member who has not submitted for the week. No timestamps or counts (D-11)."""

    id: int
    username: str
    name: str
    avatar_color: str | None
    has_draft: bool


class TeamReportResponse(BaseModel):
    """The lead's team report (D-03, D-11, D-12). `submitted`/`expected` count active members
    only; `team_text` is built from the stored submissions and is `""` when nobody submitted."""

    cycle: ReportCycleInfo
    week: Literal["current", "previous", "past"]
    editable: bool
    submitted: int
    expected: int
    missing: list[MissingMember]
    team_text: str


class CreateDraftsRequest(BaseModel):
    cycle: str = Field("current", max_length=16)  # current | previous


class CreateDraftsResponse(BaseModel):
    created: int


class TeamTelegramPostRequest(BaseModel):
    """Post the team report to the team Telegram chat (D-20): a preview unless `confirm`. A
    confirm sends back the preview's `text_sha256`, `binding_gen` and `cycle_key` (as `cycle`):
    422 `text_sha256_required` or `binding_gen_required` without them, 409 `team_chat_changed`
    when the team chat was bound again since, 409 `report_changed` when the report changed
    since."""

    cycle: str = Field("current", max_length=16)  # current | previous | 2026-W45
    confirm: bool = False
    text_sha256: str | None = Field(None, max_length=64)
    binding_gen: int | None = Field(None, ge=0)


class TelegramPartPreview(BaseModel):
    """One message as Telegram will show it, and its length in UTF-16 units."""

    text: str
    chars: int


class PostedInfo(BaseModel):
    """This exact text was already posted for the week to the current team chat binding: when,
    by whom (a display name) and the title of the chat it went to."""

    posted_at: datetime
    posted_by: str | None
    chat_title: str | None = None


class TeamTelegramPostResponse(BaseModel):
    """The preview (`applied` false, nothing written) or the confirm (`queued` messages).
    `text_sha256` fingerprints the previewed text and `binding_gen` the previewed team chat
    binding (it changes whenever the team chat is bound again); the confirm must send both back.
    `posted` is set
    when this exact text is already posted for the week to the current binding (then a confirm
    is 409 `already_posted`). `unknown_parts` lists the parts (1-based) that may or may not have
    arrived: they are never sent again. Never a chat or topic id (D-25)."""

    applied: bool
    cycle_key: str
    chat_title: str | None
    text_sha256: str
    binding_gen: int
    parts: list[TelegramPartPreview] = []
    submitted: int
    expected: int
    posted: PostedInfo | None = None
    queued: int = 0
    unknown_parts: list[int] = []
