"""The meeting calendar (Phase 7, CAL-01..CAL-03; D-08..D-16, D-33..D-35, A20, A22): the one
meeting read model and write path for REST, MCP, the ICS feed and the notify job.

A meeting is a series stored in the organizer's zone (`start_local` + `tz`, never a UTC start)
and expanded on read by `core/recurrence` into UTC occurrences keyed by their original local
date. Only a lead writes (`require_lead(actor)` is the first statement of every write, before
the body is validated or a meeting looked up). Every write records one append-only
`meeting_changes` row in the same flush (D-11); a meeting write is never a ticket event, so
nothing here calls the ticket event logger or writes an activity event or a bell notice (D-34).

Visibility (D-09) is one clause, `visible_clause(actor)`, used by every read: a lead (and the
CLI) sees every meeting, anyone else a `team` meeting or a `selected` one they are listed in. A
meeting the caller may not see answers exactly like one that does not exist (404 `not_found`).
The audience of a `team` meeting is every active non-system user at read time; a `selected`
meeting's is its listed people who are still active (the system user is never an attendee).
The bot's team chat has no actor: its read, `team_upcoming` (Phase 10, D-23), filters
`audience == "team"` itself and returns views with no call link, never `visible_clause(SYSTEM)`.

Services flush, adapters commit. This module imports only `core`, `models`, `authz` and
`sqlalchemy` at the top, never another service (`docs_service` is imported inside the functions
that need it, the `cycle_service` precedent), so the worker and MCP can import it without a
cycle.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from sqlalchemy import exists, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from ..core import doc_outline, recurrence, timezones
from ..core.config import settings
from ..core.errors import ConflictError, NotFoundError, UnprocessableError
from ..models import (
    DocPage,
    Meeting,
    MeetingAttendee,
    MeetingChange,
    MeetingException,
    MeetingOccurrenceNote,
    MeetingRsvp,
    User,
)
from .authz import Actor, SystemActor, is_lead, require_lead

log = logging.getLogger("tracker.meetings")

KINDS = ("intro", "sync", "retro", "demo", "rehearsal", "one_on_one", "other")
AUDIENCES = ("team", "selected")
RESPONSES = ("going", "maybe", "cant")
TITLE_MAX = 120
AGENDA_MAX = 10_000
CALL_URL_MAX = 500
ATTENDEES_MAX = 50
DURATION_MIN = 5
DURATION_MAX = 480
LIST_MAX_DAYS = 92
# The most occurrences one list or one calendar feed holds, over every meeting together (R1
# IN-04): beyond it the earliest are kept and one log line says so (counts only).
OCCURRENCES_MAX = 2000
NEXT_COUNT = 10
# A cancelled series stays in lists, with status `cancelled`, this long after the cancel (D-16).
CANCELLED_SHOWN = timedelta(days=7)
# The default list window: from the day before today to 14 days after it, both days included.
_DEFAULT_BACK_DAYS = 1
_DEFAULT_SPAN_DAYS = 16

# Dates a query or a body may name: strict `YYYY-MM-DD` (ASCII digits, then `fromisoformat`),
# from 2000 to 2100 (R1 WR-02): far beyond any real meeting and far below `datetime.max`, so
# the 366-day expansion windows past any accepted start stay representable.
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)
# An instant in a query: `YYYY-MM-DDTHH:MM[:SS[.ffffff]]` followed by `Z` or `±HH:MM`.
_INSTANT_RE = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(:[0-9]{2}(\.[0-9]{1,6})?)?"
    r"(Z|[+-][0-9]{2}:[0-9]{2})",
    re.ASCII,
)
MIN_DATE = date(2000, 1, 1)
MAX_DATE = date(2100, 1, 1)


# ── Views ────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class PersonView:
    id: int
    username: str
    name: str
    avatar_color: str | None


@dataclass(frozen=True)
class RsvpCountsView:
    going: int
    maybe: int
    cant: int
    none: int


@dataclass(frozen=True)
class OccurrenceView:
    meeting_id: int
    occurrence_date: date  # the original local date: the occurrence's key (D-13)
    start: datetime  # UTC
    end: datetime  # UTC
    start_local: str  # the organizer's wall time, `YYYY-MM-DDTHH:MM`
    tz: str  # the organizer's zone
    title: str
    kind: str
    recurrence: str
    duration_min: int  # this occurrence's (a move may change it)
    call_url: str | None
    status: str  # scheduled | moved | skipped (leads only) | cancelled
    moved_from: datetime | None  # the original UTC start of a moved occurrence
    my_rsvp: str | None
    my_reason: str | None  # the reason of the caller's own answer (R1 WR-01)
    rsvp_counts: RsvpCountsView
    notes_path: str | None
    doc_path: str | None
    is_attendee: bool
    # The series is cancelled (R2, for ui WR-05): an occurrence held before the cancel keeps its
    # own status, but nothing on it can be answered or changed any more.
    series_cancelled: bool


@dataclass(frozen=True)
class TeamOccurrenceView:
    """One coming occurrence of a `team` meeting as the bot's team chat shows it (Phase 10,
    D-23, ADR 0028). By construction it has no call link, no doc or notes path, no RSVP and no
    id, so the group can never render them."""

    title: str
    kind: str
    start: datetime  # UTC
    end: datetime  # UTC
    tz: str  # the organizer's zone
    status: str  # scheduled | moved


@dataclass(frozen=True)
class AttendeeView:
    user: PersonView
    response: str | None
    reason: str | None


@dataclass(frozen=True)
class OccurrenceDetailView:
    occurrence: OccurrenceView
    agenda_md: str
    organizer: PersonView
    audience: str
    until_date: date | None
    revision: int
    cancelled_at: datetime | None
    cancelled_by: PersonView | None
    attendees: tuple[AttendeeView, ...]


@dataclass(frozen=True)
class SeriesView:
    id: int
    title: str
    kind: str
    tz: str
    start_local: str
    duration_min: int
    recurrence: str
    until_date: date | None
    audience: str
    attendees: tuple[PersonView, ...]  # the selected people; empty for a `team` meeting
    call_url: str | None
    agenda_md: str
    doc_path: str | None
    organizer: PersonView
    revision: int
    cancelled_at: datetime | None
    cancelled_by: PersonView | None
    created_at: datetime
    updated_at: datetime
    next_occurrences: tuple[OccurrenceView, ...]


def _person(user: User) -> PersonView:
    return PersonView(
        id=user.id, username=user.username, name=user.name, avatar_color=user.avatar_color
    )


def _roster_order(u: User) -> tuple[str, str]:
    """Name order, the team views' roster order (copied, not imported: no service imports)."""
    return (u.name.casefold(), u.username.casefold())


# ── Small helpers ────────────────────────────────────────────────────────────


def _at(now: datetime | None) -> datetime:
    return now if now is not None else datetime.now(UTC)


def _actor_id(actor: Actor) -> int | None:
    return None if isinstance(actor, SystemActor) else actor.id


def _sees_all(actor: Actor) -> bool:
    return isinstance(actor, SystemActor) or is_lead(actor)


def _zone_of(actor: Actor) -> str:
    """The actor's effective zone (the team zone for the CLI)."""
    if isinstance(actor, SystemActor):
        return settings.TEAM_TZ
    return timezones.effective(actor.timezone)[0]


def visible_clause(actor: Actor) -> ColumnElement[bool]:
    """The one visibility filter (D-09): leads and the CLI see every meeting, anyone else a
    `team` meeting or a `selected` one that lists them. Put it in the WHERE of every read."""
    if _sees_all(actor):
        return true()
    listed = exists().where(
        MeetingAttendee.meeting_id == Meeting.id, MeetingAttendee.user_id == actor.id
    )
    return or_(Meeting.audience == "team", listed)


def rule_of(meeting: Meeting) -> recurrence.SeriesRule:
    """The pure series rule of a stored meeting."""
    return recurrence.SeriesRule(
        start_local=recurrence.parse_local(meeting.start_local),
        tz=meeting.tz,
        duration_min=meeting.duration_min,
        recurrence=meeting.recurrence,
        until_date=meeting.until_date,
    )


def _exception_rule(row: MeetingException) -> recurrence.ExceptionRule:
    return recurrence.ExceptionRule(
        occurrence_date=row.occurrence_date,
        action=row.action,
        start_local=recurrence.parse_local(row.start_local) if row.start_local else None,
        duration_min=row.duration_min,
    )


# ── Create ───────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class _Fields:
    title: str
    kind: str
    tz: str
    start_local: str
    duration_min: int
    recurrence: str
    until_date: date | None
    audience: str
    attendee_ids: tuple[int, ...]
    call_url: str | None
    agenda_md: str
    doc_path: str | None


def _only_keys(data: Mapping[str, Any] | Iterable[str], allowed: Iterable[str]) -> None:
    """A lead body names only its documented fields (R1 WR-04): the schema lets any key through
    so this runs after `require_lead`; a typo never saves nothing silently (422
    `invalid_input`). The detail lists the fields, never what was sent."""
    known = set(allowed)
    if any(key not in known for key in data):
        raise UnprocessableError(
            "invalid_input", f"Send only these fields: {', '.join(sorted(known))}."
        )


# A title is one line (R1 IN-06): no control character (newlines and tabs included), no line or
# paragraph separator and no lone surrogate. Of the format characters, only the ones that
# reorder or hide text are refused (R2 IN-02, narrowed to a deny-list in R3 WR-05): the bidi
# controls (U+061C, U+200E/U+200F, the embeddings and overrides U+202A..U+202E, the isolates
# U+2066..U+2069) would render the title reversed or spoofed in the bell, Telegram, the calendar
# and MCP; the zero-width space U+200B, the word joiner and invisible operators U+2060..U+2064
# and the BOM U+FEFF hide text. Every other format character stays: the zero-width joiner and
# non-joiner (an emoji family, Indic scripts), the tag characters of the England, Scotland and
# Wales flags (U+E0020..U+E007F) and the soft hyphen U+00AD pasted from web pages. The UI
# mirrors the rule (`ui/src/features/EditMeeting/meetingForm.ts`, `hasHiddenCharacter`).
_TITLE_REFUSED = frozenset({"Cc", "Cs", "Zl", "Zp"})
_TITLE_HIDDEN = frozenset(
    "\u061c\u200b\u200e\u200f\u202a\u202b\u202c\u202d\u202e"
    "\u2060\u2061\u2062\u2063\u2064\u2066\u2067\u2068\u2069\ufeff"
)
# Why a title was refused (`extra.reason`, for the UI's wording, like `invalid_occurrence_move`).
TITLE_LENGTH = "length"
TITLE_CHARACTERS = "characters"


