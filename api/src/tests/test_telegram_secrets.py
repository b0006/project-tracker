"""The bot token never reaches a log (Phase 6, D-13; threat T-06-24).

The token sits in every Bot API request path. Logs are captured at DEBUG over a link flow
(`POST /telegram/link`, a `/start` tick), a DM flow (an assignment, a tick, then a 500 and a
read timeout) and a team-post flow, and no record's message, arguments or traceback may carry
`FAKE_TOKEN` or its secret part. Each flow runs twice: with the client's WARNING pin on httpx and
httpcore, and with the pin undone after the client is built (deploy WR-10), so httpx's own
request lines are really logged and must come out redacted. `TokenRedactingFilter`, which the
worker installs on its root handlers and the client on the httpx and httpcore loggers, is the
backstop: it formats each message first and rewrites any `bot<digits>:<secret>` (or a bare
token) to `bot[redacted]`.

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
from src.integrations import telegram_client
from src.integrations.telegram_client import HTTP_LOGGERS, TokenRedactingFilter
from src.models import User
from src.services import telegram_service, ticket_service
from src.worker import loop, telegram_queries

from .telegram_helpers import FAKE_TOKEN, FakeBotApi, err, group_text, private_text, tg_client
from .test_reports import _travel
from .test_telegram_outbox import (  # noqa: F401  (_fresh_process_state is an autouse fixture)
    LATE_NIGHT,
    LATE_START,
    NOW,
    _fresh_process_state,
    dm_rows,
    link,
    meeting_notice,
    msk,
    new_meeting,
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


@pytest.fixture(params=["pinned", "unpinned"])
def debug_logs(
    request: pytest.FixtureRequest,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> pytest.LogCaptureFixture:
    """DEBUG capture. `unpinned` (deploy WR-10) undoes the client's WARNING pin on httpx and
    httpcore right after every client is built, as a later logging config or a debug switch
    would, so httpx's own `HTTP Request: POST https://…/bot<token>/…` records are really created
    and reach the capture handler, which carries no redaction filter of its own: only the filter
    the client installs on the httpx and httpcore loggers stands between them and the log."""
    # The two chatty libraries stay at INFO (their DEBUG output is noise, not a token path).
    for name in ("markdown_it", "aiosqlite"):
        logging.getLogger(name).setLevel(logging.INFO)
    caplog.set_level(logging.DEBUG)
    if request.param == "unpinned":
        original = telegram_client._pin_loggers

        def _pin_then_unpin() -> None:
            original()
            for name in HTTP_LOGGERS:
                logging.getLogger(name).setLevel(logging.DEBUG)

        monkeypatch.setattr(telegram_client, "_pin_loggers", _pin_then_unpin)
    caplog.unpinned = request.param == "unpinned"  # type: ignore[attr-defined]
    return caplog


def _assert_httpx_logged_redacted(caplog: pytest.LogCaptureFixture) -> None:
    """In the unpinned run httpx really logged its request lines, each one redacted."""
    if not caplog.unpinned:  # type: ignore[attr-defined]
        return
    lines = [r.getMessage() for r in caplog.records if r.name == "httpx"]
    assert any(line.startswith("HTTP Request: POST") for line in lines), lines
    assert all("bot[redacted]" in line for line in lines if "api.telegram.org" in line)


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
    if not debug_logs.unpinned:  # type: ignore[attr-defined]
        assert logging.getLogger("httpx").getEffectiveLevel() == logging.WARNING
        assert logging.getLogger("httpcore").getEffectiveLevel() == logging.WARNING
    _assert_no_token(debug_logs)
    _assert_httpx_logged_redacted(debug_logs)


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
        sha = gen = None
        for confirm in (False, True):
            r = await client.post(
                "/api/v1/reports/team/telegram",
                json={
                    "cycle": "current",
                    "confirm": confirm,
                    "text_sha256": sha,
                    "binding_gen": gen,
                },
                headers=lead_auth,
            )
            assert r.status_code == 200, r.text
            sha, gen = r.json()["text_sha256"], r.json()["binding_gen"]
    api = FakeBotApi()
    api.answers["sendMessage"].append(err(500, "Internal Server Error"))
    assert (await tick(api, now=NOW + timedelta(seconds=5))).ok is True
    assert (await tick(api, now=NOW + timedelta(minutes=1))).ok is True

    assert len(api.sent_to(TEAM_CHAT)) == 2
    assert [r.status for r in await team_rows()] == ["sent"]
    _assert_no_token(debug_logs)
    _assert_httpx_logged_redacted(debug_logs)


# A chat id no port, id or timestamp of the run can contain by chance.
MEETING_CHAT = 7_391_046_282


async def test_the_meeting_dm_flow_never_logs_the_token_or_a_chat_id(
    lead, member, debug_logs, monkeypatch: pytest.MonkeyPatch
):
    """Phase 7 (D-22, D-24; T-07-44): the fan-out, the claim and the send of meeting DMs, the
    15-minute reminder through the quiet hours, then a 500 and a read timeout."""
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", FAKE_TOKEN)
    monkeypatch.setattr(settings, "TELEGRAM_QUIET_HOURS", "22-09")
    monkeypatch.setattr(settings, "MEETING_NOTIFY_ENABLED", False)
    monkeypatch.setattr(settings, "DAILY_REMINDER_ENABLED", False)
    await seed_state()
    await link(member, MEETING_CHAT)
    meeting_id = await new_meeting(lead, start_local="2026-11-12T23:45")
    api = FakeBotApi()
    # The night: the 15-minute reminder goes through the quiet hours; a move notice is held.
    await meeting_notice(
        member, meeting_id, "meeting_reminder", at=LATE_NIGHT, start=LATE_START, lead="15m"
    )
    await meeting_notice(member, meeting_id, "meeting_changed", at=LATE_NIGHT, start=LATE_START)
    assert (await tick(api, now=LATE_NIGHT)).ok is True
    # The morning: the held row is past its start and fails expired at the claim. A new notice
    # then meets a 500 and a read timeout.
    day = msk(13, 12)
    await meeting_notice(
        member,
        meeting_id,
        "meeting_created",
        at=day,
        start=LATE_START + timedelta(days=7),
        occurrence_date="2026-11-19",
    )
    api.answers["sendMessage"].append(err(500, "Internal Server Error"))
    assert (await tick(api, now=day)).ok is True
    api.raises["sendMessage"].append(httpx.ReadTimeout)
    assert (await tick(api, now=day + timedelta(minutes=1))).ok is True

    assert len(api.sent_to(MEETING_CHAT)) == 3  # the reminder, then the 500, the read timeout
    assert [r.last_error for r in await dm_rows()] == [None, "expired", "read"]
    _assert_no_token(debug_logs)
    for record in debug_logs.records:
        for text in _texts(record):
            assert str(MEETING_CHAT) not in text, record.name
    _assert_httpx_logged_redacted(debug_logs)


# Phase 10 (D-13, T-10-26): ids, names and texts no port, id or timestamp of a run can contain.
QUERY_TEAM_CHAT = -1_002_846_193_507
QUERY_SENDER = 6_284_019_377
QUERY_PRIVATE = 7_391_046_283
TITLE_MARKER = "Zephyrquill"
FIND_MARKER = "Vortexmint"
TG_NAME = "Yorickblue"
TRACKER_NAME = "Ximena Quillfeather"


async def test_the_query_flow_never_logs_text_ids_or_the_token(
    mk_user, debug_logs, monkeypatch: pytest.MonkeyPatch
):
    """The bot's query answers (Phase 10): a team `/t` on a marked ticket, a team `/find`, a
    private `/me`, then a 500 and a read timeout on an answer's sendMessage. No record may hold
    the token, a message text or argument, a chat id, a Telegram id or a display name."""
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", FAKE_TOKEN)
    monkeypatch.setattr(settings, "MEETING_NOTIFY_ENABLED", False)
    monkeypatch.setattr(settings, "DAILY_REMINDER_ENABLED", False)
    # One question a tick, ticks a few real milliseconds apart: no spacing wait (D-07).
    monkeypatch.setattr(telegram_queries, "TEAM_SPACING_SECONDS", 0.0)
    monkeypatch.setattr(telegram_queries, "PRIVATE_SPACING_SECONDS", 0.0)
    await seed_state()
    async with SessionLocal() as db:
        row = await telegram_service.state(db)
        row.team_chat_id = QUERY_TEAM_CHAT
        row.team_chat_title = "Team"
        row.team_bound_at = NOW
        await db.commit()
    person = await mk_user("ximena", TRACKER_NAME)
    await link(person, QUERY_PRIVATE)
    with _travel(NOW):
        async with SessionLocal() as db:
            actor = await db.get(User, person.id)
            ticket = await ticket_service.create_ticket(
                db,
                actor=actor,
                title=f"{TITLE_MARKER} login form",
                body_md="",
                area="BACKEND",
                status="IN_PROGRESS",
                priority="MEDIUM",
                type="TASK",
                assignees=[person.id],
                labels=[],
                due_date=None,
            )
            await db.commit()
            key = f"UL-{ticket.id}"

    def team(update_id: int, text: str) -> dict:
        update = group_text(update_id, QUERY_TEAM_CHAT, QUERY_SENDER, text)
        update["message"]["from"]["first_name"] = TG_NAME
        return update

    def private(update_id: int, text: str) -> dict:
        update = private_text(update_id, QUERY_PRIVATE, text)
        update["message"]["from"]["first_name"] = TG_NAME
        update["message"]["chat"]["first_name"] = TG_NAME
        return update

    api = FakeBotApi()
    flow = [
        (team(1, f"/t@ulbi_test_bot {key}"), None),
        (team(2, f"/find@ulbi_test_bot {FIND_MARKER}"), None),
        (private(3, "/me"), None),
        (team(4, f"/t@ulbi_test_bot {key}"), "500"),
        (private(5, "/me"), "timeout"),
    ]
    for i, (update, failure) in enumerate(flow):
        if failure == "500":
            api.answers["sendMessage"].append(err(500, "Internal Server Error"))
        elif failure == "timeout":
            api.raises["sendMessage"].append(httpx.ReadTimeout)
        api.updates = [update]
        later = NOW + timedelta(seconds=5 * (i + 1))
        assert (await tick(api, now=later)).ok is True

    team_answers = api.sent_to(QUERY_TEAM_CHAT)
    private_answers = api.sent_to(QUERY_PRIVATE)
    assert [b["reply_parameters"]["message_id"] for b in team_answers] == [1, 2, 4]
    assert [b["reply_parameters"]["message_id"] for b in private_answers] == [3, 5]
    assert TITLE_MARKER in team_answers[0]["text"]  # the marker really travelled
    _assert_no_token(debug_logs)
    forbidden = [
        TITLE_MARKER,
        FIND_MARKER,
        str(QUERY_TEAM_CHAT),
        str(QUERY_SENDER),
        str(QUERY_PRIVATE),
        TG_NAME,
        TRACKER_NAME,
    ]
    for record in debug_logs.records:
        for text in _texts(record):
            for value in forbidden:
                assert value not in text, (record.name, value)
    _assert_httpx_logged_redacted(debug_logs)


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
    robot = _record("robots: bot without a token, bot1 and bot:x")
    f.filter(robot)
    assert robot.getMessage() == "robots: bot without a token, bot1 and bot:x"


def test_the_filter_formats_first_so_any_argument_type_is_redacted():
    """core WR-01: an `httpx.URL`, a request or an exception as an argument becomes text only
    when the message is formatted, so the filter formats first; a bare token is redacted too."""
    f = TokenRedactingFilter()
    url = httpx.URL(f"https://api.telegram.org/bot{FAKE_TOKEN}/getMe")
    cases = [
        _record("url %s", url),
        _record("request %r", httpx.Request("POST", url)),
        _record("exc %s", httpx.ConnectError(f"cannot reach {url}")),
        _record("%s", FAKE_TOKEN),
        _record("mapping %(u)s and %(n)d", {"u": url, "n": 3}),
    ]
    for record in cases:
        assert f.filter(record) is True
        text = record.getMessage()
        assert SECRET_PART not in text, text
        assert "redacted]" in text, text
    assert cases[0].getMessage() == "url https://api.telegram.org/bot[redacted]/getMe"
    assert cases[3].getMessage() == "[redacted]"
    assert cases[4].getMessage() == "mapping https://api.telegram.org/bot[redacted]/getMe and 3"
    # A format string that does not match its arguments is kept (redacted), never raised.
    broken = _record("%s and %s", FAKE_TOKEN)
    assert f.filter(broken) is True
    assert SECRET_PART not in broken.getMessage()
    # Times and ids are not tokens.
    calm = _record("at 12:34, user 123456:7 and id 99999:short")
    f.filter(calm)
    assert calm.getMessage() == "at 12:34, user 123456:7 and id 99999:short"


def test_the_client_puts_the_filter_on_the_httpx_and_httpcore_loggers():
    tg_client(FakeBotApi())  # building a client pins and filters the loggers
    for name in HTTP_LOGGERS:
        logger = logging.getLogger(name)
        assert sum(isinstance(f, TokenRedactingFilter) for f in logger.filters) == 1, name
    tg_client(FakeBotApi())  # idempotent
    for name in HTTP_LOGGERS:
        logger = logging.getLogger(name)
        assert sum(isinstance(f, TokenRedactingFilter) for f in logger.filters) == 1, name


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
