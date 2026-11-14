"""Operator CLI (D-04, D-10, T-01-20): `create-user` and `reset-password` generate and print a
one-time temporary password, take no `--password`, and find users in any letter case.

Runs `python -m src.cli` as a subprocess against a temp file DB built by `alembic upgrade head`,
the way the operator runs it on the box.
"""

from __future__ import annotations

import os
import re
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from src.core.security import TEMP_PASSWORD_ALPHABET, hash_api_token, verify_password

API_ROOT = Path(__file__).resolve().parents[2]
_TEMP_RE = re.compile(r"^Temporary password \(shown once\): (\S+)$", re.MULTILINE)


def _env(tmp_path: Path) -> dict[str, str]:
    return {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(tmp_path),
        "ENVIRONMENT": "development",
        "JWT_SECRET": "cli-test-secret-" + "x" * 40,
        "DATABASE_URL": f"sqlite+aiosqlite:///{tmp_path / 'cli.db'}",
        "ATTACHMENTS_DIR": str(tmp_path / "attachments"),
        # Explicitly empty: a developer's api/.env must never send a CLI test to GitHub.
        "GITHUB_TOKEN": "",
        # The same for Telegram: the CLI only queues rows, but a test never inherits a real token.
        "TELEGRAM_BOT_TOKEN": "",
        # And for the DB schema page (Phase 11): its default repo would send a check to GitHub.
        "DB_SCHEMA_REPO": "",
    }


def _run(
    tmp_path: Path,
    *args: str,
    env: dict[str, str] | None = None,
    input: str | None = None,
) -> subprocess.CompletedProcess[str]:
    """`input` is fed to the process's stdin (import-tz --file -); None leaves stdin alone."""
    return subprocess.run(
        [sys.executable, *args],
        cwd=API_ROOT,
        env={**_env(tmp_path), **(env or {})},
        capture_output=True,
        text=True,
        timeout=120,
        input=input,
    )


def _cli(tmp_path: Path, *args: str, input: str | None = None) -> subprocess.CompletedProcess[str]:
    return _run(tmp_path, "-m", "src.cli", *args, input=input)


def _temp_from(stdout: str) -> str:
    match = _TEMP_RE.search(stdout)
    assert match, stdout
    temp = match.group(1)
    assert len(temp) == 16
    assert set(temp) <= set(TEMP_PASSWORD_ALPHABET)
    return temp


def _row(tmp_path: Path, username: str) -> tuple:
    with sqlite3.connect(tmp_path / "cli.db") as conn:
        return conn.execute(
            "SELECT id, username, role, must_change_password, token_version, password_hash "
            "FROM users WHERE lower(username) = lower(?)",
            (username,),
        ).fetchone()


@pytest.fixture
def db(tmp_path: Path) -> Path:
    r = _run(tmp_path, "-m", "alembic", "upgrade", "head")
    assert r.returncode == 0, r.stdout + r.stderr
    return tmp_path


def test_create_user_prints_a_temporary_password(db: Path):
    r = _cli(db, "create-user", "--username", "Bob", "--name", "Bob", "--role", "lead")
    assert r.returncode == 0, r.stdout + r.stderr
    assert re.search(r"^Created user #\d+: Bob \(lead\)$", r.stdout, re.MULTILINE), r.stdout
    temp = _temp_from(r.stdout)
    assert "change it" in r.stdout
    assert temp not in r.stderr

    _, username, role, must_change, _, pw_hash = _row(db, "bob")
    assert (username, role, must_change) == ("Bob", "lead", 1)
    assert pw_hash != temp
    assert verify_password(temp, pw_hash)


def test_create_user_defaults_to_member(db: Path):
    r = _cli(db, "create-user", "--username", "carol", "--name", "Carol")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "carol (member)" in r.stdout
    assert _row(db, "carol")[2] == "member"


def test_create_case_variant_fails_with_username_taken(db: Path):
    assert _cli(db, "create-user", "--username", "Bob", "--name", "Bob").returncode == 0
    r = _cli(db, "create-user", "--username", "bob", "--name", "Other Bob")
    assert r.returncode == 1
    assert "username_taken" in r.stderr
    assert "Traceback" not in r.stderr