def _title(raw: object) -> str:
    """1..`TITLE_MAX` characters after trimming (422 `invalid_meeting_title`, reason `length`),
    on one line with no hidden character (reason `characters`)."""
    title = raw.strip() if isinstance(raw, str) else ""
    if not 1 <= len(title) <= TITLE_MAX:
        raise UnprocessableError(
            "invalid_meeting_title",
            f"Give the meeting a title of 1 to {TITLE_MAX} characters.",
            extra={"reason": TITLE_LENGTH},
        )
    if any(unicodedata.category(ch) in _TITLE_REFUSED or ch in _TITLE_HIDDEN for ch in title):
        raise UnprocessableError(
            "invalid_meeting_title",
            "Keep the title on one line, with no control or hidden characters.",
            extra={"reason": TITLE_CHARACTERS},
        )
    return title


def _meeting_zone(raw: object) -> str:
    """The meeting's `tz` (the one zone rule), reported on the body's own field name (R1
    IN-04): 422 `invalid_timezone` with `field: "tz"`."""
    try:
        return timezones.normalise_zone(raw)
    except UnprocessableError as exc:
        raise UnprocessableError(exc.code, exc.detail, extra={"field": "tz"}) from None


def _kind(raw: object) -> str:
    if raw not in KINDS:
        raise UnprocessableError("invalid_meeting_kind", f"Pick a kind: {', '.join(KINDS)}.")
    return str(raw)


def _start_local(raw: object) -> str:
    """The organizer's wall time, strictly `YYYY-MM-DDTHH:MM` and a real minute from 2000 on
    (422 `invalid_input` with `field: "start_local"`)."""
    try:
        start = recurrence.parse_local(raw)  # type: ignore[arg-type]
    except ValueError:
        start = None
    if start is None or not MIN_DATE <= start.date() <= MAX_DATE:
        raise UnprocessableError(
            "invalid_input",
            "Give the start as YYYY-MM-DDTHH:MM in the meeting's time zone.",
            extra={"field": "start_local"},
        )
    return recurrence.format_local(start)


def _duration(raw: object) -> int:
    if isinstance(raw, bool) or not isinstance(raw, int) or not DURATION_MIN <= raw <= DURATION_MAX:
        raise UnprocessableError(
            "invalid_meeting_duration",
            f"A meeting lasts {DURATION_MIN} to {DURATION_MAX} minutes.",
        )
    return raw


def _invalid_recurrence(detail: str) -> UnprocessableError:
    return UnprocessableError("invalid_recurrence", detail)


def _recurrence(raw: object) -> str:
    value = "once" if raw is None else raw
    if value not in recurrence.RECURRENCES:
        raise _invalid_recurrence("Pick once, weekly or biweekly.")
    return str(value)


def _until(raw: object, *, rule: str, first: date) -> date | None:
    """The inclusive last date of a repeating series: a real `YYYY-MM-DD`, not before the first
    occurrence, never on a one-off (422 `invalid_recurrence`)."""
    if raw is None:
        return None
    if rule == "once":
        raise _invalid_recurrence("A one-off meeting has no end date.")
    until = None
    if isinstance(raw, str) and _DATE_RE.fullmatch(raw):
        try:
            until = date.fromisoformat(raw)
        except ValueError:
            until = None
    if until is None or until > MAX_DATE:
        raise _invalid_recurrence("Give the end date as YYYY-MM-DD.")
    if until < first:
        raise _invalid_recurrence("The end date is before the first meeting.")
    return until


def _invalid_attendees(detail: str, ids: Sequence[int] = ()) -> UnprocessableError:
    return UnprocessableError("invalid_attendees", detail, extra={"ids": list(ids)})


async def _attendees(
    db: AsyncSession, audience_raw: object, ids_raw: object
) -> tuple[str, tuple[int, ...]]:
    """The audience and, for `selected`, 1..`ATTENDEES_MAX` distinct active non-system users
    (422 `invalid_attendees`, `ids` naming the ones that cannot be invited; empty for a wrong
    count or shape)."""
    audience = "team" if audience_raw is None else audience_raw
    if audience not in AUDIENCES:
        raise _invalid_attendees("Pick team or selected people.")
    raw_ids = [] if ids_raw is None else ids_raw
    # A list of whole user ids (R1 WR-04, WR-07): never a string, a bool or a float, and never a
    # number SQLite cannot hold.
    if not isinstance(raw_ids, (list, tuple)) or any(type(i) is not int for i in raw_ids):
        raise _invalid_attendees("Send the people as a list of user ids.")
    out_of_range = sorted({i for i in raw_ids if not 1 <= i <= _MAX_ID})
    if out_of_range:
        raise _invalid_attendees("These people can't be invited.", out_of_range)
    ids = tuple(sorted(set(raw_ids)))
    if audience == "team":
        if ids:
            raise _invalid_attendees("A team meeting is for everyone: leave the people out.")
        return "team", ()
    if not 1 <= len(ids) <= ATTENDEES_MAX:
        raise _invalid_attendees(f"Pick 1 to {ATTENDEES_MAX} people.")
    found = set(
        (
            await db.execute(
                select(User.id).where(
                    User.id.in_(ids), User.is_active.is_(True), User.is_system.is_(False)
                )
            )
        ).scalars()
    )
    bad = [i for i in ids if i not in found]
    if bad:
        raise _invalid_attendees(
            f"These people can't be invited: {', '.join(str(i) for i in bad)}.", bad
        )
    return "selected", ids


def _call_url(raw: object) -> str | None:
    """An `https://` link with a host, at most `CALL_URL_MAX` characters, no whitespace and no
    control or format characters (422 `invalid_call_url`). Never fetched."""
    if raw is None or raw == "":
        return None
    url = raw if isinstance(raw, str) else ""
    ok = (
        0 < len(url) <= CALL_URL_MAX
        and url.startswith("https://")
        and not any(ch.isspace() or unicodedata.category(ch).startswith("C") for ch in url)
        and bool(urlsplit(url).hostname)
    )
    if not ok:
        raise UnprocessableError(
            "invalid_call_url",
            f"Use an https:// link of at most {CALL_URL_MAX} characters.",
        )
    return url


def _agenda(raw: object) -> str:
    if raw is not None and not isinstance(raw, str):
        raise UnprocessableError(
            "invalid_input", "The agenda must be text.", extra={"field": "agenda_md"}
        )
    agenda = raw or ""
    if len(agenda) > AGENDA_MAX:
        raise UnprocessableError(
            "meeting_too_long",
            f"The agenda is longer than {AGENDA_MAX:,} characters.",
            extra={"field": "agenda_md"},
        )
    return agenda


async def _doc_path(db: AsyncSession, actor: Actor, raw: object) -> str | None:
    """A Docs page the organizer can see (archived or lead-only pages included), else 422
    `unknown_doc`."""
    if raw is None or raw == "":
        return None
    from . import docs_service  # here, not at the top: no service imports (module docstring)

    path = raw if isinstance(raw, str) else ""
    found = (
        await db.execute(
            select(DocPage.id).where(DocPage.path == path, docs_service.visible_clause(actor))
        )
    ).scalar_one_or_none()
    if found is None:
        raise UnprocessableError("unknown_doc", "No Docs page has that path.")
    return path


async def _validate_fields(
    db: AsyncSession,
    *,
    actor: Actor,
    data: Mapping[str, Any],
    current: _Fields | None = None,
) -> _Fields:
    """The fields of a create (`current` None: every field checked, a left-out one takes its
    default) or of an edit (`current` the stored fields: only the keys present in `data` are
    checked, the rest kept as stored, so a field nobody touched is never refused). In the D-10
    order, each field with its D-35 code. In an edit an explicit null clears `until_date`,
    `call_url` and `doc_path` (and `""` the agenda); a null where a value is required is that
    field's code. The end date is re-checked whenever the start, the recurrence or the end date
    is sent; the people whenever the audience or the people are sent."""

    def sent(name: str) -> bool:
        return current is None or name in data

    title = _title(data.get("title")) if sent("title") else current.title
    kind = _kind(data.get("kind")) if sent("kind") else current.kind
    if current is None:
        zone = data.get("tz")
        tz = _zone_of(actor) if zone is None else _meeting_zone(zone)
    else:
        tz = _meeting_zone(data["tz"]) if "tz" in data else current.tz
    start_local = (
        _start_local(data.get("start_local")) if sent("start_local") else current.start_local
    )
    duration = _duration(data.get("duration_min")) if sent("duration_min") else current.duration_min
    if current is None:
        rule = _recurrence(data.get("recurrence"))
    elif "recurrence" in data:
        if data["recurrence"] is None:
            raise _invalid_recurrence("Pick once, weekly or biweekly.")
        rule = _recurrence(data["recurrence"])
    else:
        rule = current.recurrence
    first = date.fromisoformat(start_local[:10])
    if current is None:
        until = _until(data.get("until_date"), rule=rule, first=first)
    elif any(name in data for name in ("until_date", "recurrence", "start_local")):
        if "until_date" in data:
            raw_until = data["until_date"]
        else:
            raw_until = current.until_date.isoformat() if current.until_date else None
        until = _until(raw_until, rule=rule, first=first)
    else:
        until = current.until_date
    if current is None:
        audience, ids = await _attendees(db, data.get("audience"), data.get("attendee_ids"))
    elif "audience" in data or "attendee_ids" in data:
        if "audience" in data and data["audience"] is None:
            raise _invalid_attendees("Pick team or selected people.")
        audience_raw = data.get("audience", current.audience)
        if "attendee_ids" in data:
            audience, ids = await _attendees(db, audience_raw, data["attendee_ids"])
        elif audience_raw == current.audience:
            audience, ids = current.audience, current.attendee_ids
        else:
            # A new audience without a list: `team` needs none, `selected` must name people.
            audience, ids = await _attendees(db, audience_raw, ())
    else:
        audience, ids = current.audience, current.attendee_ids
    call_url = _call_url(data.get("call_url")) if sent("call_url") else current.call_url
    agenda = _agenda(data.get("agenda_md")) if sent("agenda_md") else current.agenda_md
    doc_path = (
        await _doc_path(db, actor, data.get("doc_path")) if sent("doc_path") else current.doc_path
    )
    return _Fields(
        title=title,
        kind=kind,
        tz=tz,
        start_local=start_local,
        duration_min=duration,
        recurrence=rule,
        until_date=until,
        audience=audience,
        attendee_ids=ids,
        call_url=call_url,
        agenda_md=agenda,
        doc_path=doc_path,
    )


