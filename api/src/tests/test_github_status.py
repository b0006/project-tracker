"""The lead's view of the automation (GH-06, PLAT-06; D-07, D-09, D-23, D-24; T-04-34).

`GET /github/status`: the worker heartbeat age (the REST adapter reads the heartbeat file, the
service never touches the worker), the webhook / token / sweep configuration as booleans only,
the inbox counts, the newest delivery and the undismissed unmapped count, plus the mail outbox
(`email`, 05.1 D-13): the backend name and counts only, and Telegram (`telegram`, Phase 6 D-24,
D-31): on or off, a working team chat or not, the outbox counts and how many people are linked,
never a token, a chat id, a username or a body, and the database schema page (`db_schema`,
Phase 11 D-07, D-16): its public configuration and last check, codes only, with the lead's
`POST /github/schema/resync`. Lead only, `require_lead` first in the service, before any count is
read.
"""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient

from src.core.config import settings
from src.core.db import SessionLocal
from src.core.errors import ForbiddenError
from src.models import (
    GithubDelivery,
    GithubUnmappedAccount,
    OutboundEmail,
    OutboundTelegram,
    ScheduledRun,
    User,
)
from src.services import email_service, github_service, telegram_service, user_service
from src.worker import health, scheduler

from .db_schema_helpers import PATH as SCHEMA_PATH
from .db_schema_helpers import REPO as SCHEMA_REPO
from .db_schema_helpers import SHA as SCHEMA_SHA
from .db_schema_helpers import FakeGitHub, enable

URL = "/api/v1/github/status"
# Throwaway values; the test asserts none of them leaves the server.
SECRET = "status-test-secret-not-real-0123456789abcdef"
TOKEN = "ghp_statusTestTokenNotReal0123456789"
HOOK_ID = "424242"

NOW = datetime(2026, 11, 13, 12, 0, tzinfo=UTC)


@pytest.fixture
def heartbeat_path(tmp_path, monkeypatch) -> str:
    path = str(tmp_path / "worker.heartbeat")
    monkeypatch.setattr(settings, "WORKER_HEARTBEAT_PATH", path)
    return path


@pytest.fixture
def unconfigured(monkeypatch):
    for key in ("GITHUB_WEBHOOK_SECRET", "GITHUB_TOKEN", "GITHUB_HOOK_ID", "GITHUB_HOOK_SCOPE"):
        monkeypatch.setattr(settings, key, "")


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setattr(settings, "GITHUB_WEBHOOK_SECRET", SECRET)
    monkeypatch.setattr(settings, "GITHUB_TOKEN", TOKEN)
    monkeypatch.setattr(settings, "GITHUB_HOOK_ID", HOOK_ID)
    monkeypatch.setattr(settings, "GITHUB_HOOK_SCOPE", "org")


_n = iter(range(1, 100_000))


async def _delivery(
    *, event="pull_request", action="opened", status="done", received_at=NOW, **extra
) -> int:
    async with SessionLocal() as db:
        row = GithubDelivery(
            delivery_id=f"5a000000-0000-4000-8000-{next(_n):012d}",
            event=event,
            action=action,
            repo_full_name="ulbi-project-group-12/project-tracker",
            payload_json=None if status == "ignored" else "{}",
            received_at=received_at,
            status=status,
            **extra,
        )
        db.add(row)
        await db.commit()
        return row.id


async def _unmapped(login: str, gh_id: int, *, dismissed: bool = False) -> int:
    async with SessionLocal() as db:
        row = GithubUnmappedAccount(
            github_user_id=gh_id,
            login=login,
            first_seen=NOW,
            last_seen=NOW,
            dismissed_at=NOW if dismissed else None,
        )
        db.add(row)
        await db.commit()
        return row.id


# Throwaway outbox content; the tests assert none of it leaves the server (T-05.1-67).
RESEND_KEY = "re_statusTestKeyNotReal0123456789"
ADDRESS = "seeded.recipient@example.com"
SUBJECT = "Your sign-in link (status test)"
BODY = "status-test body with a secret link"