def test_create_invalid_role_fails(db: Path):
    r = _cli(db, "create-user", "--username", "dave", "--name", "Dave", "--role", "admin")
    assert r.returncode == 1
    assert "role_invalid" in r.stderr


def test_reset_password_any_case_prints_new_temp(db: Path):
    created = _cli(db, "create-user", "--username", "Bob", "--name", "Bob", "--role", "lead")
    first = _temp_from(created.stdout)
    _, _, _, _, tv_before, _ = _row(db, "bob")

    r = _cli(db, "reset-password", "--username", "BOB")
    assert r.returncode == 0, r.stdout + r.stderr
    second = _temp_from(r.stdout)
    assert second != first

    _, _, _, must_change, tv_after, pw_hash = _row(db, "bob")
    assert must_change == 1
    assert tv_after == tv_before + 1
    assert verify_password(second, pw_hash)
    assert not verify_password(first, pw_hash)


def test_reset_unknown_user_fails(db: Path):
    r = _cli(db, "reset-password", "--username", "ghost")
    assert r.returncode == 1
    assert "not_found" in r.stderr


@pytest.mark.parametrize("command", ["create-user", "reset-password"])
def test_no_password_option(tmp_path: Path, command: str):
    r = _cli(tmp_path, command, "--help")
    assert r.returncode == 0, r.stderr
    assert "--password" not in r.stdout
    assert "-p" not in r.stdout.split()
    if command == "create-user":
        assert "--role" in r.stdout


def test_password_option_is_rejected(db: Path):
    r = _cli(db, "create-user", "--username", "eve", "--name", "Eve", "--password", "chosen-pw")
    assert r.returncode != 0
    assert _row(db, "eve") is None


# ── github-reconcile (D-22) ────────────────────────────────────────────────────────────────


def test_github_reconcile_without_a_token_recomputes_and_prints_the_counts(db: Path):
    r = _cli(db, "github-reconcile")
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.splitlines()[0].startswith("checked 0, moved 0, failed 0, recompute only")

    assert _cli(db, "seed").returncode == 0
    r = _cli(db, "github-reconcile", "--ticket", "UL-1")
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.startswith("checked 1, moved 0, failed 0, recompute only")


def test_github_reconcile_refuses_a_malformed_key(db: Path):
    r = _cli(db, "github-reconcile", "--ticket", "UL-x")
    assert r.returncode == 1
    assert "invalid_ticket_key" in r.stderr
    assert "Traceback" not in r.stderr


def test_github_reconcile_reports_a_missing_ticket(db: Path):
    r = _cli(db, "github-reconcile", "--ticket", "UL-999")
    assert r.returncode == 1
    assert "not_found" in r.stderr


async def test_github_reconcile_with_a_token_refetches_as_system(monkeypatch, lead, bob):
    """In process, on the test DB, with the fake GitHub of the resync tests."""
    import httpx

    from src import cli
    from src.integrations.github_client import GitHubClient

    from .test_github_development import _ticket
    from .test_github_reconcile import (
        SHA,
        TOKEN,
        FakeGitHub,
        _bobs_ready_pr,
        _mapped_bob,
        _moves,
        _status,
        rest_pull,
    )

    await _mapped_bob(bob)
    a = await _ticket(lead)
    await _bobs_ready_pr(a, 7, ref=f"feat/UL-{a}-w", draft=True, head_sha=SHA)
    fake = FakeGitHub()
    fake.pulls[7] = rest_pull(7, f"feat/UL-{a}-w")
    monkeypatch.setattr(
        cli,
        "_github_client",
        lambda: GitHubClient.maybe(
            type("S", (), {"GITHUB_TOKEN": TOKEN})(), transport=httpx.MockTransport(fake)
        ),
    )

    result = await cli._github_reconcile(f"UL-{a}")

    assert cli._reconcile_lines(result) == [
        "checked 1, moved 1, failed 0",
        f"  UL-{a}: TODO -> IN_REVIEW",
    ]
    assert await _status(a) == "IN_REVIEW"
    (move,) = await _moves(a)
    assert move.actor_id == bob.id  # credited to the PR author even though SYSTEM ran it