async def create_meeting(
    db: AsyncSession, *, actor: Actor, data: Mapping[str, Any], now: datetime | None = None
) -> Meeting:
    """Create a series (lead only, D-08), its attendee rows for a `selected` audience and one
    `create` row in `meeting_changes` (D-11), then flush. `data` is the request body's fields
    (`MeetingCreate`); `tz` left out is the lead's own effective zone. Any other key is 422
    `invalid_input`, checked after the role (R1 WR-04)."""
    require_lead(actor)
    _only_keys(data, EDITABLE)
    fields = await _validate_fields(db, actor=actor, data=data)
    at = _at(now)
    actor_id = _actor_id(actor)
    if actor_id is None:
        raise UnprocessableError("invalid_input", "A meeting needs a lead as its organizer.")
    meeting = Meeting(
        title=fields.title,
        kind=fields.kind,
        tz=fields.tz,
        start_local=fields.start_local,
        duration_min=fields.duration_min,
        recurrence=fields.recurrence,
        until_date=fields.until_date,
        audience=fields.audience,
        call_url=fields.call_url,
        agenda_md=fields.agenda_md,
        doc_path=fields.doc_path,
        organizer_id=actor_id,
        revision=1,
        created_at=at,
        updated_at=at,
        updated_by=actor_id,
    )
    db.add(meeting)
    await db.flush()
    db.add_all(MeetingAttendee(meeting_id=meeting.id, user_id=uid) for uid in fields.attendee_ids)
    db.add(
        MeetingChange(
            meeting_id=meeting.id,
            actor_id=actor_id,
            kind="create",
            occurrence_date=None,
            payload_json={
                "title": fields.title,
                "kind": fields.kind,
                "tz": fields.tz,
                "start_local": fields.start_local,
                "duration_min": fields.duration_min,
                "recurrence": fields.recurrence,
                "until_date": fields.until_date.isoformat() if fields.until_date else None,
                "audience": fields.audience,
                "attendee_ids": list(fields.attendee_ids),
                "call_url": fields.call_url,
                "agenda_md": fields.agenda_md,
                "doc_path": fields.doc_path,
            },
            created_at=at,
        )
    )
    await db.flush()
    return meeting


# ── Reads ────────────────────────────────────────────────────────────────────


def _invalid_range(detail: str) -> UnprocessableError:
    return UnprocessableError("invalid_range", detail)


def _bounded(d: date) -> date:
    if not MIN_DATE <= d <= MAX_DATE:
        raise _invalid_range("Pick dates between 2000 and 2100.")
    return d


def _bound(raw: str, zone: ZoneInfo, *, is_end: bool) -> datetime:
    """One end of a list window: a plain date is midnight in the caller's zone (an end date is
    included, so it means the next midnight); an instant needs `Z` or an offset."""
    if _DATE_RE.fullmatch(raw):
        try:
            d = _bounded(date.fromisoformat(raw))
        except ValueError:
            raise _invalid_range("Use a date like 2026-11-12.") from None
        if is_end:
            d += timedelta(days=1)
        return datetime.combine(d, time(0), tzinfo=zone).astimezone(UTC)
    if _INSTANT_RE.fullmatch(raw):
        try:
            parsed = datetime.fromisoformat(raw)
        except ValueError:
            raise _invalid_range("Use an instant like 2026-11-12T17:00:00Z.") from None
        _bounded(parsed.date())
        return parsed.astimezone(UTC)
    raise _invalid_range("Use a date like 2026-11-12 or an instant with a zone.")


def parse_window(
    from_raw: str | None, to_raw: str | None, *, zone: str, now: datetime
) -> tuple[datetime, datetime]:
    """The UTC window `[start, end)` of a list read (D-16, A22). Left out: from the day before
    today to 14 days after it (both included) in `zone`; only one end given: the other is 16
    days away. Empty, longer than `LIST_MAX_DAYS` (measured on the caller's wall clock, so a DST
    change does not count), naive or malformed is 422 `invalid_range`."""
    tz = ZoneInfo(zone)
    span = timedelta(days=_DEFAULT_SPAN_DAYS)
    if from_raw is None and to_raw is None:
        today = now.astimezone(tz).date()
        start = datetime.combine(
            today - timedelta(days=_DEFAULT_BACK_DAYS), time(0), tzinfo=tz
        ).astimezone(UTC)
        return start, (start.astimezone(tz) + span).astimezone(UTC)
    start = _bound(from_raw, tz, is_end=False) if from_raw is not None else None
    end = _bound(to_raw, tz, is_end=True) if to_raw is not None else None
    if start is None:
        assert end is not None
        start = (end.astimezone(tz).replace(tzinfo=None) - span).replace(tzinfo=tz)
        start = start.astimezone(UTC)
    if end is None:
        end = (start.astimezone(tz).replace(tzinfo=None) + span).replace(tzinfo=tz)
        end = end.astimezone(UTC)
    if end <= start:
        raise _invalid_range("The range is empty.")
    wall_span = end.astimezone(tz).replace(tzinfo=None) - start.astimezone(tz).replace(tzinfo=None)
    if wall_span > timedelta(days=LIST_MAX_DAYS):
        raise _invalid_range(f"The range is longer than {LIST_MAX_DAYS} days.")
    return start, end


@dataclass
class _Context:
    """What the occurrence rows of a set of meetings need, loaded in batched queries."""

    roster: dict[int, User]  # active non-system users
    listed: dict[int, list[int]]  # meeting id -> listed user ids (selected meetings)
    rsvps: dict[tuple[int, date], dict[int, MeetingRsvp]]
    notes: dict[tuple[int, date], str]
    visible_paths: set[str]  # the Docs paths the actor can open


async def _roster(db: AsyncSession) -> dict[int, User]:
    rows = (
        await db.execute(select(User).where(User.is_active.is_(True), User.is_system.is_(False)))
    ).scalars()
    return {u.id: u for u in rows}


async def _context(
    db: AsyncSession,
    actor: Actor,
    meetings: Sequence[Meeting],
    dates: Iterable[date],
) -> _Context:
    ids = [m.id for m in meetings]
    wanted = set(dates)
    roster = await _roster(db)
    listed: dict[int, list[int]] = {m.id: [] for m in meetings}
    rsvps: dict[tuple[int, date], dict[int, MeetingRsvp]] = {}
    notes: dict[tuple[int, date], str] = {}
    if ids:
        selected = [m.id for m in meetings if m.audience == "selected"]
        if selected:
            rows = await db.execute(
                select(MeetingAttendee.meeting_id, MeetingAttendee.user_id).where(
                    MeetingAttendee.meeting_id.in_(selected)
                )
            )
            for meeting_id, user_id in rows:
                listed[meeting_id].append(user_id)
        if wanted:
            for r in (
                await db.execute(
                    select(MeetingRsvp).where(
                        MeetingRsvp.meeting_id.in_(ids),
                        MeetingRsvp.occurrence_date.in_(wanted),
                    )
                )
            ).scalars():
                rsvps.setdefault((r.meeting_id, r.occurrence_date), {})[r.user_id] = r
            for n in (
                await db.execute(
                    select(MeetingOccurrenceNote).where(
                        MeetingOccurrenceNote.meeting_id.in_(ids),
                        MeetingOccurrenceNote.occurrence_date.in_(wanted),
                    )
                )
            ).scalars():
                notes[(n.meeting_id, n.occurrence_date)] = n.doc_path
    paths = {m.doc_path for m in meetings if m.doc_path} | set(notes.values())
    return _Context(
        roster=roster,
        listed=listed,
        rsvps=rsvps,
        notes=notes,
        visible_paths=await _visible_paths(db, actor, paths),
    )


async def _visible_paths(db: AsyncSession, actor: Actor, paths: set[str]) -> set[str]:
    """The Docs paths among `paths` the actor can open (A20): one batched lookup through
    `docs_service.visible_clause`, so a lead-only page's path (a 1:1's notes carry the
    attendee's name) never reaches a member."""
    if not paths:
        return set()
    from . import docs_service  # here, not at the top: no service imports (module docstring)

    rows = await db.execute(
        select(DocPage.path).where(DocPage.path.in_(paths), docs_service.visible_clause(actor))
    )
    return set(rows.scalars())


def _attendee_ids(meeting: Meeting, ctx: _Context) -> list[int]:
    """The meeting's audience now: every active non-system user for `team`, the listed people
    who are still active for `selected` (D-33)."""
    if meeting.audience == "team":
        return list(ctx.roster)
    return [uid for uid in ctx.listed.get(meeting.id, []) if uid in ctx.roster]


async def roster_ids(db: AsyncSession) -> set[int]:
    """The ids of every active non-system user: a `team` meeting's audience now (D-33)."""
    return set(await _roster(db))


async def current_attendees(db: AsyncSession, meetings: Sequence[Meeting]) -> dict[int, set[int]]:
    """Each meeting's audience now (the notify job's recipients, D-20): every active non-system
    user for `team`, the listed people who are still active for `selected`. The organizer of a
    `selected` meeting is an attendee only when listed. Two queries for any number of
    meetings."""
    roster = await roster_ids(db)
    out: dict[int, set[int]] = {
        m.id: set(roster) if m.audience == "team" else set() for m in meetings
    }
    selected = [m.id for m in meetings if m.audience == "selected"]
    if selected:
        rows = await db.execute(
            select(MeetingAttendee.meeting_id, MeetingAttendee.user_id).where(
                MeetingAttendee.meeting_id.in_(selected)
            )
        )
        for meeting_id, user_id in rows:
            if user_id in roster:
                out[meeting_id].add(user_id)
    return out


async def exception_rules(
    db: AsyncSession, ids: Sequence[int]
) -> dict[int, list[recurrence.ExceptionRule]]:
    """The stored skips and moves of each meeting, as pure rules (one query)."""
    return await _exceptions(db, ids)


def cancelled_by_series(cancelled_at: datetime | None, occ: recurrence.Occurrence) -> bool:
    """Whether a cancelled series cancels this occurrence (R1 WR-02, flow 29 step 4): only one
    that had not started when the series was cancelled. One that started before the cancel was
    held (or is under way) and keeps its own status. The one rule of the read model (REST, MCP,
    the bell) and the ICS feed."""
    return cancelled_at is not None and occ.start >= cancelled_at


