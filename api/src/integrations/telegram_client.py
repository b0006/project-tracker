"""A small Telegram Bot API client for the worker (Phase 6, D-13, D-14, D-28).

It does one thing: `POST https://api.telegram.org/bot<token>/<method>` with a JSON body, for the
five methods the worker uses (`deleteWebhook`, `getMe`, `setMyCommands`, `getUpdates`,
`sendMessage`). Only the
worker calls it, with no database session open (CLAUDE.md network rule). This module imports
nothing from the app beyond `settings`.

The bot token is part of the URL path, so URLs are never logged: the `httpx` and `httpcore`
loggers are pinned to WARNING here (httpx logs every request URL at INFO), nothing of a request
or an httpx exception travels on, and `repr(client)` does not show the token.

A call never raises: `call` returns a `TgResult` whose `error` is a short code built from the
status (`http_429`) or the transport phase (`connect`, `read`, `transport`, `decode`, `client`),
never Telegram's `description` or an exception's text. Classification (`classify`, Bot API envelope and `ResponseParameters`):

- `ok`: the JSON says `"ok": true`; `result` carries the parsed `result`;
- `migrated`: `parameters.migrate_to_chat_id` is an int (a group became a supergroup);
- `throttled`: 429, with `retry_after` (default 5 s);
- `hold`: 401 or 404 (a revoked or malformed token: a fault of the setup, not of the message);
- `forbidden`: 403 (blocked by the user, kicked from the group), and a 400 whose description
  says "chat not found" (error `chat_not_found`: the chat is gone);
- `conflict`: 409 (another poller, or a webhook is set);
- `retry`: 5xx, and 1xx / 3xx (redirects are never followed);
- `permanent`: any other 4xx.

Transport errors (A7): a connect-phase failure (`ConnectError`, `ConnectTimeout`, `PoolTimeout`)
never reached Telegram and is `retry`; a failure after the request went out (`ReadTimeout`,
`WriteTimeout`, `RemoteProtocolError`, `ReadError`) is `ambiguous`, because `sendMessage` has no
idempotency key and the message may have been delivered; any other `TransportError` is `retry`.
Any other `httpx.HTTPError` (a `DecodingError`: an answer came back but could not be read) is
`ambiguous` `decode`, and any other exception `ambiguous` `client` (core WR-02).

Use `TelegramClient.maybe(settings)`: it yields `None` without `TELEGRAM_BOT_TOKEN`.

`TokenRedactingFilter` is the backstop of D-13: the worker installs it on its root log handlers
and the client on the httpx and httpcore loggers, so a message (formatted with its arguments
first, whatever their type) or a traceback that ever carries `bot<digits>:<secret>` or a bare
`<digits>:<secret>` token is written redacted.
"""

from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

import httpx

from ..core.config import settings

if TYPE_CHECKING:
    from ..core.config import Settings

USER_AGENT = "ulbi-tracker"
TIMEOUT_SECONDS = 10.0
# The wait Telegram asks for when a 429 names none (or a nonsense one).
DEFAULT_RETRY_AFTER = 5

Outcome = Literal[
    "ok",
    "retry",
    "ambiguous",
    "throttled",
    "forbidden",
    "migrated",
    "conflict",
    "hold",
    "permanent",
]


@dataclass(frozen=True)
class TgResult:
    outcome: Outcome
    # A short, secret-free code: "http_403", "connect", "read", "transport"; "" when ok.
    error: str = ""
    retry_after: int | None = None
    migrate_to: int | None = None
    # The parsed `result` of an ok answer.
    result: Any = None


# `bot<id>:<secret>` as it appears in a Bot API URL (the id is digits, the secret letters,
# digits, `_` and `-`), or the bare token `<id>:<secret>` (at least 5 digits and a secret of at
# least 30 characters, the shape @BotFather hands out; core WR-01).
_TOKEN_RE = re.compile(r"bot[0-9]+:[A-Za-z0-9_-]+|(?<![A-Za-z0-9_])[0-9]{5,}:[A-Za-z0-9_-]{30,}")
_REDACTED = "bot[redacted]"
_REDACTED_BARE = "[redacted]"
# The loggers httpx and httpcore write to (httpcore logs on these children, not on `httpcore`).
HTTP_LOGGERS = (
    "httpx",
    "httpcore",
    "httpcore.connection",
    "httpcore.http11",
    "httpcore.http2",
    "httpcore.proxy",
    "httpcore.socks",
)


def redact(text: str) -> str:
    """`text` with every bot-token pattern replaced by `bot[redacted]` (or `[redacted]` for a
    bare token)."""
    return _TOKEN_RE.sub(
        lambda m: _REDACTED if m.group().startswith("bot") else _REDACTED_BARE, text
    )


