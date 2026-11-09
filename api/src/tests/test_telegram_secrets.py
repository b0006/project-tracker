"""The bot token never reaches a log (Phase 6, D-13; threat T-06-24).

The token sits in every Bot API request path. Logs are captured at DEBUG over a link flow
(`POST /telegram/link`, a `/start` tick) and a DM flow (an assignment, a tick, then a 500 and a
read timeout), and no record's message, arguments or traceback may carry `FAKE_TOKEN` or its
secret part. `TokenRedactingFilter`, which the worker installs on its root handlers, is the
backstop: it rewrites any `bot<digits>:<secret>` to `bot[redacted]`.

Every Telegram client runs on the fake Bot API (`httpx.MockTransport`); no test reaches the
network.
"""

from __future__ import annotations

import logging
import sys
from datetime import timedelta

import httpx
import pytest

from src.core.config import settings
from src.core.db import SessionLocal
from src.integrations.telegram_client import TokenRedactingFilter
from src.models import User
from src.services import telegram_service
from src.worker import loop

from .telegram_helpers import FAKE_TOKEN, FakeBotApi, err, private_text
from .test_reports import _travel
from .test_telegram_outbox import (  # noqa: F401  (_fresh_process_state is an autouse fixture)
    NOW,
    _fresh_process_state,
    dm_rows,
    seed_state,
    tick,
)

SECRET_PART = FAKE_TOKEN.split(":", 1)[1]
CHAT = 8801


def _texts(record: logging.LogRecord) -> list[str]:
    """Every piece of text a handler could write for `record`."""
    out = [record.getMessage(), str(record.msg), repr(record.args)]
    if record.exc_info:
        out.append(logging.Formatter().formatException(record.exc_info))
    out.extend(t for t in (record.exc_text, record.stack_info) if t)
    return out


def _assert_no_token(caplog: pytest.LogCaptureFixture) -> None:
    assert caplog.records, "nothing was captured"
    for record in caplog.records:
        for text in _texts(record):
            assert FAKE_TOKEN not in text, record.name
            assert SECRET_PART not in text, record.name


@pytest.fixture
def debug_logs(caplog: pytest.LogCaptureFixture) -> pytest.LogCaptureFixture:
    # The two chatty libraries stay at INFO (their DEBUG output is noise, not a token path).
    for name in ("markdown_it", "aiosqlite"):
        logging.getLogger(name).setLevel(logging.INFO)
    caplog.set_level(logging.DEBUG)
    return caplog