_TOKEN_RE = re.compile(
    r"^API token #(\d+) 'smoke' for (\S+) \(shown once\): (skut_\S+)$", re.MULTILINE
)


def _token_row(tmp_path: Path, token_id: int) -> tuple:
    with sqlite3.connect(tmp_path / "cli.db") as conn:
        return conn.execute(
            "SELECT user_id, name, token_hash, revoked_at FROM api_tokens WHERE id = ?",
            (token_id,),
        ).fetchone()


def _activate(tmp_path: Path, username: str) -> None:
    with sqlite3.connect(tmp_path / "cli.db") as conn:
        conn.execute(
            "UPDATE users SET must_change_password = 0 WHERE lower(username) = lower(?)",
            (username,),
        )


def test_create_api_token_prints_it_once_and_stores_only_the_hash(db: Path):
    assert _cli(db, "create-user", "-u", "andrew", "-n", "Andrew", "-r", "lead").returncode == 0
    _activate(db, "andrew")
    r = _cli(db, "create-api-token", "-u", "ANDREW", "-n", "smoke")
    assert r.returncode == 0, r.stderr
    match = _TOKEN_RE.search(r.stdout)
    assert match, r.stdout
    token_id, username, raw = int(match.group(1)), match.group(2), match.group(3)
    assert username == "andrew"
    user_id, name, token_hash, revoked_at = _token_row(db, token_id)
    assert name == "smoke" and revoked_at is None
    assert token_hash == hash_api_token(raw) and raw not in token_hash
    assert user_id == _row(db, "andrew")[0]

    r = _cli(db, "revoke-api-token", "--id", str(token_id))
    assert r.returncode == 0 and "revoked" in r.stdout
    assert _token_row(db, token_id)[3] is not None
    # idempotent
    assert _cli(db, "revoke-api-token", "--id", str(token_id)).returncode == 0


def test_create_api_token_refuses_pending_unknown_and_system_accounts(db: Path):
    assert _cli(db, "create-user", "-u", "petra", "-n", "Petra").returncode == 0
    r = _cli(db, "create-api-token", "-u", "petra", "-n", "smoke")
    assert r.returncode == 1 and "password_change_required" in r.stderr
    r = _cli(db, "create-api-token", "-u", "nobody", "-n", "smoke")
    assert r.returncode == 1 and "not_found" in r.stderr
    r = _cli(db, "create-api-token", "-u", "github", "-n", "smoke")
    assert r.returncode == 1 and ("system_user" in r.stderr or "not_found" in r.stderr)
    assert _cli(db, "revoke-api-token", "--id", "999").returncode == 1


# ── telegram-test (A31): one test DM to a linked account, CLI only ──────────

TG_TOKEN = "123456:TEST_ONLY_not_a_real_token_xxxxxxxxxxxx"
TG_CHAT = 987654321
TG_QUEUED = "Queued a Telegram test message for {u}. The worker sends it within a few seconds.\n"


def _msk_hour(offset: int = 0) -> int:
    return (datetime.now(ZoneInfo("Europe/Moscow")).hour + offset) % 24


def _tg(
    tmp_path: Path, *args: str, token: str = TG_TOKEN, quiet: str | None = None
) -> subprocess.CompletedProcess[str]:
    """Run the CLI with Telegram on. `quiet` is TELEGRAM_QUIET_HOURS; by default a window that
    does not hold the current Moscow hour, so the run never depends on the time of day."""
    if quiet is None:
        quiet = f"{_msk_hour(2)}-{_msk_hour(3)}"
    return _run(
        tmp_path,
        "-m",
        "src.cli",
        *args,
        env={
            "TELEGRAM_BOT_TOKEN": token,
            "TELEGRAM_QUIET_HOURS": quiet,
            "TEAM_TZ": "Europe/Moscow",
        },
    )


def _sql(tmp_path: Path, sql: str, *params) -> list[tuple]:
    with sqlite3.connect(tmp_path / "cli.db") as conn:
        return conn.execute(sql, params).fetchall()