async def _outbound(*, status: str, at: datetime | None = None, to_email: str = ADDRESS) -> int:
    """One outbox row. `at` is when it was sent (`sent`) or finally failed (`failed`, which
    stores the failure time in `next_attempt_at`, like `email_service.fail`)."""
    at = at or datetime.now(UTC)
    async with SessionLocal() as db:
        row = OutboundEmail(
            kind="login_link",
            to_email=to_email,
            subject=SUBJECT,
            body_text=BODY if status == "pending" else None,
            body_html=f"<p>{BODY}</p>" if status == "pending" else None,
            status=status,
            attempts=0 if status == "pending" else 1,
            last_error="provider_rejected" if status == "failed" else None,
            idempotency_key=f"status-test-{next(_n)}",
            created_at=at - timedelta(minutes=1),
            next_attempt_at=at,
            sent_at=at if status == "sent" else None,
            provider_id="console" if status == "sent" else None,
        )
        db.add(row)
        await db.commit()
        return row.id


# ── Authorization ────────────────────────────────────────────────────────────────────────────


async def test_a_member_gets_403(client: AsyncClient, member_auth, heartbeat_path):
    r = await client.get(URL, headers=member_auth)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"


async def test_the_service_refuses_a_member_first(member: User):
    async with SessionLocal() as db:
        with pytest.raises(ForbiddenError):
            await github_service.status(db, actor=member, heartbeat=None, now=NOW)


# ── Configuration flags ──────────────────────────────────────────────────────────────────────


@pytest.mark.usefixtures("unconfigured")
async def test_nothing_configured_and_no_heartbeat(client: AsyncClient, lead_auth, heartbeat_path):
    r = await client.get(URL, headers=lead_auth)
    assert r.status_code == 200, r.text
    assert r.json() == {
        "org": settings.GITHUB_ORG,
        "webhook_configured": False,
        "token_configured": False,
        "sweep_configured": False,
        "worker": {"age_seconds": None, "last_tick_ok": None},
        "queue": {"pending": 0, "failed": 0},
        "unmapped_count": 0,
        "last_delivery": None,
        "email": {"backend": "console", "pending": 0, "sent_24h": 0, "failed_24h": 0},
        "telegram": {
            "enabled": False,
            "team_chat_bound": False,
            "pending": 0,
            "sent_24h": 0,
            "failed_24h": 0,
            "linked_users": 0,
        },
        "db_schema": {
            "enabled": False,
            "repo": None,
            "path": None,
            "branch": None,
            "page_path": "generated/db-schema",
            "pending": False,
            "requested_at": None,
            "checked_at": None,
            "outcome": None,
            "error": None,
            "commit_sha": None,
            "commit_at": None,
            "ok_at": None,
        },
    }


@pytest.mark.usefixtures("configured")
async def test_configured_flags_are_booleans_and_no_secret_leaves(
    client: AsyncClient, lead_auth, heartbeat_path, monkeypatch
):
    monkeypatch.setattr(settings, "RESEND_API_KEY", RESEND_KEY)
    await _outbound(status="pending", to_email=ADDRESS)
    r = await client.get(URL, headers=lead_auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["webhook_configured"], body["token_configured"], body["sweep_configured"]) == (
        True,
        True,
        True,
    )
    for value in (SECRET, TOKEN, HOOK_ID, heartbeat_path, "heartbeat", RESEND_KEY, ADDRESS):
        assert value not in r.text
    assert body["email"]["pending"] == 1
    assert "@" not in r.text  # no address of any outbox row, nor EMAIL_FROM
    assert SUBJECT not in r.text and BODY not in r.text


async def test_the_sweep_needs_the_token_and_both_hook_settings(
    client: AsyncClient, lead_auth, heartbeat_path, monkeypatch
):
    monkeypatch.setattr(settings, "GITHUB_TOKEN", TOKEN)
    monkeypatch.setattr(settings, "GITHUB_HOOK_ID", HOOK_ID)
    monkeypatch.setattr(settings, "GITHUB_HOOK_SCOPE", "")
    assert (await client.get(URL, headers=lead_auth)).json()["sweep_configured"] is False
    monkeypatch.setattr(settings, "GITHUB_HOOK_SCOPE", "org")
    monkeypatch.setattr(settings, "GITHUB_TOKEN", "")
    body = (await client.get(URL, headers=lead_auth)).json()
    assert (body["token_configured"], body["sweep_configured"]) == (False, False)


