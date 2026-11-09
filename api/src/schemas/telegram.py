"""Telegram linking shapes (Phase 6, D-24, D-25, A19). The caller's own view only.

No schema here carries a Telegram chat id: the chat id never leaves the server (D-25). The
one-time deep link in `TelegramLinkResponse.url` holds a raw token; it is returned once and the
server keeps only its sha256.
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