def _link_row(tmp_path: Path, username: str, chat_id: int, **cols) -> None:
    fields = {"telegram_chat_id": chat_id, "telegram_notify": 1, **cols}
    sets = ", ".join(f"{k} = ?" for k in fields)
    _sql(
        tmp_path,
        f"UPDATE users SET {sets} WHERE lower(username) = lower(?)",
        *fields.values(),
        username,
    )


def _outbound(tmp_path: Path) -> list[tuple]:
    return _sql(
        tmp_path,
        "SELECT kind, user_id, notification_id, dedupe_key, body_html, status, attempts "
        "FROM outbound_telegram ORDER BY id",
    )


def _no_secrets(r: subprocess.CompletedProcess[str], *chat_ids: int) -> None:
    out = r.stdout + r.stderr
    assert TG_TOKEN not in out
    for chat_id in chat_ids:
        assert str(chat_id) not in out


def test_telegram_test_queues_one_plain_dm_for_a_linked_member(db: Path):
    assert _cli(db, "create-user", "-u", "mira", "-n", "Mira").returncode == 0
    _activate(db, "mira")
    _link_row(db, "mira", TG_CHAT)
    r = _tg(db, "telegram-test", "--username", "MIRA")
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout == TG_QUEUED.format(u="mira")
    _no_secrets(r, TG_CHAT)
    (row,) = _outbound(db)
    kind, user_id, notification_id, dedupe_key, body, status, attempts = row
    assert (kind, user_id, notification_id, status, attempts) == (
        "dm",
        _row(db, "mira")[0],
        None,
        "pending",
        0,
    )
    assert re.fullmatch(r"t:[0-9a-f]{32}", dedupe_key), dedupe_key
    assert body == "Test message from Ulbi Tracker. Telegram notifications work."
    assert _sql(db, "SELECT count(*) FROM notifications") == [(0,)]  # no bell notice

    # Every run is a new message (a random dedupe key), never folded into the last one.
    assert _tg(db, "telegram-test", "-u", "mira").returncode == 0
    keys = [r[3] for r in _outbound(db)]
    assert len(keys) == 2 and keys[0] != keys[1]


def test_telegram_test_inside_the_quiet_hours_says_when_the_message_goes(db: Path):
    """deploy WR-09: inside the quiet hours the message waits; the CLI says so and names the
    window (its label) and the time it goes out, instead of "within a few seconds"."""
    assert _cli(db, "create-user", "-u", "mira", "-n", "Mira").returncode == 0
    _activate(db, "mira")
    _link_row(db, "mira", TG_CHAT)
    start, end = _msk_hour(0), _msk_hour(2)
    if datetime.now(ZoneInfo("Europe/Moscow")).minute == 59:
        start = _msk_hour(1)  # never on the edge of the window
    r = _tg(db, "telegram-test", "-u", "mira", quiet=f"{start}-{end}")
    assert r.returncode == 0, r.stdout + r.stderr
    label = f"{start:02d}:00\u2013{end:02d}:00 Moscow time"
    assert r.stdout == (
        f"Queued a Telegram test message for mira. Quiet hours are on ({label}): the message "
        f"waits until they end and goes out at {end:02d}:00.\n"
    )
    _no_secrets(r, TG_CHAT)
    assert len(_outbound(db)) == 1


def test_telegram_test_within_a_minute_of_the_last_dm_says_when_it_goes(db: Path):
    assert _cli(db, "create-user", "-u", "mira", "-n", "Mira").returncode == 0
    _activate(db, "mira")
    _link_row(db, "mira", TG_CHAT)
    (uid,) = _row(db, "mira")[:1]
    sent = datetime.now(UTC).replace(microsecond=0)
    _sql(
        db,
        "INSERT INTO outbound_telegram (kind, user_id, dedupe_key, status, attempts, not_before, "
        "created_at, sent_at) VALUES ('dm', ?, 'n:1', 'sent', 1, ?, ?, ?)",
        uid,
        *[sent.strftime("%Y-%m-%d %H:%M:%S.%f")] * 3,
    )
    r = _tg(db, "telegram-test", "-u", "mira")
    assert r.returncode == 0, r.stdout + r.stderr
    at = (sent + timedelta(seconds=60)).astimezone(ZoneInfo("Europe/Moscow")).strftime("%H:%M")
    assert r.stdout == (
        f"Queued a Telegram test message for mira. At most one message a minute: it goes out "
        f"at {at}.\n"
    )


