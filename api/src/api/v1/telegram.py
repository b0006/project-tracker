"""/api/v1/telegram — the caller's own Telegram link (Phase 6, TG-01; D-02, D-16, D-24..D-26)
and the lead's team chat binding (TG-03; D-17, D-19).

The API never calls Telegram (D-16): only the worker talks to the Bot API. `POST /telegram/link`
builds the one-time deep link from the bot username the worker cached, and answers 503
`telegram_unavailable` when Telegram is off or that name is not cached yet. The URL holds a raw
single-use token: it is returned once in the response and is never logged or stored (the table
keeps its sha256). No response carries a Telegram chat or topic id.

The team-chat routes are lead only; `telegram_service` checks `require_lead` first, before the
Telegram-enabled check and before any lookup, so a member gets 403 `forbidden` on every one of
them whatever the server's configuration.

Every handler uses `get_current_user` (the forced-change gate) and commits after the service,
which only flushes. The handler names drive the generated hook names (`useGetTelegramMeQuery`,
`useCreateTelegramLinkMutation`, …); the service module is imported whole so a handler name
never shadows a service function.
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...models import User
from ...schemas.telegram import (
    QuietHours,
    TeamChatResponse,
    TeamChatTokenResponse,
    TelegramLinkResponse,
    TelegramMeResponse,
    TelegramNotifyRequest,
)
from ...services import telegram_service

router = APIRouter()


def me_to_response(view: telegram_service.TelegramMeView) -> TelegramMeResponse:
    quiet = view.quiet_hours
    return TelegramMeResponse(
        enabled=view.enabled,
        bot_username=view.bot_username,
        linked=view.linked,
        telegram_username=view.telegram_username,
        linked_at=view.linked_at,
        notify=view.notify,
        handle_mismatch=view.handle_mismatch,
        telegram_handle=view.telegram_handle,
        quiet_hours=None
        if quiet is None
        else QuietHours(start=quiet.start, end=quiet.end, tz=quiet.tz, label=quiet.label),
    )


@router.get("/me", response_model=TelegramMeResponse)
async def get_telegram_me(
    me: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TelegramMeResponse:
    """The caller's own Telegram state: whether Telegram is on, the bot's name, whether the
    caller is linked (and as whom, since when), the DM switch, the handle-mismatch hint and the
    quiet hours. Never a chat id."""
    view = await telegram_service.me(db, actor=me)
    await db.commit()  # the worker-state row may have been created
    return me_to_response(view)


@router.post("/link", response_model=TelegramLinkResponse)
async def create_telegram_link(
    me: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TelegramLinkResponse:
    """A one-time `https://t.me/<bot>?start=<token>` link, valid 30 minutes; issuing again
    supersedes the older unused one. 503 `telegram_unavailable` when Telegram is off or not
    ready; 429 `rate_limited` after 10 links in an hour."""
    url, expires_at = await telegram_service.create_user_link(db, actor=me, now=datetime.now(UTC))
    await db.commit()
    return TelegramLinkResponse(url=url, expires_at=expires_at)


@router.delete("/link", status_code=204)
async def delete_telegram_link(
    me: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Disconnect the caller's Telegram (idempotent). An unused Connect link dies too; the
    profile Telegram handle is kept."""
    await telegram_service.disconnect(db, user_id=me.id, now=datetime.now(UTC))
    await db.commit()
    return Response(status_code=204)


@router.put("/notify", response_model=TelegramMeResponse)
async def set_telegram_notify(
    data: TelegramNotifyRequest,
    me: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TelegramMeResponse:
    """Turn the caller's Telegram DMs on or off; the bell is unchanged either way. Returns the
    new view."""
    await telegram_service.set_notify(db, actor=me, enabled=data.enabled)
    view = await telegram_service.me(db, actor=me)
    await db.commit()
    return me_to_response(view)


def team_chat_to_response(view: telegram_service.TeamChatView) -> TeamChatResponse:
    return TeamChatResponse(
        enabled=view.enabled,
        bound=view.bound,
        chat_title=view.chat_title,
        thread=view.thread,
        bound_by=view.bound_by,
        bound_at=view.bound_at,
        broken=view.broken,
        last_error=view.last_error,
    )


@router.get("/team-chat", response_model=TeamChatResponse)
async def get_team_chat(
    me: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TeamChatResponse:
    """The team chat binding (lead only): whether one is bound, its title, whether reports go to
    a forum topic, who bound it and when, and whether it is broken (`last_error`, e.g.
    `bot_removed`). Never a chat or topic id."""
    view = await telegram_service.team_chat_status(db, actor=me)
    await db.commit()  # the worker-state row may have been created
    return team_chat_to_response(view)


@router.post("/team-chat/token", response_model=TeamChatTokenResponse)
async def create_team_chat_token(
    me: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TeamChatTokenResponse:
    """A one-time team-chat token (lead only), valid 30 minutes, as the `startgroup` link and as
    the `/bindchat@<bot> <token>` command; issuing again supersedes the older unused one. The
    worker binds the chat when the lead's own linked Telegram sends it in a group or a forum
    topic. 503 `telegram_unavailable` when Telegram is off or not ready; 429 `rate_limited`
    after 10 in an hour."""
    issued = await telegram_service.create_team_chat_token(db, actor=me, now=datetime.now(UTC))
    await db.commit()
    return TeamChatTokenResponse(
        startgroup_url=issued.startgroup_url, command=issued.command, expires_at=issued.expires_at
    )


@router.delete("/team-chat", status_code=204)
async def delete_team_chat(
    me: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Disconnect the team chat (lead only, idempotent)."""
    await telegram_service.unbind_team_chat(db, actor=me)
    await db.commit()
    return Response(status_code=204)
