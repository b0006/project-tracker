"""Telegram linking shapes (Phase 6, D-17, D-19, D-24, D-25, A19): the caller's own view, and
the lead's team chat binding.

No schema here carries a Telegram chat or topic id: they never leave the server (D-25). The
one-time deep links in `TelegramLinkResponse.url` and `TeamChatTokenResponse` hold a raw token;
it is returned once and the server keeps only its sha256.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class QuietHours(BaseModel):
    """The DM quiet window in `TEAM_TZ` (A19): `start`/`end` as `HH:MM`, the zone name, and a
    display `label` such as "22:00\u201309:00 Moscow time" (an en dash), which the Settings copy
    interpolates."""

    start: str
    end: str
    tz: str
    label: str


class TelegramMeResponse(BaseModel):
    """`enabled` is false when the server has no bot token (D-26). `bot_username` is the name the
    worker cached from `getMe` (null until then). `handle_mismatch` is a neutral hint: the bound
    Telegram username differs from the profile `telegram_handle` (D-01). `quiet_hours` is null
    when quiet hours are off."""

    enabled: bool
    bot_username: str | None
    linked: bool
    telegram_username: str | None
    linked_at: datetime | None
    notify: bool
    handle_mismatch: bool
    telegram_handle: str | None
    quiet_hours: QuietHours | None


class TelegramLinkResponse(BaseModel):
    """`https://t.me/<bot>?start=<token>`: single use, 30 minutes (D-02)."""

    url: str
    expires_at: datetime


class TelegramNotifyRequest(BaseModel):
    enabled: bool


class TeamChatResponse(BaseModel):
    """The team chat binding, lead only (D-19, D-24, D-25). `enabled` is false when the server
    has no bot token. `bound_by` is the binding lead's display name. `thread` says the reports go
    into a forum topic. `broken` is true once posting stopped working (for example the bot was
    removed from the chat, `last_error` `bot_removed`); the binding is kept so the lead sees
    why. No Telegram id of any kind."""

    enabled: bool
    bound: bool
    chat_title: str | None
    thread: bool
    bound_by: str | None
    bound_at: datetime | None
    broken: bool
    last_error: str | None


class TeamChatTokenResponse(BaseModel):
    """One single-use team-chat token, valid 30 minutes (D-17, A3), in its two forms:
    `startgroup_url` (`https://t.me/<bot>?startgroup=<token>`: Telegram lets the lead pick the
    group and adds the bot) and `command` (`/bindchat@<bot> <token>`, typed in the group or a
    forum topic). Issuing again supersedes the older unused one."""

    startgroup_url: str
    command: str
    expires_at: datetime