# ── Worker heartbeat ─────────────────────────────────────────────────────────────────────────


async def test_the_heartbeat_age_is_whole_seconds_from_the_file(lead: User, tmp_path):
    path = str(tmp_path / "hb")
    health.write_heartbeat(path, ok=False, now=NOW - timedelta(seconds=4, milliseconds=700))
    async with SessionLocal() as db:
        view = await github_service.status(
            db, actor=lead, heartbeat=health.read_heartbeat(path), now=NOW
        )
    assert (view.worker.age_seconds, view.worker.last_tick_ok) == (4, False)


async def test_a_heartbeat_from_the_future_is_age_zero(lead: User):
    beat = {"ts": (NOW + timedelta(seconds=3)).isoformat(), "last_tick_ok": True}
    async with SessionLocal() as db:
        view = await github_service.status(db, actor=lead, heartbeat=beat, now=NOW)
    assert (view.worker.age_seconds, view.worker.last_tick_ok) == (0, True)


async def test_an_unreadable_heartbeat_has_no_age(lead: User):
    async with SessionLocal() as db:
        view = await github_service.status(db, actor=lead, heartbeat={"ts": "garbage"}, now=NOW)
    assert view.worker.age_seconds is None


async def test_the_route_reads_the_heartbeat_file(client: AsyncClient, lead_auth, heartbeat_path):
    health.write_heartbeat(heartbeat_path, ok=True, now=datetime.now(UTC) - timedelta(seconds=4))
    worker = (await client.get(URL, headers=lead_auth)).json()["worker"]
    assert worker["last_tick_ok"] is True
    assert 4 <= worker["age_seconds"] <= 30  # whole seconds; slack for a loaded machine


async def test_a_heartbeat_file_without_valid_json_is_not_parsed(
    client: AsyncClient, lead_auth, heartbeat_path
):
    with open(heartbeat_path, "w", encoding="utf-8") as fh:
        json.dump(["not", "a", "dict"], fh)
    worker = (await client.get(URL, headers=lead_auth)).json()["worker"]
    assert worker == {"age_seconds": None, "last_tick_ok": None}


# ── Inbox and unmapped counts ────────────────────────────────────────────────────────────────


async def test_queue_counts_last_delivery_and_unmapped(
    client: AsyncClient, lead_auth, heartbeat_path
):
    await _delivery(status="pending", received_at=NOW - timedelta(minutes=5))
    await _delivery(status="pending", received_at=NOW - timedelta(minutes=4))
    await _delivery(status="failed", received_at=NOW - timedelta(minutes=3), error="boom")
    await _delivery(status="done", received_at=NOW - timedelta(minutes=2))
    await _delivery(event="ping", action=None, status="ignored", received_at=NOW)
    await _unmapped("stranger", 201)
    await _unmapped("other-stranger", 202)
    await _unmapped("gone", 203, dismissed=True)

    body = (await client.get(URL, headers=lead_auth)).json()
    assert body["queue"] == {"pending": 2, "failed": 1}
    assert body["unmapped_count"] == 2
    last = body["last_delivery"]
    assert (last["event"], last["action"]) == ("ping", None)  # a ping counts as a delivery
    assert datetime.fromisoformat(last["received_at"]) == NOW


# ── Mail outbox (05.1 D-13, gate answer 4, U33) ───────────────────────────────────────────────


async def test_the_lead_sees_the_backend_and_the_outbox_counts_of_the_last_24_hours(
    client: AsyncClient, lead_auth, heartbeat_path
):
    now = datetime.now(UTC)
    await _outbound(status="pending")
    await _outbound(status="sent", at=now - timedelta(hours=1))
    await _outbound(status="sent", at=now - timedelta(hours=30))  # older than 24 h
    await _outbound(status="failed", at=now - timedelta(hours=2))

    r = await client.get(URL, headers=lead_auth)
    assert r.status_code == 200, r.text
    assert r.json()["email"] == {
        "backend": "console",  # the development and test default (D-14)
        "pending": 1,
        "sent_24h": 1,
        "failed_24h": 1,
    }