def test_telegram_test_refuses_accounts_that_cannot_get_dms(db: Path):
    for username in ("nolink", "gone", "quiet"):
        assert _cli(db, "create-user", "-u", username, "-n", username.title()).returncode == 0
        _activate(db, username)
    _link_row(db, "gone", TG_CHAT, is_active=0)
    _link_row(db, "quiet", TG_CHAT + 1, telegram_notify=0)
    _link_row(db, "github", TG_CHAT + 2)
    for username, code in (
        ("nobody", "not_found"),
        ("nolink", "telegram_not_linked"),
        ("gone", "account_deactivated"),
        ("quiet", "telegram_dms_off"),
        ("github", "system_user"),
    ):
        r = _tg(db, "telegram-test", "-u", username)
        assert r.returncode == 1, (username, r.stdout, r.stderr)
        assert f"(code: {code})" in r.stderr, (username, r.stderr)
        assert len(r.stderr.strip().splitlines()) == 1, r.stderr
        assert r.stdout == ""
        _no_secrets(r, TG_CHAT, TG_CHAT + 1, TG_CHAT + 2)
    assert _outbound(db) == []


def test_telegram_test_with_telegram_off_queues_nothing(db: Path):
    assert _cli(db, "create-user", "-u", "mira", "-n", "Mira").returncode == 0
    _activate(db, "mira")
    _link_row(db, "mira", TG_CHAT)
    r = _tg(db, "telegram-test", "-u", "mira", token="")
    assert r.returncode == 1
    assert r.stderr.strip() == "error: Telegram is off: set TELEGRAM_BOT_TOKEN first"
    assert _outbound(db) == []


async def test_telegram_test_dm_reaches_the_chat_on_the_next_worker_tick(
    monkeypatch, tmp_path, member
):
    """In process, on the test DB: the queued row is an ordinary DM row for the sender."""
    from src.core.config import settings
    from src.core.db import SessionLocal
    from src.models import Notification, OutboundTelegram, User
    from src.services import telegram_outbox_service
    from src.worker import telegram as tg_worker
    from src.worker import telegram_outbox as tg_outbox

    from .telegram_helpers import FAKE_TOKEN, FakeBotApi
    from .test_telegram_outbox import MEMBER_CHAT, NOW, link, seed_state, tick

    monkeypatch.setattr(tg_worker, "_webhook_cleared", False)
    monkeypatch.setattr(tg_worker, "_getme_at", None)
    monkeypatch.setattr(tg_outbox, "_hold_until", None)
    monkeypatch.setattr(settings, "WORKER_HEARTBEAT_PATH", str(tmp_path / "worker.heartbeat"))
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", FAKE_TOKEN)
    await seed_state()
    await link(member, MEMBER_CHAT)
    async with SessionLocal() as db:
        user = await db.get(User, member.id)
        await telegram_outbox_service.queue_test_dm(db, user=user, now=NOW)
        await db.commit()

    api = FakeBotApi()
    await tick(api, now=NOW)

    (msg,) = api.sent_to(MEMBER_CHAT)
    assert msg["text"] == "Test message from Ulbi Tracker. Telegram notifications work."
    async with SessionLocal() as db:
        (row,) = (await db.execute(select(OutboundTelegram))).scalars().all()
        assert (row.status, row.notification_id, row.body_html) == ("sent", None, None)
        assert (await db.execute(select(Notification.id))).first() is None


