"""A fake Telegram Bot API for the tests (Phase 6, D-28), on `httpx.MockTransport`.

No test talks to Telegram: every `TelegramClient` in the tests is built by `tg_client(api)`.
`FakeBotApi` routes by the method name (the last URL path segment), remembers every JSON body
in `calls`, serves queued `answers` per method first, then a default answer: `getMe` names the
bot `ulbi_test_bot` (privacy mode on), `getUpdates` serves `updates` from the requested offset,
`deleteWebhook` and `sendMessage` succeed. `fail_all` answers 500 to every method,
`raise_all` raises `httpx.ConnectError` for every request, `answer_all` (a function that builds
a response) answers every method with it, and `raises` queues a transport error class per
method (e.g. `httpx.ReadTimeout` for the next `sendMessage`).

The update builders return Bot API `Update` dicts. A private chat's id equals its user's id.
`group_text` also builds a bot sender (`from_bot`, the anonymous admin's `GroupAnonymousBot`) and
a message sent on behalf of a chat (`sender_chat`).
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Callable
from typing import Any

import httpx

from src.integrations.telegram_client import TelegramClient

FAKE_TOKEN = "123456:TEST_ONLY_not_a_real_token_xxxxxxxxxxxx"
BOT_ID = 123456
BOT_USERNAME = "ulbi_test_bot"
UPDATE_DATE = 1_794_387_540  # 2026-11-11 08:59 UTC, a minute before the tests' NOW
_DATE = UPDATE_DATE


class FakeBotApi:
    """A MockTransport handler that plays the Bot API."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.answers: dict[str, list[httpx.Response]] = defaultdict(list)
        self.updates: list[dict[str, Any]] = []
        self.fail_all = False
        self.raise_all = False
        self.answer_all: Callable[[], httpx.Response] | None = None
        self.raises: dict[str, list[type[httpx.TransportError]]] = defaultdict(list)
        self.me: dict[str, Any] = {
            "id": BOT_ID,
            "is_bot": True,
            "first_name": "Ulbi Tracker",
            "username": BOT_USERNAME,
            "can_join_groups": True,
            "can_read_all_group_messages": False,
            "supports_inline_queries": False,
        }

    def __call__(self, request: httpx.Request) -> httpx.Response:
        method = request.url.path.rsplit("/", 1)[-1]
        body = json.loads(request.content or b"{}")
        self.calls.append((method, body))
        if self.raise_all:
            raise httpx.ConnectError("fake: connection refused", request=request)
        if self.fail_all:
            return err(500, "Internal Server Error")
        if self.answer_all is not None:
            return self.answer_all()
        if self.raises[method]:
            raise self.raises[method].pop(0)("fake: transport error", request=request)
        if self.answers[method]:
            return self.answers[method].pop(0)
        if method == "getMe":
            return ok(self.me)
        if method == "getUpdates":
            offset = body.get("offset")
            batch = [u for u in self.updates if offset is None or u["update_id"] >= offset]
            return ok(batch)
        if method == "sendMessage":
            return ok(
                {"message_id": len(self.calls), "date": _DATE, "chat": {"id": body.get("chat_id")}}
            )
        return ok(True)

    def methods(self) -> list[str]:
        """The method names called, in order."""
        return [m for m, _ in self.calls]

    def bodies(self, method: str) -> list[dict[str, Any]]:
        return [b for m, b in self.calls if m == method]

    def sent_to(self, chat_id: int) -> list[dict[str, Any]]:
        """The `sendMessage` bodies sent to `chat_id`."""
        return [b for b in self.bodies("sendMessage") if b.get("chat_id") == chat_id]


def tg_client(api: FakeBotApi) -> TelegramClient:
    return TelegramClient(
        FAKE_TOKEN, transport=httpx.MockTransport(api), api_base="https://api.telegram.org"
    )


def ok(result: Any) -> httpx.Response:
    return httpx.Response(200, json={"ok": True, "result": result})


def err(code: int, description: str, **parameters: Any) -> httpx.Response:
    """A Bot API error answer, e.g. `err(429, "Too Many Requests: retry after 7", retry_after=7)`
    or `err(400, "Bad Request: group chat was upgraded to a supergroup chat",
    migrate_to_chat_id=-1001234567890)`."""
    body: dict[str, Any] = {"ok": False, "error_code": code, "description": description}
    if parameters:
        body["parameters"] = parameters
    return httpx.Response(code, json=body)


