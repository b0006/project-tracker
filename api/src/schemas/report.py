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
    generated_at: datetime | None
    updated_at: datetime | None
    submitted_at: datetime | None
    latest_submission: ReportSubmission | None


class ReportSaveRequest(BaseModel):
    done: str = Field(max_length=_FIELD_MAX)
    planned: str = Field(max_length=_FIELD_MAX)
    problems: str = Field(max_length=_FIELD_MAX)
    revision: int


class ReportSubmitRequest(ReportSaveRequest):
    confirm: bool = False  # false: validate and return the rendered block, write nothing


class ReportSubmitResponse(BaseModel):
    applied: bool
    rendered_text: str
    ticket_refs: list[TicketRef]
    version: int | None
    revision: int
    submitted_at: datetime | None