async def test_a_disabled_backend_says_disabled(
    client: AsyncClient, lead_auth, heartbeat_path, monkeypatch
):
    monkeypatch.setattr(settings, "EMAIL_BACKEND", "disabled")
    await _outbound(status="pending")  # queued mail waits; the counts still show it (D-13)
    email = (await client.get(URL, headers=lead_auth)).json()["email"]
    assert (email["backend"], email["pending"]) == ("disabled", 1)


async def test_resend_with_a_key_says_resend(
    client: AsyncClient, lead_auth, heartbeat_path, monkeypatch
):
    # ENVIRONMENT stays development: production would also refuse the test JWT secret.
    monkeypatch.setattr(settings, "EMAIL_BACKEND", "resend")
    monkeypatch.setattr(settings, "RESEND_API_KEY", RESEND_KEY)
    r = await client.get(URL, headers=lead_auth)
    assert r.json()["email"]["backend"] == "resend"
    assert RESEND_KEY not in r.text


async def test_resend_without_a_key_says_disabled(
    client: AsyncClient, lead_auth, heartbeat_path, monkeypatch
):
    monkeypatch.setattr(settings, "EMAIL_BACKEND", "resend")
    monkeypatch.setattr(settings, "RESEND_API_KEY", "  ")
    assert (await client.get(URL, headers=lead_auth)).json()["email"]["backend"] == "disabled"


async def test_a_member_is_refused_before_any_outbox_count(
    client: AsyncClient, member_auth, heartbeat_path, monkeypatch
):
    async def _must_not_run(*_args, **_kwargs):
        raise AssertionError("outbox_counts ran before the lead check")

    monkeypatch.setattr(email_service, "outbox_counts", _must_not_run)
    r = await client.get(URL, headers=member_auth)
    assert (r.status_code, r.json()["code"]) == (403, "forbidden")


# ── Telegram (Phase 6, D-24, D-25, D-31) ─────────────────────────────────────────────────────

# Throwaway values; the tests assert none of them leaves the server (T-06-39).
TG_TOKEN = "123456789:statusTestBotTokenNotReal0123456789"
TEAM_CHAT_ID = -1009876543210
MEMBER_CHAT_ID = 777000111
TG_BODY = "status-test telegram body"


@pytest.fixture
def telegram_off(monkeypatch):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "")


@pytest.fixture
def telegram_on(monkeypatch):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", TG_TOKEN)


async def _tg_row(*, status: str, at: datetime, user_id: int | None = None) -> None:
    """One `dm` outbox row created at `at` (and sent then, when `sent`)."""
    async with SessionLocal() as db:
        db.add(
            OutboundTelegram(
                kind="dm",
                user_id=user_id,
                dedupe_key=f"status-test-{next(_n)}",
                body_html=TG_BODY,
                status=status,
                attempts=0 if status == "pending" else 1,
                not_before=at,
                last_error="http_400" if status == "failed" else None,
                created_at=at,
                sent_at=at if status == "sent" else None,
            )
        )
        await db.commit()


async def _tg_link(user_id: int, chat_id: int) -> None:
    async with SessionLocal() as db:
        u = await db.get(User, user_id)
        u.telegram_chat_id = chat_id
        u.telegram_username = f"tg_status_{user_id}"
        u.telegram_linked_at = NOW
        await db.commit()


async def _bind_team_chat(*, broken: bool = False) -> None:
    async with SessionLocal() as db:
        row = await telegram_service.state(db)
        row.team_chat_id = TEAM_CHAT_ID
        row.team_chat_title = "Status test team chat"
        row.team_bound_at = NOW
        row.team_last_error = telegram_service.BOT_REMOVED if broken else None
        await db.commit()


async def _system_user_with_a_chat() -> None:
    """The built-in `github` account, given a chat id it never has in practice, so the test
    proves `is_system` filters the count."""
    async with SessionLocal() as db:
        github = await user_service.github_system_user(db)
        github.telegram_chat_id = MEMBER_CHAT_ID + 2
        await db.commit()