# The `from` of a message an anonymous group admin sends (core IN-07).
ANONYMOUS_ADMIN: dict[str, Any] = {
    "id": 1087968824,
    "is_bot": True,
    "first_name": "Group",
    "username": "GroupAnonymousBot",
}


def _user(user_id: int, *, username: str | None = None) -> dict[str, Any]:
    user: dict[str, Any] = {"id": user_id, "is_bot": False, "first_name": "Test"}
    if username is not None:
        user["username"] = username
    return user


def _bot() -> dict[str, Any]:
    return {"id": BOT_ID, "is_bot": True, "first_name": "Ulbi Tracker", "username": BOT_USERNAME}


def private_text(
    update_id: int,
    chat_id: int,
    text: str,
    *,
    username: str | None = None,
    from_id: int | None = None,
) -> dict[str, Any]:
    """A text message in the private chat `chat_id`, sent by `from_id` (default: `chat_id`)."""
    chat: dict[str, Any] = {"id": chat_id, "type": "private", "first_name": "Test"}
    if username is not None:
        chat["username"] = username
    return {
        "update_id": update_id,
        "message": {
            "message_id": update_id,
            "date": _DATE,
            "chat": chat,
            "from": _user(chat_id if from_id is None else from_id, username=username),
            "text": text,
        },
    }


def private_kicked(update_id: int, chat_id: int) -> dict[str, Any]:
    """The user of the private chat `chat_id` blocked the bot."""
    return {
        "update_id": update_id,
        "my_chat_member": {
            "chat": {"id": chat_id, "type": "private", "first_name": "Test"},
            "from": _user(chat_id),
            "date": _DATE,
            "old_chat_member": {"status": "member", "user": _bot()},
            "new_chat_member": {"status": "kicked", "user": _bot(), "until_date": 0},
        },
    }


def _group_chat(chat_id: int, *, chat_type: str, title: str, is_forum: bool = False) -> dict:
    chat: dict[str, Any] = {"id": chat_id, "type": chat_type, "title": title}
    if is_forum:
        chat["is_forum"] = True
    return chat


def group_text(
    update_id: int,
    chat_id: int,
    from_id: int,
    text: str,
    *,
    chat_type: str = "supergroup",
    title: str = "Team",
    thread_id: int | None = None,
    is_topic: bool = False,
    from_bot: bool = False,
    sender_chat: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """A text message by `from_id` in the group `chat_id`; `thread_id` with `is_topic` is a forum
    topic, `thread_id` alone a reply thread (A4). `from_bot` makes the sender a bot (the
    `GroupAnonymousBot` shape an anonymous admin posts with, `from_id` ignored); `sender_chat`
    is the chat the message was sent on behalf of (an anonymous admin's group, a channel)."""
    message: dict[str, Any] = {
        "message_id": update_id,
        "date": _DATE,
        "chat": _group_chat(chat_id, chat_type=chat_type, title=title, is_forum=is_topic),
        "from": dict(ANONYMOUS_ADMIN) if from_bot else _user(from_id),
        "text": text,
    }
    if sender_chat is not None:
        message["sender_chat"] = sender_chat
    if thread_id is not None:
        message["message_thread_id"] = thread_id
    if is_topic:
        message["is_topic_message"] = True
    return {"update_id": update_id, "message": message}


def group_member_status(update_id: int, chat_id: int, status: str) -> dict[str, Any]:
    """The bot's own membership in the group `chat_id` changed to `status` (e.g. `left`)."""
    return {
        "update_id": update_id,
        "my_chat_member": {
            "chat": _group_chat(chat_id, chat_type="supergroup", title="Team"),
            "from": _user(1),
            "date": _DATE,
            "old_chat_member": {"status": "member", "user": _bot()},
            "new_chat_member": {"status": status, "user": _bot()},
        },
    }


def migrate_service(update_id: int, chat_id: int, new_chat_id: int) -> dict[str, Any]:
    """The service message in the old group `chat_id` when it became the supergroup
    `new_chat_id`."""
    return {
        "update_id": update_id,
        "message": {
            "message_id": update_id,
            "date": _DATE,
            "chat": _group_chat(chat_id, chat_type="group", title="Team"),
            "from": _user(1),
            "migrate_to_chat_id": new_chat_id,
        },
    }