@pytest.mark.parametrize(
    ("now_msk", "due_msk", "reason"),
    [
        # R2-IN-09: the last DM went at 21:59; the interval pushes the test into the quiet
        # hours, so it goes at 09:00 because of them, not because of the interval.
        ("2026-11-11 21:59:30", "2026-11-12 09:00:00", "Quiet hours are on"),
        ("2026-11-11 23:10:00", "2026-11-12 09:00:00", "Quiet hours are on"),
        ("2026-11-11 12:00:00", "2026-11-11 12:00:40", "At most one message a minute"),
        ("2026-11-11 08:59:30", "2026-11-11 09:00:10", "At most one message a minute"),
    ],
)
def test_telegram_test_names_the_reason_the_message_waits(
    now_msk, due_msk, reason, monkeypatch: pytest.MonkeyPatch
):
    from src import cli
    from src.core.config import settings

    monkeypatch.setattr(settings, "TELEGRAM_QUIET_HOURS", "22-09")
    monkeypatch.setattr(settings, "TEAM_TZ", "Europe/Moscow")
    msk = ZoneInfo("Europe/Moscow")
    now, due = (
        datetime.fromisoformat(v).replace(tzinfo=msk).astimezone(UTC) for v in (now_msk, due_msk)
    )
    message = cli._telegram_test_message("mira", now, due)
    assert reason in message, message
    assert due.astimezone(msk).strftime("%H:%M") in message


# --- db-schema-preview (Phase 11, D-17): the generated page for a local file, no DB, no network ---

PRISMA_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "prisma"


def test_db_schema_preview_prints_the_page_for_the_fixture(tmp_path: Path):
    """The tracer: parse → render → print for the fixture schema."""
    out = _cli(
        tmp_path, "db-schema-preview", "--file", str(PRISMA_FIXTURES / "planktonic_sample.prisma")
    )
    assert out.returncode == 0, out.stderr
    page = out.stdout
    assert page.startswith("# Database schema (local file)\n")
    assert page.count("```mermaid\nerDiagram\n") == 1
    assert '    "User" {' in page
    assert '"User" ||--o{ "Session" : "user"' in page
    user = page.index("### User\n")
    assert page.index("| Field | Type | Null | Attributes | Description |", user) > user
    assert not (tmp_path / "cli.db").exists()  # no database was opened


def test_db_schema_preview_of_an_empty_schema_says_no_models(tmp_path: Path):
    out = _cli(tmp_path, "db-schema-preview", "--file", str(PRISMA_FIXTURES / "empty.prisma"))
    assert out.returncode == 0, out.stderr
    assert "No models yet in `empty.prisma`." in out.stdout
    assert "```mermaid" not in out.stdout


def _refused(out: subprocess.CompletedProcess[str], needle: str) -> None:
    assert out.returncode == 1
    assert out.stdout == ""  # no Markdown, so no `#` heading either
    lines = out.stderr.strip().splitlines()
    assert len(lines) == 1, out.stderr
    assert needle in lines[0]
    assert lines[0].startswith("db-schema-preview: ")


def test_db_schema_preview_refuses_a_file_over_512_kb(tmp_path: Path):
    big = tmp_path / "big.prisma"
    big.write_bytes(b"/" * (512 * 1024 + 1))
    _refused(_cli(tmp_path, "db-schema-preview", "--file", str(big)), "too large")


def test_db_schema_preview_accepts_a_file_of_exactly_512_kb(tmp_path: Path):
    edge = tmp_path / "edge.prisma"
    edge.write_bytes(b"/" * (512 * 1024))
    out = _cli(tmp_path, "db-schema-preview", "--file", str(edge))
    assert out.returncode == 0, out.stderr
    assert "No models yet in `edge.prisma`." in out.stdout


def test_db_schema_preview_refuses_a_file_that_is_not_utf8(tmp_path: Path):
    bad = tmp_path / "bad.prisma"
    bad.write_bytes(b"model A {\n  id Int @id\n}\n\xff\xfe\n")
    _refused(_cli(tmp_path, "db-schema-preview", "--file", str(bad)), "UTF-8")


def test_db_schema_preview_refuses_a_missing_file(tmp_path: Path):
    _refused(
        _cli(tmp_path, "db-schema-preview", "--file", str(tmp_path / "nope.prisma")), "not found"
    )


# --- db-schema-refresh (Phase 11, D-17): one check now, or the page from a local file ---


