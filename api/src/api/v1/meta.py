"""/api/v1/meta: public reads that need no session (Phase 7, D-05, A14).

`GET /meta/timezones` is read by the `/group12` registration page before sign-in, so it has no
auth dependency and no DB dependency (like `GET /health`): the names are static, from the pinned
`tzdata` wheel, and nothing in the body is user-specific, so browsers and the edge may cache it
for a day (T-07-04).

The handler name drives the generated hook (`useListTimezonesQuery`).
"""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Response

from ...core import timezones
from ...core.config import settings
from ...schemas.meta import TimezoneListResponse, TimezoneOption

router = APIRouter()

CACHE_CONTROL = "public, max-age=86400"


@router.get("/timezones", response_model=TimezoneListResponse)
async def list_timezones(response: Response) -> TimezoneListResponse:
    """Every zone the server accepts, sorted, with its UTC offset now, and the team zone.
    Public: the registration page lists the zones before sign-in (A14)."""
    now = datetime.now(UTC)
    zones = []
    # Every name here is in `timezones.ACCEPTED` (the wheel's names), and `PYTHONTZPATH=""` in
    # the image (and the tests) leaves `zoneinfo` no source but the pinned `tzdata` wheel.
    for name in timezones.zone_names():
        offset = now.astimezone(ZoneInfo(name)).utcoffset()
        minutes = int(offset.total_seconds() // 60) if offset is not None else 0
        zones.append(TimezoneOption(name=name, utc_offset_minutes=minutes))
    response.headers["Cache-Control"] = CACHE_CONTROL
    return TimezoneListResponse(team_timezone=settings.TEAM_TZ, zones=zones)