def _chat_keys(value) -> list[str]:
    """Every key anywhere in the JSON that names a chat."""
    found: list[str] = []
    if isinstance(value, dict):
        for k, v in value.items():
            if "chat" in k.lower():
                found.append(k)
            found += _chat_keys(v)
    elif isinstance(value, list):
        for v in value:
            found += _chat_keys(v)
    return found


@pytest.mark.usefixtures("telegram_off")
async def test_telegram_is_off_by_default_with_zero_counts(
    client: AsyncClient, lead_auth, heartbeat_path
):
    r = await client.get(URL, headers=lead_auth)
    assert r.status_code == 200, r.text
    assert r.json()["telegram"] == {
        "enabled": False,
        "team_chat_bound": False,
        "pending": 0,
        "sent_24h": 0,
        "failed_24h": 0,
        "linked_users": 0,
    }


@pytest.mark.usefixtures("telegram_on")
async def test_telegram_counts_match_and_no_chat_id_token_username_or_body_leaves(
    client: AsyncClient, lead_auth, lead: User, member: User, mk_user, heartbeat_path
):
    now = datetime.now(UTC)
    await _bind_team_chat()
    await _tg_link(member.id, MEMBER_CHAT_ID)
    # Neither counts as linked: a deactivated user and the system account.
    gone = await mk_user("gone_tg", "Gone")
    await _tg_link(gone.id, MEMBER_CHAT_ID + 1)
    async with SessionLocal() as db:
        (await db.get(User, gone.id)).is_active = False
        await db.commit()
    await _system_user_with_a_chat()

    await _tg_row(status="pending", at=now, user_id=member.id)
    await _tg_row(status="sending", at=now - timedelta(minutes=1), user_id=member.id)
    await _tg_row(status="sent", at=now - timedelta(hours=1), user_id=member.id)
    await _tg_row(status="sent", at=now - timedelta(hours=30))  # older than 24 h
    await _tg_row(status="failed", at=now - timedelta(hours=2), user_id=member.id)
    await _tg_row(status="failed", at=now - timedelta(hours=30))  # older than 24 h
    await _tg_row(status="skipped", at=now)  # neither waiting, sent nor failed

    r = await client.get(URL, headers=lead_auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["telegram"] == {
        "enabled": True,
        "team_chat_bound": True,
        "pending": 2,
        "sent_24h": 1,
        "failed_24h": 1,
        "linked_users": 1,
    }
    assert _chat_keys(body) == ["team_chat_bound"]
    for value in (TG_TOKEN, str(TEAM_CHAT_ID), str(MEMBER_CHAT_ID), TG_BODY, "tg_status_"):
        assert value not in r.text
    assert "Status test team chat" not in r.text


@pytest.mark.usefixtures("telegram_on")
async def test_a_broken_team_chat_is_not_bound(client: AsyncClient, lead_auth, heartbeat_path):
    await _bind_team_chat(broken=True)
    tg = (await client.get(URL, headers=lead_auth)).json()["telegram"]
    assert (tg["enabled"], tg["team_chat_bound"]) == (True, False)


@pytest.mark.usefixtures("telegram_on")
async def test_a_member_is_refused_before_any_telegram_count(
    client: AsyncClient, member_auth, heartbeat_path, monkeypatch
):
    async def _must_not_run(*_args, **_kwargs):
        raise AssertionError("status_counts ran before the lead check")

    monkeypatch.setattr(telegram_service, "status_counts", _must_not_run)
    r = await client.get(URL, headers=member_auth)
    assert (r.status_code, r.json()["code"]) == (403, "forbidden")


# ── Scheduled jobs (D-07) ────────────────────────────────────────────────────────────────────

JOBS_URL = "/api/v1/system/jobs"


async def _run(job: str, period_key: str, status: str, *, started_at, attempts=1, error=None):
    async with SessionLocal() as db:
        db.add(
            ScheduledRun(
                job=job,
                period_key=period_key,
                status=status,
                started_at=started_at,
                finished_at=None if status == "running" else started_at + timedelta(seconds=2),
                attempts=attempts,
                error=error,
            )
        )
        await db.commit()


def _by_job(body: list[dict]) -> dict[str, dict]:
    return {row["job"]: row for row in body}


async def test_jobs_a_member_gets_403(client: AsyncClient, member_auth):
    r = await client.get(JOBS_URL, headers=member_auth)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"


@pytest.mark.usefixtures("unconfigured")
async def test_every_registered_job_is_listed_and_the_github_ones_are_off_without_a_token(
    client: AsyncClient, lead_auth
):
    r = await client.get(JOBS_URL, headers=lead_auth)
    assert r.status_code == 200, r.text
    jobs = _by_job(r.json())
    assert list(jobs) == [
        "friday_drafts",
        "daily_reminder",
        "meeting_notify",
        "prune",
        "github_reconcile",
        "github_delivery_sweep",
        "docs_sync",
        "db_schema_refresh",
        "pr_digest",  # Phase 12, hourly, listed last
    ]
    assert (jobs["friday_drafts"]["enabled"], jobs["friday_drafts"]["off_reason"]) == (True, None)
    assert (jobs["daily_reminder"]["enabled"], jobs["daily_reminder"]["off_reason"]) == (True, None)
    assert (jobs["prune"]["enabled"], jobs["prune"]["last_run"]) == (True, None)
    assert (jobs["github_reconcile"]["enabled"], jobs["github_reconcile"]["off_reason"]) == (
        False,
        "needs_token",
    )
    sweep = jobs["github_delivery_sweep"]
    assert (sweep["enabled"], sweep["off_reason"]) == (False, "needs_token_and_hook")


async def test_the_daily_reminder_shows_as_turned_off_by_its_setting(
    client: AsyncClient, lead_auth, monkeypatch
):
    monkeypatch.setattr(settings, "DAILY_REMINDER_ENABLED", False)
    jobs = _by_job((await client.get(JOBS_URL, headers=lead_auth)).json())
    reminder = jobs["daily_reminder"]
    assert (reminder["enabled"], reminder["off_reason"]) == (False, "turned_off")
    assert (jobs["friday_drafts"]["enabled"], jobs["friday_drafts"]["off_reason"]) == (True, None)


async def test_the_pr_digest_shows_as_turned_off_by_its_setting(
    client: AsyncClient, lead_auth, monkeypatch
):
    """Phase 12 (D-07, D-09): `PR_DIGEST_ENABLED` is the one switch, shown on the jobs view."""
    monkeypatch.setattr(settings, "PR_DIGEST_ENABLED", True)
    digest = _by_job((await client.get(JOBS_URL, headers=lead_auth)).json())["pr_digest"]
    assert (digest["enabled"], digest["off_reason"]) == (True, None)
    monkeypatch.setattr(settings, "PR_DIGEST_ENABLED", False)
    digest = _by_job((await client.get(JOBS_URL, headers=lead_auth)).json())["pr_digest"]
    assert (digest["enabled"], digest["off_reason"]) == (False, "turned_off")


async def test_the_db_schema_refresh_is_turned_off_by_an_empty_repo(client: AsyncClient, lead_auth):
    """The test default (conftest) leaves DB_SCHEMA_REPO empty: the job is listed, turned off."""
    schema = _by_job((await client.get(JOBS_URL, headers=lead_auth)).json())["db_schema_refresh"]
    assert (schema["enabled"], schema["off_reason"]) == (False, "turned_off")


@pytest.mark.usefixtures("unconfigured")
async def test_the_db_schema_refresh_needs_no_token(client: AsyncClient, lead_auth, monkeypatch):
    monkeypatch.setattr(settings, "DB_SCHEMA_REPO", "ulbi-project-group-12/planktonic")
    schema = _by_job((await client.get(JOBS_URL, headers=lead_auth)).json())["db_schema_refresh"]
    assert (schema["enabled"], schema["off_reason"]) == (True, None)


async def test_a_token_without_the_hook_turns_on_only_the_resync(
    client: AsyncClient, lead_auth, monkeypatch
):
    monkeypatch.setattr(settings, "GITHUB_TOKEN", TOKEN)
    monkeypatch.setattr(settings, "GITHUB_HOOK_ID", "")
    jobs = _by_job((await client.get(JOBS_URL, headers=lead_auth)).json())
    assert (jobs["github_reconcile"]["enabled"], jobs["github_reconcile"]["off_reason"]) == (
        True,
        None,
    )
    assert jobs["github_delivery_sweep"]["off_reason"] == "needs_token_and_hook"


@pytest.mark.usefixtures("configured")
async def test_the_last_run_of_each_job(client: AsyncClient, lead_auth):
    await _run("friday_drafts", "2026-W45", "done", started_at=NOW - timedelta(days=7))
    await _run("friday_drafts", "2026-W46", "done", started_at=NOW)
    await _run(
        "github_reconcile", "2026-11-13", "failed", started_at=NOW, attempts=2, error="x" * 900
    )
    await _run("github_delivery_sweep", "2026-11-13T12:00Z", "running", started_at=NOW)

    r = await client.get(JOBS_URL, headers=lead_auth)
    jobs = _by_job(r.json())
    friday = jobs["friday_drafts"]["last_run"]
    assert (friday["period_key"], friday["status"], friday["attempts"]) == ("2026-W46", "done", 1)
    assert datetime.fromisoformat(friday["finished_at"]) == NOW + timedelta(seconds=2)
    assert friday["error"] is None
    failed = jobs["github_reconcile"]["last_run"]
    assert (failed["status"], failed["attempts"]) == ("failed", 2)
    assert len(failed["error"]) <= 500
    running = jobs["github_delivery_sweep"]["last_run"]
    assert (running["status"], running["finished_at"]) == ("running", None)
    assert jobs["github_delivery_sweep"]["enabled"] is True
    for value in (SECRET, TOKEN, HOOK_ID):
        assert value not in r.text


# ── Recent deliveries (D-09) ─────────────────────────────────────────────────────────────────

DELIVERIES_URL = "/api/v1/github/deliveries"


async def test_deliveries_a_member_gets_403(client: AsyncClient, member_auth):
    r = await client.get(DELIVERIES_URL, headers=member_auth)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"


async def test_deliveries_newest_first_capped_at_20(client: AsyncClient, lead_auth):
    for i in range(22):
        await _delivery(received_at=NOW + timedelta(seconds=i))
    await _delivery(
        event="ping",
        action=None,
        status="ignored",
        received_at=NOW + timedelta(minutes=5),
    )
    await _delivery(
        status="failed",
        received_at=NOW + timedelta(minutes=4),
        attempts=3,
        error="boom",
        processed_at=NOW + timedelta(minutes=4, seconds=1),
    )
    r = await client.get(DELIVERIES_URL, headers=lead_auth)
    assert r.status_code == 200, r.text
    rows = r.json()
    assert len(rows) == 20
    times = [datetime.fromisoformat(row["received_at"]) for row in rows]
    assert times == sorted(times, reverse=True)
    ping, failed = rows[0], rows[1]
    assert set(ping) == {
        "delivery_id",
        "event",
        "action",
        "repo",
        "status",
        "received_at",
        "processed_at",
        "error",
    }  # never the payload
    assert isinstance(ping["delivery_id"], str)
    assert (ping["event"], ping["action"], ping["status"]) == ("ping", None, "ignored")
    assert ping["repo"] == "ulbi-project-group-12/project-tracker"
    assert (failed["status"], failed["error"]) == ("failed", "boom")
    assert failed["processed_at"] is not None


async def test_deliveries_limit_is_1_to_20(client: AsyncClient, lead_auth):
    for i in range(3):
        await _delivery(received_at=NOW + timedelta(seconds=i))
    assert len((await client.get(f"{DELIVERIES_URL}?limit=2", headers=lead_auth)).json()) == 2
    for bad in (0, 21):
        r = await client.get(f"{DELIVERIES_URL}?limit={bad}", headers=lead_auth)
        assert r.status_code == 422, r.text


async def test_no_deliveries_is_an_empty_list(client: AsyncClient, lead_auth):
    r = await client.get(DELIVERIES_URL, headers=lead_auth)
    assert (r.status_code, r.json()) == (200, [])


async def test_the_services_refuse_a_member_first(member: User):
    async with SessionLocal() as db:
        with pytest.raises(ForbiddenError):
            await github_service.job_states(db, actor=member, jobs=[])
        with pytest.raises(ForbiddenError):
            await github_service.recent_deliveries(db, actor=member, limit=20)


# ── The database schema page (Phase 11, D-07, D-16, DBV-03) ──────────────────────────────────

SCHEMA_RESYNC_URL = "/api/v1/github/schema/resync"
SCHEMA_TOKEN = "ghp_schemaStatusTokenNotReal0123456789"
SCHEMA_BLOCK_KEYS = {
    "enabled",
    "repo",
    "path",
    "branch",
    "page_path",
    "pending",
    "requested_at",
    "checked_at",
    "outcome",
    "error",
    "commit_sha",
    "commit_at",
    "ok_at",
}


@pytest.fixture
def schema_fake(monkeypatch) -> FakeGitHub:
    """The schema page on, GitHub served by the fake, and only the schema job registered, so the
    other jobs' work stays out of these tests."""
    gh = FakeGitHub()
    enable(monkeypatch, gh)
    monkeypatch.setattr(
        scheduler, "JOBS", {"db_schema_refresh": scheduler.JOBS["db_schema_refresh"]}
    )
    return gh


async def _run_worker_now():
    return await scheduler.run_due(SessionLocal, now=datetime.now(UTC), stop=asyncio.Event())


async def test_tracer_lead_resync_runs_a_check_and_status_shows_it(
    client: AsyncClient, lead_auth, heartbeat_path, schema_fake: FakeGitHub
):
    r = await client.post(SCHEMA_RESYNC_URL, headers=lead_auth)
    assert r.status_code == 202, r.text
    asked = r.json()
    assert set(asked) == SCHEMA_BLOCK_KEYS
    assert asked["pending"] is True
    assert asked["enabled"] is True
    assert asked["page_path"] == "generated/db-schema"
    assert (asked["repo"], asked["path"], asked["branch"]) == (SCHEMA_REPO, SCHEMA_PATH, None)
    assert asked["requested_at"] is not None
    assert schema_fake.requests == []  # the route only asks the worker

    outcomes = await _run_worker_now()
    # After 03:00 Moscow the nightly period runs first and handles the request; `r:1` still runs.
    assert ("r:1", "done") in [(o.period_key, o.status) for o in outcomes]

    block = (await client.get(URL, headers=lead_auth)).json()["db_schema"]
    assert block["pending"] is False
    assert block["outcome"] == "updated"
    assert block["commit_sha"] == SCHEMA_SHA
    assert block["checked_at"] is not None and block["ok_at"] is not None
    assert block["error"] is None


async def test_the_schema_block_is_off_with_an_empty_repo(
    client: AsyncClient, lead_auth, heartbeat_path
):
    assert settings.DB_SCHEMA_REPO == ""
    block = (await client.get(URL, headers=lead_auth)).json()["db_schema"]
    assert set(block) == SCHEMA_BLOCK_KEYS
    assert block["enabled"] is False
    assert block["page_path"] == "generated/db-schema"
    assert block["pending"] is False
    for key in SCHEMA_BLOCK_KEYS - {"enabled", "page_path", "pending"}:
        assert block[key] is None, key


async def test_a_failed_check_shows_its_code_and_no_token_or_url_leaves(
    client: AsyncClient, lead_auth, heartbeat_path, schema_fake: FakeGitHub, monkeypatch
):
    monkeypatch.setattr(settings, "GITHUB_TOKEN", SCHEMA_TOKEN)
    schema_fake.answer("commits", status=503, json={"message": "api.github.com is down"})
    assert (await client.post(SCHEMA_RESYNC_URL, headers=lead_auth)).status_code == 202
    await _run_worker_now()
    r = await client.get(URL, headers=lead_auth)
    block = r.json()["db_schema"]
    assert (block["pending"], block["outcome"], block["error"]) == (
        False,
        "error",
        "github_unavailable",
    )
    assert block["commit_sha"] is None and block["ok_at"] is None
    raw = r.text
    assert SCHEMA_TOKEN not in raw
    assert "api.github.com" not in raw
    assert "is down" not in raw
