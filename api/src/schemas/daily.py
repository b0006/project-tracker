"""Async daily shapes (Phase 5.4, D-08..D-12).

A post is one person's Progress / Blocker / Help for one `TEAM_TZ` day, Markdown text with the
`UL-n` tickets it names resolved on read (`tickets`, one row per ticket and section; a deleted
ticket is gone, its key reads as plain text). `revision` is the optimistic-concurrency counter
(a stale one is 409 `stale_daily`, body `revision`). `posted_at` is the first save, `updated_at`
the last. The write body never carries a day or a user: the server decides both.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field

if TYPE_CHECKING:
    from ..services.daily_service import (
        DailyUserView,
        DayPersonView,
        DayView,
        HistoryView,
        MyDailyView,
        PostView,
    )

# A hard schema cap far above the service limit (2000 per section), so an oversized body is
# refused before it reaches the service; up to it, the service answers 422 `daily_too_long`.
_FIELD_MAX = 50_000


class DailyUser(BaseModel):
    id: int
    username: str
    name: str
    avatar_color: str | None


class DailyPostTicket(BaseModel):
    id: int
    key: str
    title: str
    status: str
    section: str  # progress | blocker | help


class DailyPost(BaseModel):
    id: int
    user: DailyUser
    day: date
    progress: str
    blocker: str
    help: str
    revision: int
    posted_at: datetime  # the first save
    updated_at: datetime  # the last save
    on_time: bool  # the first save came before the day's due time; never shown as "late"
    tickets: list[DailyPostTicket]


class MyDailyResponse(BaseModel):
    """`GET /daily/me`: today's own post or null, with the day, the team zone, when it is due
    and the revision the form sends back (null while there is no post)."""

    day: date
    tz: str
    due_at: datetime  # today's DAILY_DUE_TIME (TEAM_TZ) as a UTC instant
    revision: int | None
    post: DailyPost | None


class DailyDayPerson(BaseModel):
    user: DailyUser
    post: DailyPost | None  # null: not posted that day


class DailyDayResponse(BaseModel):
    """`GET /daily?day=`: every active person (members and leads, roster order) with their post
    of `day` or null. `posted` / `expected` is the one count, team-level; there is none per
    person. `today` is the team's today, so the UI never does time-zone math."""

    day: date
    today: date
    tz: str
    due_at: datetime  # that day's DAILY_DUE_TIME (TEAM_TZ) as a UTC instant
    posted: int
    expected: int
    people: list[DailyDayPerson]


class DailyHistoryResponse(BaseModel):
    """`GET /daily/history`: the posts of the days `from_day`..`to_day` (both included), newest
    day first. `user` is null for the team's history. `older` says whether a post exists before
    `from_day`; the next page passes `before = from_day`. No totals."""

    user: DailyUser | None
    from_day: date
    to_day: date
    older: bool
    posts: list[DailyPost]


class DailyPut(BaseModel):
    """`PUT /daily/me`: today's sections and the revision the form loaded (needed to edit; with
    no post today, send none). Like MCP `post_daily`, a section left out or null keeps today's
    text (empty on the first save) and `""` clears it, so a partial body never wipes the other
    sections. Any other key is 422 `invalid_input`, so a misspelled section is never silently
    stored as nothing. No role check precedes this, so refusing extras here is safe."""

    model_config = ConfigDict(extra="forbid")

    progress: str | None = Field(None, max_length=_FIELD_MAX)
    blocker: str | None = Field(None, max_length=_FIELD_MAX)
    help: str | None = Field(None, max_length=_FIELD_MAX)
    revision: int | None = None


def daily_user(user: DailyUserView) -> DailyUser:
    return DailyUser(
        id=user.id, username=user.username, name=user.name, avatar_color=user.avatar_color
    )


def daily_post(post: PostView) -> DailyPost:
    """A stored post (never a preview of a post that does not exist yet: it has an id)."""
    if post.id is None or post.revision is None:
        raise ValueError("daily_post needs a stored post")
    return DailyPost(
        id=post.id,
        user=daily_user(post.user),
        day=post.day,
        progress=post.progress,
        blocker=post.blocker,
        help=post.help,
        revision=post.revision,
        posted_at=post.posted_at,
        updated_at=post.updated_at,
        on_time=post.on_time,
        tickets=[
            DailyPostTicket(id=t.id, key=t.key, title=t.title, status=t.status, section=t.section)
            for t in post.tickets
        ],
    )


def my_daily_response(view: MyDailyView) -> MyDailyResponse:
    return MyDailyResponse(
        day=view.day,
        tz=view.tz,
        due_at=view.due_at,
        revision=view.revision,
        post=daily_post(view.post) if view.post is not None else None,
    )


def daily_day_response(view: DayView) -> DailyDayResponse:
    return DailyDayResponse(
        day=view.day,
        today=view.today,
        tz=view.tz,
        due_at=view.due_at,
        posted=view.posted,
        expected=view.expected,
        people=[_day_person(p) for p in view.people],
    )


def _day_person(person: DayPersonView) -> DailyDayPerson:
    return DailyDayPerson(
        user=daily_user(person.user),
        post=daily_post(person.post) if person.post is not None else None,
    )


def daily_history_response(view: HistoryView) -> DailyHistoryResponse:
    return DailyHistoryResponse(
        user=daily_user(view.user) if view.user is not None else None,
        from_day=view.from_day,
        to_day=view.to_day,
        older=view.older,
        posts=[daily_post(p) for p in view.posts],
    )
