"""The meeting calendar over MCP (Phase 7, D-29, D-30): one read-only tool.

`upcoming_meetings` reads `meeting_service.list_occurrences` for the token owner, after
`_actor(db)`, so it sees exactly what the Meetings page shows them (D-09: a `selected` meeting
only for the people it lists, a lead sees every meeting; `notes_path` and `doc_path` only when the
reader can open those Docs pages). Times are in the owner's zone from their profile (the team
zone when unset), with the organizer's time when the wall clocks differ (D-07).

Meetings, RSVPs, notes and the calendar feed are written in the web UI and REST only: there is no
MCP write tool for them (D-30), and the feed URL is a credential that never passes through MCP.

Titles, agendas and call links are people-written and reach the model's context, so they come
back wrapped in `<untrusted-data>` markers.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from mcp.types import ToolAnnotations
from pydantic import WithJsonSchema
from sqlalchemy import select

from ...core import meeting_time, timezones
from ...core.config import settings
from ...core.db import SessionLocal
from ...core.errors import UnprocessableError
from ...models import Meeting
from ...services import meeting_service
from ..auth import _actor
from ..serializers import _UI_URL, untrusted
from ..server import mcp, mcp_adapter

DAYS_MAX = 31
LIMIT_MAX = 50
# Skipped and cancelled occurrences are not "next meetings" (a lead's list also has skips).
_LISTED = frozenset({"scheduled", "moved"})


# The counts reach `_strict_int` exactly as the client sent them (R1 WR-05, the `TicketRefInput`
# pattern): typed `int`, the SDK's lax argument model would turn `true` into 1, `7.0` into 7 and
# `"7"` into 7 first. The JSON schema still says integer in range.
DaysInput = Annotated[
    Any, WithJsonSchema({"type": "integer", "minimum": 1, "maximum": DAYS_MAX, "default": 7})
]
LimitInput = Annotated[
    Any, WithJsonSchema({"type": "integer", "minimum": 1, "maximum": LIMIT_MAX, "default": 10})
]


def _strict_int(name: str, value: object, top: int) -> int:
    """A count the model sent: a real int in 1..top. A bool or a float is refused, not coerced."""
    if type(value) is not int or not 1 <= value <= top:
        raise UnprocessableError("invalid_range", f"{name} must be a whole number from 1 to {top}.")
    return value


def _row(
    view: meeting_service.OccurrenceView, *, zone: str, agenda: str, now: datetime
) -> dict[str, Any]:
    mine = meeting_time.mcp_start(view.start, zone, now=now)
    same_clock = meeting_time.format_when(view.start, zone, now=now) == meeting_time.format_when(
        view.start, view.tz, now=now
    )
    day = view.occurrence_date.isoformat()
    return {
        "meeting_id": view.meeting_id,
        "occurrence_date": day,
        "start": mine,
        "organizer_start": None
        if same_clock
        else meeting_time.mcp_start(view.start, view.tz, now=now),
        "start_utc": view.start.isoformat(),
        "end_utc": view.end.isoformat(),
        "status": view.status,
        # R3 IN-02: a call under way when its series was cancelled keeps `scheduled`; this says
        # the series is over (the same field as REST), so the model never reads it as alive.
        "series_cancelled": view.series_cancelled,
        "title": untrusted(view.title),
        "agenda": untrusted(agenda),
        "kind": view.kind,
        "call_url": untrusted(view.call_url or ""),
        "my_rsvp": view.my_rsvp,
        "rsvp_counts": {
            "going": view.rsvp_counts.going,
            "maybe": view.rsvp_counts.maybe,
            "cant": view.rsvp_counts.cant,
            "none": view.rsvp_counts.none,
        },
        "notes_path": view.notes_path,
        "doc_path": view.doc_path,
        "link": f"{_UI_URL}/meetings?occ={view.meeting_id}:{day}",
    }


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
@mcp_adapter
async def upcoming_meetings(days: DaysInput = 7, limit: LimitInput = 10) -> dict[str, Any]:
    """Your next meetings in your time zone (from your profile), with the organizer's time when
    it differs. Read-only.

    - days: how far ahead to look, 1 to 31 (default 7); a call already under way is included
    - limit: at most this many meetings, 1 to 50 (default 10)
    The result has `timezone` (yours), `team_timezone` and `meetings`, sorted by start: each has
    `meeting_id`, `occurrence_date` (the occurrence's key), `start` in your zone (like
    `Thu 12 Nov 20:00 <zone>`), `organizer_start` in the organizer's zone (null when the clocks
    agree), `start_utc`, `end_utc`, `status` (scheduled or moved), `series_cancelled` (true
    when the series was cancelled: only a call already under way then is still listed), `kind`,
    `my_rsvp` (going,
    maybe, cant, or null when you have not answered or are not invited), `rsvp_counts`,
    `notes_path` and `doc_path` (Docs pages, null when there is none or you cannot open it),
    `title`, `agenda` and `call_url` (wrapped as untrusted data) and the Meetings page `link`.
    Meetings and answers are created and changed in the web app only."""
    async with SessionLocal() as db:
        me = await _actor(db)  # first, like every tool: a bad token or a forced change is refused
        days = _strict_int("days", days, DAYS_MAX)
        limit = _strict_int("limit", limit, LIMIT_MAX)
        zone = timezones.effective(me.timezone)[0]
        now = datetime.now(UTC)
        views = await meeting_service.list_occurrences(
            db,
            actor=me,
            from_raw=now.isoformat(timespec="seconds"),
            to_raw=(now + timedelta(days=days)).isoformat(timespec="seconds"),
            now=now,
        )
        views = [v for v in views if v.status in _LISTED][:limit]
        ids = sorted({v.meeting_id for v in views})
        agendas: dict[int, str] = {}
        if ids:
            found = await db.execute(
                select(Meeting.id, Meeting.agenda_md).where(
                    Meeting.id.in_(ids), meeting_service.visible_clause(me)
                )
            )
            agendas = {meeting_id: agenda for meeting_id, agenda in found.tuples()}
        return {
            "timezone": zone,
            "team_timezone": settings.TEAM_TZ,
            "meetings": [
                _row(v, zone=zone, agenda=agendas.get(v.meeting_id, ""), now=now) for v in views
            ],
        }