def occurrence_status(meeting: Meeting, occ: recurrence.Occurrence) -> str:
    """`scheduled | moved | skipped | cancelled` of one occurrence as every surface shows it."""
    return "cancelled" if cancelled_by_series(meeting.cancelled_at, occ) else occ.status


def _shown_path(path: str | None, ctx: _Context) -> str | None:
    return path if path is not None and path in ctx.visible_paths else None


def _occurrence_view(
    meeting: Meeting, occ: recurrence.Occurrence, actor: Actor, ctx: _Context
) -> OccurrenceView:
    attendees = _attendee_ids(meeting, ctx)
    answers = ctx.rsvps.get((meeting.id, occ.occurrence_date), {})
    counts = {r: 0 for r in RESPONSES}
    for uid in attendees:
        answer = answers.get(uid)
        if answer is not None:
            counts[answer.response] += 1
    me = _actor_id(actor)
    is_attendee = me is not None and me in attendees
    mine = answers.get(me) if is_attendee and me is not None else None
    status = occurrence_status(meeting, occ)
    return OccurrenceView(
        meeting_id=meeting.id,
        occurrence_date=occ.occurrence_date,
        start=occ.start,
        end=occ.end,
        start_local=recurrence.format_local(occ.start_local),
        tz=meeting.tz,
        title=meeting.title,
        kind=meeting.kind,
        recurrence=meeting.recurrence,
        duration_min=int((occ.end - occ.start).total_seconds() // 60),
        call_url=meeting.call_url,
        status=status,
        moved_from=occ.original_start if occ.status == "moved" else None,
        my_rsvp=mine.response if mine is not None else None,
        my_reason=mine.reason if mine is not None else None,
        rsvp_counts=RsvpCountsView(
            going=counts["going"],
            maybe=counts["maybe"],
            cant=counts["cant"],
            none=len(attendees) - sum(counts.values()),
        ),
        notes_path=_shown_path(ctx.notes.get((meeting.id, occ.occurrence_date)), ctx),
        doc_path=_shown_path(meeting.doc_path, ctx),
        is_attendee=is_attendee,
        series_cancelled=meeting.cancelled_at is not None,
    )


async def _exceptions(
    db: AsyncSession, ids: Sequence[int]
) -> dict[int, list[recurrence.ExceptionRule]]:
    out: dict[int, list[recurrence.ExceptionRule]] = {i: [] for i in ids}
    if ids:
        for row in (
            await db.execute(select(MeetingException).where(MeetingException.meeting_id.in_(ids)))
        ).scalars():
            out[row.meeting_id].append(_exception_rule(row))
    return out


async def list_occurrences(
    db: AsyncSession,
    *,
    actor: Actor,
    from_raw: str | None = None,
    to_raw: str | None = None,
    now: datetime | None = None,
) -> list[OccurrenceView]:
    """Every occurrence the actor may see in the window (`parse_window`), sorted by start, then
    meeting id, at most `OCCURRENCES_MAX` (`cap_occurrences`: the nearest to now). Skipped occurrences only for leads; a
    cancelled series only within `CANCELLED_SHOWN` of its cancel, with status `cancelled`. Meetings, exceptions, attendees,
    RSVPs and notes load in one batched query each (no N+1)."""
    at = _at(now)
    start, end = parse_window(from_raw, to_raw, zone=_zone_of(actor), now=at)
    meetings = list(
        (
            await db.execute(
                select(Meeting)
                .where(
                    visible_clause(actor),
                    or_(
                        Meeting.cancelled_at.is_(None),
                        Meeting.cancelled_at > at - CANCELLED_SHOWN,
                    ),
                )
                .order_by(Meeting.id)
            )
        ).scalars()
    )
    exceptions = await _exceptions(db, [m.id for m in meetings])
    include_skipped = _sees_all(actor)
    found: list[tuple[Meeting, recurrence.Occurrence]] = []
    for meeting in meetings:
        for occ in recurrence.expand(
            rule_of(meeting),
            exceptions[meeting.id],
            start=start,
            end=end,
            include_skipped=include_skipped,
        ):
            found.append((meeting, occ))
    found.sort(key=lambda item: (item[1].start, item[0].id))
    found = cap_occurrences(found, "list", now=at, end_of=lambda item: item[1].end)
    ctx = await _context(db, actor, meetings, (occ.occurrence_date for _, occ in found))
    views = [_occurrence_view(m, occ, actor, ctx) for m, occ in found]
    views.sort(key=lambda v: (v.start, v.meeting_id))
    return views


async def team_upcoming(
    db: AsyncSession, *, now: datetime, days: int = 7, limit: int | None = 10
) -> list[TeamOccurrenceView]:
    """The next occurrences of `team` meetings, for the bot's team chat (Phase 10, D-11, D-23):
    the window `[now, now + days)` with overlap semantics like `list_occurrences` (a call
    already under way is included), scheduled or moved only, sorted by start then meeting id,
    at most `limit` (None: all of them, within `OCCURRENCES_MAX`, so the bot can say how many
    more there are). A cancelled series is not listed, and a skipped occurrence is never
    expanded, so every occurrence found is scheduled or moved (no status filter, review IN-06).

    The group has no actor, so this read filters `Meeting.audience == "team"` itself: it never
    goes through `visible_clause(SYSTEM)` (or any lead), which would show every `selected`
    meeting, a 1:1 included. The views carry no call link, doc or notes path, RSVP or id."""
    meetings = list(
        (
            await db.execute(
                select(Meeting)
                .where(Meeting.audience == "team", Meeting.cancelled_at.is_(None))
                .order_by(Meeting.id)
            )
        ).scalars()
    )
    exceptions = await _exceptions(db, [m.id for m in meetings])
    end = now + timedelta(days=days)
    found: list[tuple[Meeting, recurrence.Occurrence]] = []
    for meeting in meetings:
        found.extend(
            (meeting, occ)
            for occ in recurrence.expand(
                rule_of(meeting), exceptions[meeting.id], start=now, end=end, include_skipped=False
            )
        )
    found.sort(key=lambda item: (item[1].start, item[0].id))
    found = cap_occurrences(found, "team chat", now=now, end_of=lambda item: item[1].end)
    return [
        TeamOccurrenceView(
            title=m.title,
            kind=m.kind,
            start=occ.start,
            end=occ.end,
            tz=m.tz,
            status=occurrence_status(m, occ),
        )
        for m, occ in (found if limit is None else found[:limit])
    ]


def cap_occurrences[T](
    found: list[T], where: str, *, now: datetime, end_of: Callable[[T], datetime]
) -> list[T]:
    """`found` (sorted by start) cut to `OCCURRENCES_MAX` (R1 IN-04), keeping the ones nearest to
    `now` (R2 IN-06): every occurrence not over yet first, earliest first, then the most recent
    past ones; the order stays by start. A calendar app treats an event that drops off the feed
    as deleted, so a cut never drops a coming call for an older one."""
    if len(found) <= OCCURRENCES_MAX:
        return found
    log.warning("meetings: %s held %d occurrences, cut to %d", where, len(found), OCCURRENCES_MAX)
    ahead = [i for i, item in enumerate(found) if end_of(item) > now]
    past = [i for i, item in enumerate(found) if end_of(item) <= now]
    room = max(0, OCCURRENCES_MAX - len(ahead))
    keep = set(ahead[:OCCURRENCES_MAX]) | set(past[len(past) - room :] if room else ())
    return [item for i, item in enumerate(found) if i in keep]


async def series_view(
    db: AsyncSession, *, actor: Actor, meeting: Meeting, now: datetime | None = None
) -> SeriesView:
    """The series with its people, revision and next `NEXT_COUNT` occurrences (none once it is
    cancelled)."""
    at = _at(now)
    exceptions = (await _exceptions(db, [meeting.id]))[meeting.id]
    upcoming = (
        []
        if meeting.cancelled_at is not None
        else recurrence.next_occurrences(rule_of(meeting), exceptions, after=at, count=NEXT_COUNT)
    )
    ctx = await _context(db, actor, [meeting], (o.occurrence_date for o in upcoming))
    people = await _people(db, [meeting.organizer_id, meeting.cancelled_by])
    attendees = (
        ()
        if meeting.audience == "team"
        else tuple(
            _person(u)
            for u in sorted(
                (ctx.roster[uid] for uid in _attendee_ids(meeting, ctx)), key=_roster_order
            )
        )
    )
    return SeriesView(
        id=meeting.id,
        title=meeting.title,
        kind=meeting.kind,
        tz=meeting.tz,
        start_local=meeting.start_local,
        duration_min=meeting.duration_min,
        recurrence=meeting.recurrence,
        until_date=meeting.until_date,
        audience=meeting.audience,
        attendees=attendees,
        call_url=meeting.call_url,
        agenda_md=meeting.agenda_md,
        doc_path=_shown_path(meeting.doc_path, ctx),
        organizer=people[meeting.organizer_id],
        revision=meeting.revision,
        cancelled_at=meeting.cancelled_at,
        cancelled_by=people.get(meeting.cancelled_by) if meeting.cancelled_by else None,
        created_at=meeting.created_at,
        updated_at=meeting.updated_at,
        next_occurrences=tuple(_occurrence_view(meeting, o, actor, ctx) for o in upcoming),
    )


async def _people(db: AsyncSession, ids: Iterable[int | None]) -> dict[int, PersonView]:
    wanted = {i for i in ids if i is not None}
    if not wanted:
        return {}
    rows = (await db.execute(select(User).where(User.id.in_(wanted)))).scalars()
    return {u.id: _person(u) for u in rows}


# The ids and dates a path may name; anything else is simply not a meeting (404).
_MAX_ID = 2**63 - 1


async def _visible_meeting(db: AsyncSession, actor: Actor, meeting_id: int) -> Meeting:
    """The meeting when the actor may see it; a hidden and an unknown id answer the same 404
    `not_found` (D-09)."""
    if not 1 <= meeting_id <= _MAX_ID:
        raise NotFoundError()
    meeting = (
        await db.execute(select(Meeting).where(Meeting.id == meeting_id, visible_clause(actor)))
    ).scalar_one_or_none()
    if meeting is None:
        raise NotFoundError()
    return meeting


async def get_series(
    db: AsyncSession, *, actor: Actor, meeting_id: int, now: datetime | None = None
) -> SeriesView:
    """One series the actor may see (404 `not_found` otherwise)."""
    meeting = await _visible_meeting(db, actor, meeting_id)
    return await series_view(db, actor=actor, meeting=meeting, now=now)


def _occurrence_date(raw: str) -> date | None:
    if not _DATE_RE.fullmatch(raw):
        return None
    try:
        parsed = date.fromisoformat(raw)
    except ValueError:
        return None
    return parsed if MIN_DATE <= parsed <= MAX_DATE else None


def occurrence_key(raw: object) -> date | None:
    """An occurrence key (`YYYY-MM-DD`, in range) from a path or a notice payload, else None."""
    return _occurrence_date(raw) if isinstance(raw, str) else None


async def get_occurrence(
    db: AsyncSession,
    *,
    actor: Actor,
    meeting_id: int,
    date_raw: str,
    now: datetime | None = None,
) -> OccurrenceDetailView:
    """One occurrence, keyed by its original local date, with the agenda, the organizer and
    every attendee's answer. A hidden or unknown meeting, a malformed date, a date the series
    does not have and (for members) a skipped occurrence are all 404 `not_found`."""
    meeting = await _visible_meeting(db, actor, meeting_id)
    day = _occurrence_date(date_raw)
    if day is None:
        raise NotFoundError()
    exceptions = (await _exceptions(db, [meeting.id]))[meeting.id]
    occ = recurrence.occurrence_on(rule_of(meeting), exceptions, day)
    if occ is None or (occ.status == "skipped" and not _sees_all(actor)):
        raise NotFoundError()
    ctx = await _context(db, actor, [meeting], [day])
    people = await _people(db, [meeting.organizer_id, meeting.cancelled_by])
    answers = ctx.rsvps.get((meeting.id, day), {})
    attendees = []
    for user in sorted((ctx.roster[uid] for uid in _attendee_ids(meeting, ctx)), key=_roster_order):
        answer = answers.get(user.id)
        attendees.append(
            AttendeeView(
                user=_person(user),
                response=answer.response if answer is not None else None,
                reason=answer.reason if answer is not None else None,
            )
        )
    return OccurrenceDetailView(
        occurrence=_occurrence_view(meeting, occ, actor, ctx),
        agenda_md=meeting.agenda_md,
        organizer=people[meeting.organizer_id],
        audience=meeting.audience,
        until_date=meeting.until_date,
        revision=meeting.revision,
        cancelled_at=meeting.cancelled_at,
        cancelled_by=people.get(meeting.cancelled_by) if meeting.cancelled_by else None,
        attendees=tuple(attendees),
    )


# ── Occurrence exceptions: skip, move, restore (D-14) ────────────────────────
#
# The order of checks of every lead write (RESEARCH Pattern 3): `require_lead(actor)` → load
# (404) → a cancelled series (409 `meeting_cancelled`; restoring is allowed) → the occurrence
# (422 `unknown_occurrence`, 409 `occurrence_past`) → the body (422) → write plus one
# `meeting_changes` row in the same flush. An exception takes no revision: its key is the
# occurrence.

EXCEPTION_ACTIONS = recurrence.EXCEPTION_ACTIONS


def _iso(instant: datetime) -> str:
    """A UTC instant as `YYYY-MM-DDTHH:MM:SSZ` (the `meeting_changes` payload form)."""
    return instant.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _not_cancelled(meeting: Meeting) -> None:
    if meeting.cancelled_at is not None:
        raise ConflictError(
            "meeting_cancelled", "This meeting was cancelled, so it can no longer be changed."
        )


def _unknown_occurrence() -> UnprocessableError:
    return UnprocessableError("unknown_occurrence", "The meeting has no occurrence on that date.")


# Why a skip or move was refused (`extra.reason`, for the UI's wording): the body is not a
# skip or a move with a `YYYY-MM-DDTHH:MM` start in range, the new start is not in the future,
# or another occurrence of the series starts then.
MOVE_MALFORMED = "malformed"
MOVE_PAST = "past"
MOVE_COLLISION = "collision"


def _invalid_move(detail: str, reason: str = MOVE_MALFORMED) -> UnprocessableError:
    return UnprocessableError("invalid_occurrence_move", detail, extra={"reason": reason})


async def _exception_row(db: AsyncSession, meeting_id: int, day: date) -> MeetingException | None:
    return (
        await db.execute(
            select(MeetingException).where(
                MeetingException.meeting_id == meeting_id,
                MeetingException.occurrence_date == day,
            )
        )
    ).scalar_one_or_none()


async def _current_occurrence(
    db: AsyncSession, meeting: Meeting, date_raw: str, at: datetime
) -> tuple[date, recurrence.Occurrence, list[recurrence.ExceptionRule]]:
    """The occurrence keyed `date_raw` as it stands (after any exception): 422
    `unknown_occurrence` for a malformed date or one the series does not have, 409
    `occurrence_past` once its current start is not in the future."""
    day = _occurrence_date(date_raw)
    if day is None:
        raise _unknown_occurrence()
    exceptions = (await _exceptions(db, [meeting.id]))[meeting.id]
    occ = recurrence.occurrence_on(rule_of(meeting), exceptions, day)
    if occ is None:
        raise _unknown_occurrence()
    if occ.start <= at:
        raise ConflictError(
            "occurrence_past", "This occurrence has already started, so it can't be changed."
        )
    return day, occ, exceptions


def _record(
    db: AsyncSession,
    *,
    meeting: Meeting,
    actor_id: int | None,
    kind: str,
    day: date | None,
    payload: dict[str, Any],
    at: datetime,
) -> None:
    db.add(
        MeetingChange(
            meeting_id=meeting.id,
            actor_id=actor_id,
            kind=kind,
            occurrence_date=day,
            payload_json=payload,
            created_at=at,
        )
    )


def _collides(
    meeting: Meeting,
    exceptions: Sequence[recurrence.ExceptionRule],
    day: date,
    new_start: datetime,
) -> bool:
    """True when another non-skipped occurrence of the series starts at `new_start`."""
    others = [ex for ex in exceptions if ex.occurrence_date != day]
    window = recurrence.expand(
        rule_of(meeting),
        others,
        start=new_start - timedelta(days=1),
        end=new_start + timedelta(days=1),
    )
    return any(o.occurrence_date != day and o.start == new_start for o in window)


async def set_exception(
    db: AsyncSession,
    *,
    actor: Actor,
    meeting_id: int,
    date_raw: str,
    action: object,
    start_local: object = None,
    duration_min: object = None,
    extra_keys: Iterable[str] = (),
    now: datetime | None = None,
) -> OccurrenceDetailView:
    """Skip one occurrence or move it to a new wall time in the meeting's zone (lead only,
    D-14), keyed by its original local date. Either needs the occurrence's current start (the
    moved one for a moved occurrence) in the future. A skip of a moved occurrence keeps the
    moved time (R3 WR-01). A move may land on another date, must start in the future and must
    not start when another occurrence does (422 `invalid_occurrence_move`);
    a move back to the original start and duration removes the exception instead (a `restore`
    row). Repeating the stored exception writes nothing. Answers the occurrence as the lead
    sees it. `extra_keys` are the body's unknown keys (422 `invalid_input` after the role, R1
    WR-04)."""
    require_lead(actor)
    _only_keys(extra_keys, ())
    meeting = await _visible_meeting(db, actor, meeting_id)
    _not_cancelled(meeting)
    at = _at(now)
    day, occ, exceptions = await _current_occurrence(db, meeting, date_raw, at)
    if action not in EXCEPTION_ACTIONS:
        raise _invalid_move("Pick skip or move.")
    actor_id = _actor_id(actor)
    if actor_id is None:  # the CLI's SystemActor: an exception row needs a lead as its author
        raise UnprocessableError("invalid_input", "An exception needs a lead as its author.")
    row = await _exception_row(db, meeting.id, day)
    current_minutes = int((occ.end - occ.start).total_seconds() // 60)

    if action == "skip":
        if start_local is not None or duration_min is not None:
            raise _invalid_move("A skip takes no new start or duration.")
        if row is None or row.action != "skip":
            was = row.action if row is not None else None
            if row is None:
                row = MeetingException(meeting_id=meeting.id, occurrence_date=day)
                db.add(row)
            # A skip of a moved occurrence keeps the move's start and duration (R3 WR-01): the
            # skipped occurrence stays at the moved time, so a restore brings the move back and
            # the "already started" checks are judged against that time, not the original.
            row.action = "skip"
            row.created_by, row.created_at = actor_id, at
            _record(
                db,
                meeting=meeting,
                actor_id=actor_id,
                kind="skip",
                day=day,
                payload={
                    "from_start": _iso(occ.start),
                    "to_start": None,
                    "duration_min": current_minutes,
                    "was": was,
                },
                at=at,
            )
            await db.flush()
        return await get_occurrence(db, actor=actor, meeting_id=meeting.id, date_raw=date_raw)

    try:
        local = recurrence.parse_local(start_local)  # type: ignore[arg-type]
    except ValueError:
        raise _invalid_move(
            "Give the new start as YYYY-MM-DDTHH:MM in the meeting's zone."
        ) from None
    if not MIN_DATE <= local.date() <= MAX_DATE:
        raise _invalid_move("Give the new start as YYYY-MM-DDTHH:MM in the meeting's zone.")
    new_start = recurrence.to_utc(local, meeting.tz)
    if new_start <= at:
        raise _invalid_move("The new start is in the past.", MOVE_PAST)
    minutes = None if duration_min is None else _duration(duration_min)
    if _collides(meeting, exceptions, day, new_start):
        raise _invalid_move(
            "Another occurrence of this meeting starts at that time.", MOVE_COLLISION
        )

    effective_minutes = minutes if minutes is not None else meeting.duration_min
    if new_start == occ.original_start and effective_minutes == meeting.duration_min:
        # Back where it was: the occurrence is no longer an exception.
        if row is not None:
            was = row.action
            await db.delete(row)
            _record(
                db,
                meeting=meeting,
                actor_id=actor_id,
                kind="restore",
                day=day,
                payload={
                    "from_start": _iso(occ.start),
                    "to_start": _iso(occ.original_start),
                    "was": was,
                },
                at=at,
            )
            await db.flush()
        return await get_occurrence(db, actor=actor, meeting_id=meeting.id, date_raw=date_raw)

    stored_local = recurrence.format_local(local)
    same = (
        row is not None
        and row.action == "move"
        and row.start_local == stored_local
        and row.duration_min == minutes
    )
    if not same:
        # What the occurrence was before (R1 WR-05): a move of a skipped occurrence puts it back
        # on, it does not move it from a slot people were told was cancelled.
        was = row.action if row is not None else None
        if row is None:
            row = MeetingException(meeting_id=meeting.id, occurrence_date=day)
            db.add(row)
        row.action, row.start_local, row.duration_min = "move", stored_local, minutes
        row.created_by, row.created_at = actor_id, at
        _record(
            db,
            meeting=meeting,
            actor_id=actor_id,
            kind="move",
            day=day,
            payload={
                "from_start": _iso(occ.start),
                "to_start": _iso(new_start),
                "duration_min": effective_minutes,
                "was": was,
            },
            at=at,
        )
        await db.flush()
    return await get_occurrence(db, actor=actor, meeting_id=meeting.id, date_raw=date_raw)


async def clear_exception(
    db: AsyncSession,
    *,
    actor: Actor,
    meeting_id: int,
    date_raw: str,
    now: datetime | None = None,
) -> OccurrenceDetailView:
    """Undo one occurrence's skip or move (lead only, D-14) and record one `restore` row.
    Allowed on a cancelled series (D-35). Nothing to restore is 404 `not_found`.

    A skip of a moved occurrence turns back into that move (R3 WR-01): it needs only the moved
    start in the future (409 `occurrence_past` otherwise), and no other occurrence starting then
    (422 `invalid_occurrence_move`, reason `collision`). Any other skip or move is deleted, so
    the occurrence is back at the series' time: that needs both its current start and its
    original start in the future (409 `occurrence_past`, R1 WR-03)."""
    require_lead(actor)
    meeting = await _visible_meeting(db, actor, meeting_id)
    at = _at(now)
    day = _occurrence_date(date_raw)
    if day is None or not recurrence.is_original_date(rule_of(meeting), day):
        raise _unknown_occurrence()
    row = await _exception_row(db, meeting.id, day)
    if row is None:
        raise NotFoundError("not_found", "This occurrence has no skip or move to undo.")
    day, occ, exceptions = await _current_occurrence(db, meeting, date_raw, at)
    actor_id = _actor_id(actor)
    if row.action == "skip" and row.start_local is not None:
        # R3 WR-01: back to the move the skip replaced, at the moved time (`occ.start`).
        if _collides(meeting, exceptions, day, occ.start):
            raise _invalid_move(
                "Another occurrence of this meeting starts at that time.", MOVE_COLLISION
            )
        row.action = "move"
        if actor_id is not None:
            row.created_by = actor_id
        row.created_at = at
        _record(
            db,
            meeting=meeting,
            actor_id=actor_id,
            kind="restore",
            day=day,
            payload={"from_start": _iso(occ.start), "to_start": _iso(occ.start), "was": "skip"},
            at=at,
        )
        await db.flush()
        return await get_occurrence(db, actor=actor, meeting_id=meeting.id, date_raw=date_raw)
    if occ.original_start <= at:
        # R1 WR-03: a restore puts the occurrence back at its original start; once that has
        # passed it would be a "held" call that never took place (a move there is refused too).
        raise ConflictError(
            "occurrence_past",
            "The original time of this occurrence has passed, so it can't be restored.",
        )
    if _collides(meeting, exceptions, day, occ.original_start):
        # R4 WR-01: another occurrence was moved onto the original slot since; a restore must
        # not put two calls at one start (the PUT move-back refuses the same case).
        raise _invalid_move(
            "Another occurrence of this meeting starts at that time.", MOVE_COLLISION
        )
    was = row.action
    await db.delete(row)
    _record(
        db,
        meeting=meeting,
        actor_id=actor_id,
        kind="restore",
        day=day,
        payload={
            "from_start": _iso(occ.start),
            "to_start": _iso(occ.original_start),
            "was": was,
        },
        at=at,
    )
    await db.flush()
    return await get_occurrence(db, actor=actor, meeting_id=meeting.id, date_raw=date_raw)


# ── Edit the series (D-10, D-11, D-12, A17) ──────────────────────────────────

# The fields an edit may change, in the D-10 order (the `edit` row's payload order).
EDITABLE = (
    "title",
    "kind",
    "tz",
    "start_local",
    "duration_min",
    "recurrence",
    "until_date",
    "audience",
    "attendee_ids",
    "call_url",
    "agenda_md",
    "doc_path",
)


@dataclass(frozen=True)
class EditResult:
    """An edit's answer: the series after it and how many stored RSVPs and exceptions of
    occurrences not over yet this edit newly orphaned (their dates were series dates before and
    are not after, D-12; R1 IN-02)."""

    series: SeriesView
    orphaned_rsvps: int
    orphaned_exceptions: int


def _check_meeting_revision(meeting: Meeting, revision: object) -> None:
    if revision is None:
        raise UnprocessableError("revision_required", "Send the revision you loaded.")
    if type(revision) is not int:  # R1 WR-07: `true`, `1.0` and `"1"` are no revision
        raise UnprocessableError(
            "invalid_input", "revision is a whole number.", extra={"field": "revision"}
        )
    if revision != meeting.revision:
        raise ConflictError(
            "stale_meeting",
            "Someone else changed this meeting. Reload it and try again.",
            extra={"revision": meeting.revision},
        )


async def _listed_ids(db: AsyncSession, meeting_id: int) -> tuple[int, ...]:
    rows = await db.execute(
        select(MeetingAttendee.user_id).where(MeetingAttendee.meeting_id == meeting_id)
    )
    return tuple(sorted(rows.scalars()))


async def _stored_fields(db: AsyncSession, meeting: Meeting) -> _Fields:
    return _Fields(
        title=meeting.title,
        kind=meeting.kind,
        tz=meeting.tz,
        start_local=meeting.start_local,
        duration_min=meeting.duration_min,
        recurrence=meeting.recurrence,
        until_date=meeting.until_date,
        audience=meeting.audience,
        attendee_ids=await _listed_ids(db, meeting.id),
        call_url=meeting.call_url,
        agenda_md=meeting.agenda_md,
        doc_path=meeting.doc_path,
    )


def _payload_value(value: object) -> object:
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, tuple):
        return list(value)
    return value


async def _orphaned(
    db: AsyncSession,
    model: type[MeetingRsvp] | type[MeetingException],
    meeting_id: int,
    old: recurrence.SeriesRule,
    new: recurrence.SeriesRule,
    *,
    exceptions: Sequence[recurrence.ExceptionRule],
    at: datetime,
) -> int:
    """The stored rows of `model` whose date the old rule has and the new one does not, for
    occurrences that were not over yet (R1 IN-02): an answer or a skip of a call long past is
    history, not something the edit takes away. Whether a date is over is read under the old
    rule with its exceptions (a moved occurrence by its moved end)."""
    days = (
        await db.execute(select(model.occurrence_date).where(model.meeting_id == meeting_id))
    ).scalars()
    count = 0
    for d in days:
        if not recurrence.is_original_date(old, d) or recurrence.is_original_date(new, d):
            continue
        occ = recurrence.occurrence_on(old, exceptions, d)
        if occ is not None and occ.end > at:
            count += 1
    return count


async def update_meeting(
    db: AsyncSession,
    *,
    actor: Actor,
    meeting_id: int,
    changes: Mapping[str, Any],
    now: datetime | None = None,
) -> EditResult:
    """Edit the whole series (lead only, D-08, D-12) with the loaded `revision` (422
    `revision_required`, 409 `stale_meeting` with the current `revision`). `changes` holds only
    the keys the client sent (`model_dump(exclude_unset=True)`), so a left-out field is kept and
    an explicit null clears it. A change bumps the revision once, records `updated_by` and one
    `edit` row with each changed field as `[before, after]`; an edit that changes nothing writes
    nothing. Re-keyed RSVPs and exceptions are kept, inactive, and counted (D-12, A17). Any
    other key is 422 `invalid_input`, checked right after the role (R1 WR-04)."""
    require_lead(actor)
    _only_keys(changes, (*EDITABLE, "revision"))
    meeting = await _visible_meeting(db, actor, meeting_id)
    _not_cancelled(meeting)
    _check_meeting_revision(meeting, changes.get("revision"))
    data = {k: v for k, v in changes.items() if k in EDITABLE}
    before = await _stored_fields(db, meeting)
    after = await _validate_fields(db, actor=actor, data=data, current=before)
    diff = {
        name: [_payload_value(getattr(before, name)), _payload_value(getattr(after, name))]
        for name in EDITABLE
        if getattr(before, name) != getattr(after, name)
    }
    if not diff:
        return EditResult(
            series=await series_view(db, actor=actor, meeting=meeting, now=now),
            orphaned_rsvps=0,
            orphaned_exceptions=0,
        )

    at = _at(now)
    actor_id = _actor_id(actor)
    old_rule = rule_of(meeting)
    for name in EDITABLE:
        if name != "attendee_ids":
            setattr(meeting, name, getattr(after, name))
    meeting.revision += 1
    meeting.updated_at = at
    meeting.updated_by = actor_id
    if "attendee_ids" in diff:
        for row in (
            await db.execute(
                select(MeetingAttendee).where(MeetingAttendee.meeting_id == meeting.id)
            )
        ).scalars():
            await db.delete(row)
        await db.flush()
        db.add_all(
            MeetingAttendee(meeting_id=meeting.id, user_id=uid) for uid in after.attendee_ids
        )
    new_rule = rule_of(meeting)
    rsvps = exceptions = 0
    if new_rule != old_rule:
        stored = (await _exceptions(db, [meeting.id]))[meeting.id]
        rsvps = await _orphaned(
            db, MeetingRsvp, meeting.id, old_rule, new_rule, exceptions=stored, at=at
        )
        exceptions = await _orphaned(
            db, MeetingException, meeting.id, old_rule, new_rule, exceptions=stored, at=at
        )
    _record(
        db,
        meeting=meeting,
        actor_id=actor_id,
        kind="edit",
        day=None,
        payload={"fields": diff},
        at=at,
    )
    await db.flush()
    return EditResult(
        series=await series_view(db, actor=actor, meeting=meeting, now=now),
        orphaned_rsvps=rsvps,
        orphaned_exceptions=exceptions,
    )


# ── Cancel the series (D-10, D-35) ───────────────────────────────────────────


async def cancel_meeting(
    db: AsyncSession, *, actor: Actor, meeting_id: int, now: datetime | None = None
) -> SeriesView:
    """Cancel the whole series (lead only, D-08): soft, so the series, its RSVPs, exceptions
    and notes are kept for history and the feed's cancellation. Sets `cancelled_at` /
    `cancelled_by`, bumps the revision once and records one `cancel` row. No revision is
    needed; a cancelled series is 409 `meeting_cancelled` (to every later write but a
    restore). Answers the series (no next occurrences any more)."""
    require_lead(actor)
    meeting = await _visible_meeting(db, actor, meeting_id)
    _not_cancelled(meeting)
    at = _at(now)
    actor_id = _actor_id(actor)
    meeting.cancelled_at = at
    meeting.cancelled_by = actor_id
    meeting.revision += 1
    meeting.updated_at = at
    meeting.updated_by = actor_id
    _record(
        db,
        meeting=meeting,
        actor_id=actor_id,
        kind="cancel",
        day=None,
        payload={"cancelled_at": _iso(at)},
        at=at,
    )
    await db.flush()
    return await series_view(db, actor=actor, meeting=meeting, now=now)


# ── RSVP (D-18, A6) ──────────────────────────────────────────────────────────
#
# The caller answers for themselves only (the row's `user_id` is always the actor's id; the body
# names nobody). Order of checks (RESEARCH Pattern 3): visibility (404, like an unknown id) → a
# cancelled series (409 `meeting_cancelled`) → an attendee (409 `not_an_attendee`, a lead who
# sees the meeting but is not invited) → the occurrence (422 `unknown_occurrence`: a malformed
# date, a date the series does not have, or a skipped one) → not over (409 `occurrence_past`
# once `end <= now`; an occurrence in progress may still be answered) → the body (422
# `invalid_rsvp`) → upsert plus, when the answer changed, one `rsvp` change row in the same flush.
# A reason-only edit or the same answer again writes no change row. Counts only: no per-person
# attendance history, statistics or streaks.

RSVP_RESPONSES = RESPONSES
REASON_MAX = 300


class _Keep:
    """The `reason` of an answer sent without the key (R1 WR-01): the stored reason stays."""

    def __repr__(self) -> str:
        return "KEEP_REASON"


KEEP_REASON: Any = _Keep()


def _invalid_rsvp(detail: str) -> UnprocessableError:
    return UnprocessableError("invalid_rsvp", detail)


async def _is_attendee(db: AsyncSession, meeting: Meeting, actor: Actor) -> bool:
    """Whether the actor is in the meeting's audience now (D-33): every active non-system user
    for `team`, the listed people for `selected`. The CLI is never an attendee."""
    if isinstance(actor, SystemActor) or not actor.is_active or actor.is_system:
        return False
    if meeting.audience == "team":
        return True
    listed = await db.execute(
        select(MeetingAttendee.user_id).where(
            MeetingAttendee.meeting_id == meeting.id, MeetingAttendee.user_id == actor.id
        )
    )
    return listed.scalar_one_or_none() is not None


async def _answerable(
    db: AsyncSession, actor: Actor, meeting_id: int, date_raw: str, at: datetime
) -> tuple[Meeting, date, int]:
    """The meeting, the occurrence key and the actor's id of an RSVP write, in the Pattern 3
    order (module section comment)."""
    meeting = await _visible_meeting(db, actor, meeting_id)
    _not_cancelled(meeting)
    if not await _is_attendee(db, meeting, actor):
        raise ConflictError("not_an_attendee", "You are not invited to this meeting.")
    assert not isinstance(actor, SystemActor)  # _is_attendee refused it
    day = _occurrence_date(date_raw)
    if day is None:
        raise _unknown_occurrence()
    exceptions = (await _exceptions(db, [meeting.id]))[meeting.id]
    occ = recurrence.occurrence_on(rule_of(meeting), exceptions, day)
    if occ is None or occ.status == "skipped":
        raise _unknown_occurrence()
    if occ.end <= at:
        raise ConflictError(
            "occurrence_past", "This occurrence is over, so it can no longer be answered."
        )
    return meeting, day, actor.id


async def _rsvp_row(
    db: AsyncSession, meeting_id: int, day: date, user_id: int
) -> MeetingRsvp | None:
    return (
        await db.execute(
            select(MeetingRsvp).where(
                MeetingRsvp.meeting_id == meeting_id,
                MeetingRsvp.occurrence_date == day,
                MeetingRsvp.user_id == user_id,
            )
        )
    ).scalar_one_or_none()


def _reason(raw: object) -> str | None:
    if raw is None:
        return None
    if not isinstance(raw, str):
        raise _invalid_rsvp("The reason must be text.")
    text = raw.strip()
    if not text:
        return None
    if len(text) > REASON_MAX:
        raise _invalid_rsvp(f"Keep the reason under {REASON_MAX + 1} characters.")
    return text


async def set_rsvp(
    db: AsyncSession,
    *,
    actor: Actor,
    meeting_id: int,
    date_raw: str,
    response: object,
    reason: object = KEEP_REASON,
    now: datetime | None = None,
) -> OccurrenceDetailView:
    """The actor's own answer (`going` | `maybe` | `cant`, with an optional reason of at most
    300 characters, trimmed, blank = none) for one occurrence keyed by its original date
    (D-18). `reason` left out (`KEEP_REASON`) keeps the stored reason, so re-sending an answer
    from a list row never wipes it; an explicit null or blank clears it (R1 WR-01). Answers the
    occurrence with `my_rsvp`, `my_reason` and the counts."""
    at = _at(now)
    meeting, day, me = await _answerable(db, actor, meeting_id, date_raw, at)
    if not isinstance(response, str) or response not in RSVP_RESPONSES:
        raise _invalid_rsvp("Answer going, maybe or cant.")
    row = await _rsvp_row(db, meeting.id, day, me)
    stored = row.reason if row is not None else None
    text = stored if reason is KEEP_REASON else _reason(reason)
    old = row.response if row is not None else None
    if row is None:
        db.add(
            MeetingRsvp(
                meeting_id=meeting.id,
                occurrence_date=day,
                user_id=me,
                response=response,
                reason=text,
                updated_at=at,
            )
        )
    elif row.response != response or row.reason != text:
        row.response, row.reason, row.updated_at = response, text, at
    if old != response:
        _record(
            db,
            meeting=meeting,
            actor_id=me,
            kind="rsvp",
            day=day,
            payload={"user_id": me, "from": old, "to": response},
            at=at,
        )
    await db.flush()
    return await get_occurrence(db, actor=actor, meeting_id=meeting.id, date_raw=day.isoformat())


async def clear_rsvp(
    db: AsyncSession,
    *,
    actor: Actor,
    meeting_id: int,
    date_raw: str,
    now: datetime | None = None,
) -> OccurrenceDetailView:
    """Clear the actor's own answer for one occurrence (the same checks as `set_rsvp`, without
    a body). One `rsvp` change row `{from: <old>, to: null}` only when there was an answer."""
    at = _at(now)
    meeting, day, me = await _answerable(db, actor, meeting_id, date_raw, at)
    row = await _rsvp_row(db, meeting.id, day, me)
    if row is not None:
        old = row.response
        await db.delete(row)
        _record(
            db,
            meeting=meeting,
            actor_id=me,
            kind="rsvp",
            day=day,
            payload={"user_id": me, "from": old, "to": None},
            at=at,
        )
        await db.flush()
    return await get_occurrence(db, actor=actor, meeting_id=meeting.id, date_raw=day.isoformat())


# ── The per-user reminder switches (D-23, U41) ───────────────────────────────
#
# Own only: the caller reads and writes their own switches (no user id in a path or body). The
# notify job (07-12) and Telegram (07-13) read the same three columns. Change notices are not
# switchable, so there is no switch for them.

# Each switch as the API names it, and its `users` column.
PREF_COLUMNS = {
    "remind_24h": "meeting_remind_24h",
    "remind_15m": "meeting_remind_15m",
    "quiet_bypass": "meeting_15m_quiet_bypass",
}


@dataclass(frozen=True)
class MeetingPrefsView:
    remind_24h: bool
    remind_15m: bool
    quiet_bypass: bool
    quiet_hours: str | None  # the Telegram quiet window (`22-09`), None when quiet hours are off


def get_prefs(actor: User) -> MeetingPrefsView:
    """The actor's reminder switches and the team's quiet window (U41: the Settings copy never
    hard-codes it). `TELEGRAM_QUIET_HOURS` blank means quiet hours off (None)."""
    return MeetingPrefsView(
        remind_24h=bool(actor.meeting_remind_24h),
        remind_15m=bool(actor.meeting_remind_15m),
        quiet_bypass=bool(actor.meeting_15m_quiet_bypass),
        quiet_hours=settings.TELEGRAM_QUIET_HOURS.strip() or None,
    )


async def set_prefs(
    db: AsyncSession, *, actor: Actor, changes: Mapping[str, object]
) -> MeetingPrefsView:
    """Save the switches named in `changes` (the others are kept). No switch named, an unknown
    key or a value that is not a boolean is 422 `invalid_input`; the CLI has no switches."""
    if isinstance(actor, SystemActor):
        raise UnprocessableError("invalid_input", "The CLI has no meeting reminders.")
    unknown = sorted(k for k in changes if k not in PREF_COLUMNS)
    if unknown:
        raise UnprocessableError("invalid_input", f"Unknown switch: {', '.join(unknown)}.")
    if not changes:
        raise UnprocessableError("invalid_input", "Name at least one switch to change.")
    for key, value in changes.items():
        if not isinstance(value, bool):
            raise UnprocessableError("invalid_input", f"{key} must be true or false.")
    for key, value in changes.items():
        setattr(actor, PREF_COLUMNS[key], value)
    await db.flush()
    return get_prefs(actor)


# ── Notes (D-19, A2, A3, A20) ────────────────────────────────────────────────
#
# A lead makes one Docs page per occurrence from `meetings/template`, linked both ways: the
# page's first line links to the occurrence, and `meeting_occurrence_notes` gives the occurrence
# its `notes_path`. Order of checks (RESEARCH Pattern 3): `require_lead(actor)` → load (404) → a
# cancelled series (409 `meeting_cancelled`, D-35, R1 WR-06) → the occurrence (422
# `unknown_occurrence`) → the occurrence's link (idempotent: answered as is) → the path → a
# page already at that path is
# linked, never written → else the template (409 `notes_template_missing`) → the page, the link
# and one `notes` change row in the same flush. Pages are written only through `docs_service`
# (version 1, attributed to the lead); nothing notifies (D-11, D-20).

TEMPLATE_PATH = "meetings/template"
NOTES_ROOT = "meetings"
# The kind as it appears in a notes path: the Docs path rule has no underscore (A2).
KIND_SLUG = {"one_on_one": "one-on-one"}
_SLUG_JUNK = re.compile(r"[^a-z0-9]+")


@dataclass(frozen=True)
class NotesView:
    notes_path: str
    created: bool


def _slug(raw: str) -> str:
    """A username as a path part: lowercased, every run of characters outside a-z0-9 one `-`,
    `-` trimmed (A2)."""
    return _SLUG_JUNK.sub("-", raw.lower()).strip("-")


def _cut(path: str, limit: int) -> str:
    return path[:limit].rstrip("-")


def notes_path_for(
    meeting: Meeting,
    occurrence_date: date,
    attendee_usernames: Iterable[str],
    taken: set[str],
) -> str:
    """The notes path of one occurrence (A2): `meetings/<YYYY-MM-DD>-<kind slug>`; a 1:1 adds
    its attendees' usernames except the organizer's (sorted case-insensitively, each `_slug`ged,
    empty parts dropped, joined by `-`). A path in `taken` (linked to another occurrence) gets
    `-<meeting id>`, then `-<meeting id>-2` and so on while that is taken too. At most
    `PATH_MAX` characters, never ending in `-`; always a valid team path
    (`docs_service.check_team_path`)."""
    from . import docs_service  # here, not at the top: no service imports (module docstring)

    limit = doc_outline.PATH_MAX
    parts = [occurrence_date.isoformat(), KIND_SLUG.get(meeting.kind, meeting.kind)]
    if meeting.kind == "one_on_one":
        names = sorted(attendee_usernames, key=lambda n: (n.casefold(), n))
        parts.extend(s for s in (_slug(n) for n in names) if s)
    base = _cut(f"{NOTES_ROOT}/{'-'.join(parts)}", limit)
    path, n = base, 1
    # R1 IN-03: the suffixed path may itself be taken (a 1:1 with someone whose name slugs to
    # `olya-7`), so try `-<id>`, `-<id>-2`, ... until one is free.
    while path in taken:
        suffix = f"-{meeting.id}" if n == 1 else f"-{meeting.id}-{n}"
        path = _cut(base, limit - len(suffix)) + suffix
        n += 1
    docs_service.check_team_path(path)
    return path


async def _note_row(db: AsyncSession, meeting_id: int, day: date) -> MeetingOccurrenceNote | None:
    return (
        await db.execute(
            select(MeetingOccurrenceNote).where(
                MeetingOccurrenceNote.meeting_id == meeting_id,
                MeetingOccurrenceNote.occurrence_date == day,
            )
        )
    ).scalar_one_or_none()


async def _notes_usernames(db: AsyncSession, meeting: Meeting) -> list[str]:
    """The usernames a 1:1's notes path names: its listed people except the organizer."""
    rows = await db.execute(
        select(User.username)
        .join(MeetingAttendee, MeetingAttendee.user_id == User.id)
        .where(
            MeetingAttendee.meeting_id == meeting.id,
            User.id != meeting.organizer_id,
            User.is_system.is_(False),
        )
    )
    return list(rows.scalars())


async def _taken_paths(db: AsyncSession, day: date) -> set[str]:
    """Every notes path already linked to an occurrence of that local date (they all start with
    `meetings/<date>-`)."""
    prefix = f"{NOTES_ROOT}/{day.isoformat()}-"
    rows = await db.execute(
        select(MeetingOccurrenceNote.doc_path).where(
            MeetingOccurrenceNote.doc_path.startswith(prefix, autoescape=True)
        )
    )
    return set(rows.scalars())


def _link_text(text: str) -> str:
    """Text safe inside a Markdown link label."""
    return re.sub(r"([\\\[\]])", r"\\\1", text)


def notes_body(meeting: Meeting, day: date, template_md: str) -> str:
    """The first version of a notes page: a link back to the occurrence, a blank line, then the
    template with its first `# ` heading replaced by `# {title} · {date}` (prepended when the
    template has none)."""
    stamp = day.isoformat()
    backlink = (
        f"[{_link_text(meeting.title)} on {stamp} in the tracker]"
        f"(/meetings?occ={meeting.id}:{stamp})"
    )
    heading = f"# {meeting.title} · {stamp}"
    lines = template_md.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("# "):
            lines[i] = heading
            body = "\n".join(lines)
            break
    else:
        body = heading + ("\n\n" + template_md if template_md.strip() else "")
    if not body.endswith("\n"):
        body += "\n"
    return f"{backlink}\n\n{body}"


async def create_notes(
    db: AsyncSession,
    *,
    actor: Actor,
    meeting_id: int,
    date_raw: str,
    now: datetime | None = None,
) -> NotesView:
    """The notes page of one occurrence keyed by its original date (lead only, D-19): made from
    `meetings/template` (`created: true`) or, when the occurrence already has notes or a page
    already sits at its path, only linked (`created: false`, the page untouched). A 1:1's notes
    are `lead` visibility, so their path is null for everyone else on every read (A3, A20)."""
    require_lead(actor)
    if isinstance(actor, SystemActor):
        # A notes link names the lead who made it (`created_by`); the CLI has no user row.
        raise UnprocessableError("invalid_input", "The CLI can't create meeting notes.")
    at = _at(now)
    meeting = await _visible_meeting(db, actor, meeting_id)
    _not_cancelled(meeting)  # D-35: every write on a cancelled series but a restore (R1 WR-06)
    day = _occurrence_date(date_raw)
    if day is None:
        raise _unknown_occurrence()
    exceptions = (await _exceptions(db, [meeting.id]))[meeting.id]
    if recurrence.occurrence_on(rule_of(meeting), exceptions, day) is None:
        raise _unknown_occurrence()
    linked = await _note_row(db, meeting.id, day)
    if linked is not None:
        return NotesView(notes_path=linked.doc_path, created=False)

    from . import docs_service  # here, not at the top: no service imports (module docstring)

    usernames = await _notes_usernames(db, meeting) if meeting.kind == "one_on_one" else []
    path = notes_path_for(meeting, day, usernames, await _taken_paths(db, day))
    existing = (await db.execute(select(DocPage.id).where(DocPage.path == path))).first()
    created = existing is None
    if created:
        try:
            template = await docs_service.get_page(db, actor=actor, path=TEMPLATE_PATH)
        except NotFoundError:
            raise ConflictError(
                "notes_template_missing",
                f"The Docs page {TEMPLATE_PATH} does not exist yet. Create it first.",
            ) from None
        await docs_service.create_page(
            db,
            actor=actor,
            path=path,
            title=f"{meeting.title} · {day.isoformat()}"[: docs_service.TITLE_MAX],
            body_md=notes_body(meeting, day, template.body_md),
            visibility="lead" if meeting.kind == "one_on_one" else "team",
        )
    db.add(
        MeetingOccurrenceNote(
            meeting_id=meeting.id,
            occurrence_date=day,
            doc_path=path,
            created_by=actor.id,
            created_at=at,
        )
    )
    _record(
        db,
        meeting=meeting,
        actor_id=actor.id,
        kind="notes",
        day=day,
        payload={"doc_path": path, "created": created},
        at=at,
    )
    await db.flush()
    return NotesView(notes_path=path, created=created)


# ── The «Созвоны» page and the notes template (D-31, A15, A21) ───────────────
#
# The production Docs page `meetings` (the hand-kept schedule) gains one Russian note pointing at
# `/meetings`, and `meetings/template` is created when missing so Create notes works after the
# deploy. Both through `docs_service` (attributed to the lead), both idempotent. The CLI command
# `meetings-doc-note --as <lead>` and the dev `seed` call `ensure_docs_pages`.

SCHEDULE_PATH = "meetings"
SCHEDULE_TITLE = "Созвоны"
DOCS_NOTE = (
    "Расписание созвонов теперь в трекере: [/meetings](/meetings) — время показывается в вашем "
    "часовом поясе."
)
TEMPLATE_TITLE = "Шаблон заметок созвона"
TEMPLATE_BODY = "# Встреча\n\n## Повестка\n\n-\n\n## Решения\n\n-\n\n## Задачи\n\n-\n"
SCHEDULE_MISSING = (
    f"The Docs page '{SCHEDULE_PATH}' does not exist. Create it first, then run this again."
)


@dataclass(frozen=True)
class DocsSetupResult:
    note_added: bool
    template_created: bool
    schedule_created: bool = False
    schedule_version: int = 0  # the `meetings` page's current version afterwards


async def ensure_docs_pages(
    db: AsyncSession, *, actor: Actor, create_schedule_page: bool = False
) -> DocsSetupResult:
    """Put the D-31 note at the top of the Docs page `meetings` (a new version, unless its body
    already holds the note) and create `meetings/template` when no page has that path. A missing
    `meetings` page is 404 `not_found` with `SCHEDULE_MISSING` and nothing is written, unless
    `create_schedule_page` (the dev seed), which creates it with `# Созвоны` and the note. Lead
    only. Only flushes."""
    require_lead(actor)
    from . import docs_service  # here, not at the top: no service imports (module docstring)

    schedule_created = note_added = False
    try:
        schedule = await docs_service.get_page(db, actor=actor, path=SCHEDULE_PATH)
    except NotFoundError:
        if not create_schedule_page:
            raise NotFoundError("not_found", SCHEDULE_MISSING) from None
        page = await docs_service.create_page(
            db,
            actor=actor,
            path=SCHEDULE_PATH,
            title=SCHEDULE_TITLE,
            body_md=f"# {SCHEDULE_TITLE}\n\n{DOCS_NOTE}\n",
        )
        schedule_created = note_added = True
    else:
        page = schedule.page
        if DOCS_NOTE not in schedule.body_md:
            await docs_service.save_page(
                db,
                actor=actor,
                page_id=page.id,
                revision=page.revision,
                body_md=f"{DOCS_NOTE}\n\n{schedule.body_md}",
            )
            note_added = True
    template_taken = (
        await db.execute(select(DocPage.id).where(DocPage.path == TEMPLATE_PATH))
    ).first()
    if template_taken is None:
        await docs_service.create_page(
            db, actor=actor, path=TEMPLATE_PATH, title=TEMPLATE_TITLE, body_md=TEMPLATE_BODY
        )
    await db.flush()
    return DocsSetupResult(
        note_added=note_added,
        template_created=template_taken is None,
        schedule_created=schedule_created,
        schedule_version=page.current_version,
    )
