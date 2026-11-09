"""Public meta reads (Phase 7, D-05, A14): the time zones the server accepts."""

from __future__ import annotations

from pydantic import BaseModel


class TimezoneOption(BaseModel):
    """One accepted IANA name and its UTC offset in minutes at the time of the request."""

    name: str
    utc_offset_minutes: int


class TimezoneListResponse(BaseModel):
    """The zones the server accepts (`core.timezones.zone_names()`, sorted) and the team zone.

    The offsets are advisory, computed at the time of the request: the browser computes its own
    with `Intl` and uses these only as a fallback, so a cached copy across a DST change is
    harmless."""

    team_timezone: str
    zones: list[TimezoneOption]