class TokenRedactingFilter(logging.Filter):
    """A filter that rewrites any bot-token pattern in a record to `bot[redacted]` (D-13). It
    formats the whole message first (`record.getMessage()`, so an `httpx.URL`, a request or an
    exception passed as an argument is turned into text here, not later by the handler), redacts
    it and stores it as the message with no arguments; the traceback and the stack text are
    redacted too. It never drops a record. The worker installs it on its root handlers and on
    the httpx and httpcore loggers themselves, so their records are redacted even if someone
    raises those loggers to DEBUG and adds a handler of their own (core WR-01)."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # a broken format string: keep what there is, redacted
            message = str(record.msg)
            if record.args:
                message = f"{message} {record.args!r}"
        record.msg = redact(message)
        record.args = None
        if record.exc_info and not record.exc_text:
            # Format the traceback now, so the handler writes the redacted text.
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        if record.exc_text:
            record.exc_text = redact(record.exc_text)
        if record.stack_info:
            record.stack_info = redact(record.stack_info)
        return True


def install_redaction(logger: logging.Logger | logging.Handler) -> None:
    """Add one `TokenRedactingFilter` to `logger` (a logger or a handler); idempotent."""
    if not any(isinstance(f, TokenRedactingFilter) for f in logger.filters):
        logger.addFilter(TokenRedactingFilter())


def _pin_loggers() -> None:
    # httpx logs every request URL at INFO, and the URL carries the token. The level pin keeps
    # those records from being created; the filter on each logger redacts them if a later
    # config raises the level again.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    for name in HTTP_LOGGERS:
        install_redaction(logging.getLogger(name))


def classify(response: httpx.Response) -> TgResult:
    """Turn a Bot API answer into an outcome and a short, secret-free error code."""
    try:
        data = response.json()
    except ValueError:
        data = None
    if not isinstance(data, dict):
        data = {}
    if data.get("ok") is True:
        return TgResult("ok", result=data.get("result"))
    status = response.status_code
    error_code = data.get("error_code")
    code = error_code if type(error_code) is int else status
    params = data.get("parameters")
    if not isinstance(params, dict):
        params = {}
    error = f"http_{code}"
    migrate_to = params.get("migrate_to_chat_id")
    if type(migrate_to) is int:
        return TgResult("migrated", error, migrate_to=migrate_to)
    if code == 429:
        retry_after = params.get("retry_after")
        if type(retry_after) is not int or retry_after <= 0:
            retry_after = DEFAULT_RETRY_AFTER
        return TgResult("throttled", error, retry_after=retry_after)
    if code in (401, 404):
        return TgResult("hold", error)
    if code == 403:
        return TgResult("forbidden", error)
    description = data.get("description")
    if code == 400 and isinstance(description, str) and "chat not found" in description.casefold():
        # The chat is gone (a deleted account, a removed group): like a 403, never a retry.
        # Only this fixed code travels on, never the description itself (outbox IN-08).
        return TgResult("forbidden", "chat_not_found")
    if code == 409:
        return TgResult("conflict", error)
    if status >= 500 or code >= 500:
        return TgResult("retry", error)
    if 400 <= code < 500:
        return TgResult("permanent", error)
    return TgResult("retry", error)


class TelegramClient:
    """One `httpx.AsyncClient` whose base URL carries the bot token. Create it with
    `maybe(settings)` in app code; tests pass an `httpx.MockTransport`."""

    def __init__(
        self,
        token: str,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        api_base: str | None = None,
    ) -> None:
        _pin_loggers()
        base = (api_base or settings.TELEGRAM_API_BASE).rstrip("/")
        self._http = httpx.AsyncClient(
            base_url=f"{base}/bot{token}/",
            timeout=TIMEOUT_SECONDS,
            transport=transport,
            follow_redirects=False,
            headers={"User-Agent": USER_AGENT},
        )

    def __repr__(self) -> str:
        return "TelegramClient()"

    __str__ = __repr__

    @classmethod
    @asynccontextmanager
    async def maybe(
        cls, settings: Settings, *, transport: httpx.AsyncBaseTransport | None = None
    ) -> AsyncIterator[TelegramClient | None]:
        """A client when `TELEGRAM_BOT_TOKEN` is set, else `None` (D-26). Closed on exit."""
        token = (settings.TELEGRAM_BOT_TOKEN or "").strip()
        if not token:
            yield None
            return
        client = cls(token, transport=transport, api_base=settings.TELEGRAM_API_BASE)
        try:
            yield client
        finally:
            await client.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    async def call(
        self, method: str, payload: dict[str, Any], *, read_timeout: float | None = None
    ) -> TgResult:
        """POST `payload` to `method`. `read_timeout` widens the read phase for a long poll."""
        timeout: Any = (
            httpx.USE_CLIENT_DEFAULT
            if read_timeout is None
            else httpx.Timeout(TIMEOUT_SECONDS, read=read_timeout)
        )
        try:
            response = await self._http.post(method, json=payload, timeout=timeout)
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
            # Never reached Telegram: safe to send again.
            return TgResult("retry", "connect")
        except (httpx.ReadTimeout, httpx.WriteTimeout, httpx.RemoteProtocolError, httpx.ReadError):
            # The request may have been delivered (no idempotency on sendMessage, A7).
            return TgResult("ambiguous", "read")
        except httpx.TransportError:
            # Nothing of the httpx exception travels on: it names the request, and so the token.
            return TgResult("retry", "transport")
        except httpx.HTTPError:
            # The request went out and an answer came back that could not be read (e.g. a
            # `DecodingError` on a corrupt `Content-Encoding`): the message may have been
            # delivered (core WR-02).
            return TgResult("ambiguous", "decode")
        except Exception:
            # Anything else (an exception this code does not know): `call` never raises, and
            # nothing proves the request did not go out, so it counts as ambiguous.
            return TgResult("ambiguous", "client")
        return classify(response)