def _generated_pages(tmp_path: Path) -> list[tuple]:
    with sqlite3.connect(tmp_path / "cli.db") as conn:
        return conn.execute(
            "SELECT path, source, current_version FROM doc_pages WHERE source = 'generated'"
        ).fetchall()


def test_db_schema_refresh_writes_the_page_from_a_local_file(db: Path):
    sample = str(PRISMA_FIXTURES / "planktonic_sample.prisma")
    out = _cli(db, "db-schema-refresh", "--file", sample)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "db-schema-refresh: updated from planktonic_sample.prisma"
    assert _generated_pages(db) == [("generated/db-schema", "generated", 1)]
    again = _cli(db, "db-schema-refresh", "--file", sample)
    assert again.returncode == 0, again.stderr
    assert again.stdout.strip() == "db-schema-refresh: unchanged from planktonic_sample.prisma"
    assert _generated_pages(db) == [("generated/db-schema", "generated", 1)]
    with sqlite3.connect(db / "cli.db") as conn:
        state = conn.execute(
            "SELECT outcome, source_key, commit_sha, generator_version FROM db_schema_state"
        ).fetchone()
    assert state == ("unchanged", "file", None, None)


def test_db_schema_refresh_file_is_refused_in_production(db: Path):
    out = _run(
        db,
        "-m",
        "src.cli",
        "db-schema-refresh",
        "--file",
        str(PRISMA_FIXTURES / "planktonic_sample.prisma"),
        env={"ENVIRONMENT": "production"},
    )
    assert out.returncode == 1, (out.stdout, out.stderr)
    assert "refuses to run in production" in out.stderr
    assert _generated_pages(db) == []


def test_db_schema_refresh_file_checks_size_and_utf8(db: Path):
    big = db / "big.prisma"
    big.write_bytes(b"/" * (512 * 1024 + 1))
    out = _cli(db, "db-schema-refresh", "--file", str(big))
    assert (out.returncode, out.stdout) == (1, "")
    assert "too large" in out.stderr
    bad = db / "bad.prisma"
    bad.write_bytes(b"model A {}\n\xff\n")
    out = _cli(db, "db-schema-refresh", "--file", str(bad))
    assert (out.returncode, out.stdout) == (1, "")
    assert "UTF-8" in out.stderr
    assert _generated_pages(db) == []


def test_db_schema_refresh_is_off_without_a_repo(db: Path):
    out = _cli(db, "db-schema-refresh")
    assert out.returncode == 1
    assert "db-schema-refresh: off (DB_SCHEMA_REPO is empty)" in out.stderr


async def test_db_schema_refresh_runs_one_check_in_process(monkeypatch: pytest.MonkeyPatch):
    import httpx

    from src import cli
    from src.core.config import settings
    from src.integrations.github_client import GitHubClient
    from src.services import db_schema_service

    from .db_schema_helpers import FakeGitHub, enable

    fake = FakeGitHub()
    enable(monkeypatch, fake)
    monkeypatch.setattr(
        cli,
        "_public_github_client",
        lambda: GitHubClient.public(settings, transport=httpx.MockTransport(fake)),
    )
    assert await cli._db_schema_refresh() == "updated"
    assert fake.routes() == ["commits", "contents"]

    fake.reset()
    fake.answer("commits", status=404, json={"message": "Not Found"})
    with pytest.raises(db_schema_service.DbSchemaRefreshError) as info:
        await cli._db_schema_refresh()
    assert info.value.code == "schema_not_found"


def test_db_schema_refresh_prints_the_failure_code_and_exits_1(monkeypatch: pytest.MonkeyPatch):
    from typer.testing import CliRunner

    from src import cli
    from src.core.config import settings
    from src.services import db_schema_service

    async def _failing() -> str:
        raise db_schema_service.DbSchemaRefreshError("schema_not_found")

    monkeypatch.setattr(settings, "DB_SCHEMA_REPO", "ulbi-project-group-12/planktonic")
    monkeypatch.setattr(cli, "_db_schema_refresh", _failing)
    result = CliRunner().invoke(cli.app, ["db-schema-refresh"])
    assert result.exit_code == 1
    assert "db-schema-refresh: failed: schema_not_found" in result.output