async def test_the_link_and_dm_flows_never_log_the_token(
    client, lead, member, login, debug_logs, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", FAKE_TOKEN)
    await seed_state()
    async with SessionLocal() as db:
        await telegram_service.record_bot_identity(
            db, username="ulbi_test_bot", can_read_all=False, now=NOW
        )
        await db.commit()

    # The link flow: a deep link over REST, then /start in the bot's chat.
    with _travel(NOW):
        member_auth = await login(client, member.username)
        r = await client.post("/api/v1/telegram/link", headers=member_auth)
    assert r.status_code == 200, r.text
    token = r.json()["url"].rsplit("=", 1)[1]
    api = FakeBotApi()
    api.updates = [private_text(1, CHAT, "/start " + token, username="member_tg")]
    assert (await tick(api)).ok is True
    async with SessionLocal() as db:
        assert (await db.get(User, member.id)).telegram_chat_id == CHAT

    # The DM flow: an assignment goes out, then a 500 and a read timeout.
    with _travel(NOW):
        lead_auth = await login(client, lead.username)
        for title in ("first", "second"):
            r = await client.post(
                "/api/v1/tickets",
                json={"title": title, "area": "BACKEND", "assignees": [member.id]},
                headers=lead_auth,
            )
            assert r.status_code == 201, r.text
            if title == "first":
                assert (await tick(api)).ok is True
    later = NOW + timedelta(minutes=2)
    api.answers["sendMessage"].append(err(500, "Internal Server Error"))
    assert (await tick(api, now=later)).ok is True
    api.raises["sendMessage"].append(httpx.ReadTimeout)
    assert (await tick(api, now=later + timedelta(minutes=1))).ok is True

    assert len(api.sent_to(CHAT)) == 4  # the /start reply, then ok, 500, read timeout
    assert [r.last_error for r in await dm_rows()] == [None, "read"]
    assert logging.getLogger("httpx").getEffectiveLevel() == logging.WARNING
    assert logging.getLogger("httpcore").getEffectiveLevel() == logging.WARNING
    _assert_no_token(debug_logs)


async def test_the_team_post_flow_never_logs_the_token(
    client, lead, alice, login, debug_logs, monkeypatch: pytest.MonkeyPatch
):
    """The post flow (D-20): a preview, a confirm, a tick that gets a 500 and a later tick that
    sends the part."""
    from .test_reports_team import _submit
    from .test_telegram_post import TEAM_CHAT, bind_team, team_rows

    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", FAKE_TOKEN)
    await seed_state()
    await bind_team(bound_by=lead.id)
    with _travel(NOW):
        await _submit(client, await login(client, alice.username))
        lead_auth = await login(client, lead.username)
        for confirm in (False, True):
            r = await client.post(
                "/api/v1/reports/team/telegram",
                json={"cycle": "current", "confirm": confirm},
                headers=lead_auth,
            )
            assert r.status_code == 200, r.text
    api = FakeBotApi()
    api.answers["sendMessage"].append(err(500, "Internal Server Error"))
    assert (await tick(api, now=NOW + timedelta(seconds=5))).ok is True
    assert (await tick(api, now=NOW + timedelta(minutes=1))).ok is True

    assert len(api.sent_to(TEAM_CHAT)) == 2
    assert [r.status for r in await team_rows()] == ["sent"]
    _assert_no_token(debug_logs)


def _record(msg: str, *args, exc_info=None) -> logging.LogRecord:
    return logging.LogRecord("tracker.worker", logging.INFO, __file__, 1, msg, args, exc_info)


def test_the_filter_redacts_a_token_in_the_message_and_the_args():
    f = TokenRedactingFilter()
    message = _record("GET https://api.telegram.org/bot123456:ABC_def-1/getMe failed")
    assert f.filter(message) is True
    assert message.getMessage() == "GET https://api.telegram.org/bot[redacted]/getMe failed"

    args = _record("calling %s with %s", "https://x/bot123456:ABC_def-1/sendMessage", 42)
    assert f.filter(args) is True
    assert args.getMessage() == "calling https://x/bot[redacted]/sendMessage with 42"

    mapping = logging.LogRecord("tracker.worker", logging.INFO, __file__, 1, "%(url)s", None, None)
    mapping.args = {"url": "bot123456:ABC_def-1"}
    assert f.filter(mapping) is True
    assert mapping.getMessage() == "bot[redacted]"


def test_the_filter_redacts_a_traceback_and_leaves_other_records_alone():
    f = TokenRedactingFilter()
    try:
        raise RuntimeError("request to https://api.telegram.org/bot123456:ABC_def-1/x")
    except RuntimeError:
        failing = _record("worker step failed", exc_info=sys.exc_info())
    assert f.filter(failing) is True
    assert failing.exc_text is not None
    assert "bot[redacted]" in failing.exc_text and "ABC_def-1" not in failing.exc_text

    plain = _record("telegram: DM to user %s sent (%s rows)", 7, 2)
    assert f.filter(plain) is True
    assert plain.getMessage() == "telegram: DM to user 7 sent (2 rows)"
    assert plain.args == (7, 2)
    robot = _record("robots: bot without a token, bot1 and bot:x")
    f.filter(robot)
    assert robot.getMessage() == "robots: bot without a token, bot1 and bot:x"


def test_the_worker_installs_the_filter_on_its_root_handlers(caplog: pytest.LogCaptureFixture):
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    try:
        loop.configure_logging()
        assert root.handlers
        for handler in root.handlers:
            assert any(isinstance(f, TokenRedactingFilter) for f in handler.filters)
        assert logging.getLogger("httpx").level == logging.WARNING
        assert logging.getLogger("httpcore").level == logging.WARNING
        loop.configure_logging()  # idempotent: one filter per handler
        for handler in root.handlers:
            assert sum(isinstance(f, TokenRedactingFilter) for f in handler.filters) == 1

        with caplog.at_level(logging.INFO, logger="tracker.worker"):
            logging.getLogger("tracker.worker").info(
                "url %s", "https://api.telegram.org/bot123456:ABC_def-1/getMe"
            )
        assert "bot[redacted]" in caplog.text and "ABC_def-1" not in caplog.text
    finally:
        for handler in root.handlers:
            for f in [f for f in handler.filters if isinstance(f, TokenRedactingFilter)]:
                handler.removeFilter(f)
        for handler in [h for h in root.handlers if h not in handlers]:
            root.removeHandler(handler)
        root.setLevel(level)
