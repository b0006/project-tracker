"""The calendar subscription (Phase 7, CAL-06; D-26, D-27, A12, A13).

`router` (tag `meetings`): the signed-in caller's own feed. `POST /calendar/feed` creates or
regenerates it and answers the URL once; `GET /calendar/feed` says whether it is active (never
the URL); `DELETE /calendar/feed` revokes it.

`public_router` (no tag, hidden from OpenAPI like the webhook and csp-report): `GET` and `HEAD
/calendar/{token}.ics`, fetched by calendar apps with no session, the token in the path. Every
failure (malformed, unknown, revoked, regenerated, a deactivated or system owner) is the same
empty 404, so the route is no oracle. It is rate-limited per client address
(`CALENDAR_FEED_RATE_LIMIT`) and per token (`CALENDAR_FEED_TOKEN_RATE_LIMIT`); over either is 429
`rate_limited`.

⚠ The token is a secret in a URL (A12). Nothing here logs the path or the token. The limits are
`shared_limit`s with fixed scopes: slowapi's default scope is the request path, which would put
the raw token into its storage keys and into its "ratelimit … exceeded at endpoint" warning; the
per-token key is `calfeed:` plus 16 hex of the token's sha256, never the token. uvicorn's access
log drops `/api/v1/calendar/` lines (`main._DropTokenPaths`) and nginx has an `access_log off`
location for the prefix. Do not add logging that prints request paths here.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import settings
from ...core.db import get_db
from ...core.deps import get_current_user
from ...core.security import hash_secret
from ...models import User
from ...schemas.meeting import CalendarFeedCreated, CalendarFeedStatus
from ...services import calendar_feed_service
from .auth import limiter

router = APIRouter()
public_router = APIRouter()

FEED_SCOPE = "calendar-feed"
FEED_TOKEN_SCOPE = "calendar-feed-token"
ICS_MEDIA_TYPE = "text/calendar; charset=utf-8"
# Every feed answer, the 404 and the 429 included (R1 IN-03): a later "cache everything" edge
# rule must never keep a revoked token's 404 or a rate-limit answer per URL.
NO_STORE = {"Cache-Control": "private, no-store"}
FEED_PATH_PREFIX = "/api/v1/calendar/"


@router.post("/calendar/feed", status_code=201, response_model=CalendarFeedCreated)
async def create_calendar_feed(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CalendarFeedCreated:
    """Create your calendar subscription, or regenerate it (the old URL stops working at once).
    The URL is shown only in this answer: the tracker keeps only a hash of its secret."""
    raw, row = await calendar_feed_service.create_feed(db, actor=current_user)
    url, webcal = calendar_feed_service.feed_urls(raw)
    created_at = row.created_at
    await db.commit()
    return CalendarFeedCreated(url=url, webcal_url=webcal, created_at=created_at)


@router.get("/calendar/feed", response_model=CalendarFeedStatus)
async def get_calendar_feed(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CalendarFeedStatus:
    """Whether you have a calendar subscription, since when and when it was last fetched."""
    status = await calendar_feed_service.feed_status(db, actor=current_user)
    await db.commit()
    return CalendarFeedStatus(
        active=status.active,
        created_at=status.created_at,
        last_fetched_at=status.last_fetched_at,
    )


@router.delete("/calendar/feed", status_code=204)
async def delete_calendar_feed(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Revoke your calendar subscription: its URL answers 404 from now on."""
    await calendar_feed_service.revoke_feed(db, actor=current_user)
    await db.commit()
    return Response(status_code=204)


def _feed_token_key(request: Request) -> str:
    """The per-token limit key: a prefix of the token's sha256, never the raw token (A12)."""
    return "calfeed:" + hash_secret(request.path_params.get("token", ""))[:16]


# Order matters (WR-30): slowapi checks the bottom limit first and counts every limit it checked
# before a failure. The per-token limit sits closest to the function, so a token over its own
# budget is refused before it takes a slot from its address's budget.
@public_router.api_route("/calendar/{token}.ics", methods=["GET", "HEAD"], include_in_schema=False)
@limiter.shared_limit(lambda: settings.CALENDAR_FEED_RATE_LIMIT, scope=FEED_SCOPE)
@limiter.shared_limit(
    lambda: settings.CALENDAR_FEED_TOKEN_RATE_LIMIT,
    scope=FEED_TOKEN_SCOPE,
    key_func=_feed_token_key,
)
async def calendar_feed_ics(
    request: Request, token: str, db: AsyncSession = Depends(get_db)
) -> Response:
    data = await calendar_feed_service.load_feed(db, raw_token=token)
    # The hourly `last_fetched_at` touch; it also ends BEGIN IMMEDIATE before the render
    # (Pitfall 9).
    await db.commit()
    if data is None:
        # The same empty 404 for every failure (no oracle).
        return Response(status_code=404, headers=NO_STORE)
    return Response(
        calendar_feed_service.render_feed(data), media_type=ICS_MEDIA_TYPE, headers=NO_STORE
    )
