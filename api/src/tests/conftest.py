"""Shared fixtures. Point the app at an in-memory sqlite DB and build the schema + FTS5 once per session.

If you add a new table, remember to add it to the truncate list in `_truncate` below so tests stay isolated.

We use a *shared* in-memory DB (via `cache=shared`) so the fixture DDL and the request handlers
see the same data. Without it, each aiosqlite connection would get its own empty `:memory:`.
"""

from __future__ import annotations

import asyncio
import os
import zoneinfo
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# IMPORTANT: set env BEFORE src.* imports. Use assignment (not setdefault) because the
# docker-compose env_file already pre-populates these in the container — we need to override.
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///file::memory:?cache=shared&uri=true"
os.environ["ATTACHMENTS_DIR"] = str(Path.cwd() / "_test_attachments")
os.environ["JWT_SECRET"] = "test-secret-please-ignore-and-it-is-long-enough-32bytes"
os.environ["MAX_UPLOAD_SIZE_BYTES"] = "26214400"
# slowapi — loosen login rate limit during tests (the prod default of 5/min is too tight for a suite)
os.environ["LOGIN_RATE_LIMIT"] = "1000/minute"
os.environ["LOGIN_GLOBAL_RATE_LIMIT"] = "100000/minute"
# The email-link answer floor (WR-03) would add 0.3 s to every request; one test sets it back.
os.environ["EMAIL_LINK_MIN_RESPONSE_SECONDS"] = "0"
# The per-client PATCH /users limit (WR-01): the suite edits profiles far more often than people.
os.environ["PROFILE_PATCH_RATE_LIMIT"] = "100000/minute"
# The DB schema page (Phase 11) is off: tests never call GitHub. A test turns it on with
# monkeypatch (`db_schema_helpers.enable`), on a fake GitHub.
os.environ["DB_SCHEMA_REPO"] = ""

from src.core.db import SessionLocal, engine, make_engine
from src.core.security import hash_password
from src.main import app
from src.models import Base, User

# Zone rules only from the pinned `tzdata` wheel, as in the image (`PYTHONTZPATH=""`, R1 IN-02),
# never the host's zone files (macOS here, the runner's in CI). No app module keeps a `ZoneInfo`
# from its import, so emptying the path and the cache here covers every zone a test reads.
zoneinfo.reset_tzpath(to=())
zoneinfo.ZoneInfo.clear_cache()


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


_FTS_DDL = [
    "CREATE VIRTUAL TABLE IF NOT EXISTS tickets_fts USING fts5("
    "title, body_md, content='tickets', content_rowid='id', tokenize='porter unicode61')",
    "CREATE VIRTUAL TABLE IF NOT EXISTS comments_fts USING fts5("
    "body_md, content='comments', content_rowid='id', tokenize='porter unicode61')",
    """CREATE TRIGGER IF NOT EXISTS tickets_ai AFTER INSERT ON tickets BEGIN
         INSERT INTO tickets_fts(rowid, title, body_md) VALUES (new.id, new.title, new.body_md);
       END""",
    """CREATE TRIGGER IF NOT EXISTS tickets_ad AFTER DELETE ON tickets BEGIN
         INSERT INTO tickets_fts(tickets_fts, rowid, title, body_md)
         VALUES ('delete', old.id, old.title, old.body_md);
       END""",
    """CREATE TRIGGER IF NOT EXISTS tickets_au AFTER UPDATE ON tickets BEGIN
         INSERT INTO tickets_fts(tickets_fts, rowid, title, body_md)
         VALUES ('delete', old.id, old.title, old.body_md);
         INSERT INTO tickets_fts(rowid, title, body_md) VALUES (new.id, new.title, new.body_md);
       END""",
    """CREATE TRIGGER IF NOT EXISTS comments_ai AFTER INSERT ON comments BEGIN
         INSERT INTO comments_fts(rowid, body_md) VALUES (new.id, new.body_md);
       END""",
    """CREATE TRIGGER IF NOT EXISTS comments_ad AFTER DELETE ON comments BEGIN
         INSERT INTO comments_fts(comments_fts, rowid, body_md)
         VALUES ('delete', old.id, old.body_md);
       END""",
    """CREATE TRIGGER IF NOT EXISTS comments_au AFTER UPDATE ON comments BEGIN
         INSERT INTO comments_fts(comments_fts, rowid, body_md)
         VALUES ('delete', old.id, old.body_md);
         INSERT INTO comments_fts(rowid, body_md) VALUES (new.id, new.body_md);
       END""",
    # Migrations 0013 + 0014: the docs section indexes, the same external-content shape as
    # tickets_fts. doc_sections_fts is unstemmed since 0014 (prefix search on partly typed words,
    # WR-01); doc_sections_stem_fts (0014, R2 WR-02) stems with porter for whole inflected words.
    "CREATE VIRTUAL TABLE IF NOT EXISTS doc_sections_fts USING fts5("
    "heading, text, content='doc_sections', content_rowid='id', "
    "tokenize='unicode61 remove_diacritics 2')",
    """CREATE TRIGGER IF NOT EXISTS doc_sections_ai AFTER INSERT ON doc_sections BEGIN
         INSERT INTO doc_sections_fts(rowid, heading, text) VALUES (new.id, new.heading, new.text);
       END""",
    """CREATE TRIGGER IF NOT EXISTS doc_sections_ad AFTER DELETE ON doc_sections BEGIN
         INSERT INTO doc_sections_fts(doc_sections_fts, rowid, heading, text)
         VALUES ('delete', old.id, old.heading, old.text);
       END""",
    """CREATE TRIGGER IF NOT EXISTS doc_sections_au AFTER UPDATE ON doc_sections BEGIN
         INSERT INTO doc_sections_fts(doc_sections_fts, rowid, heading, text)
         VALUES ('delete', old.id, old.heading, old.text);
         INSERT INTO doc_sections_fts(rowid, heading, text) VALUES (new.id, new.heading, new.text);
       END""",
    "CREATE VIRTUAL TABLE IF NOT EXISTS doc_sections_stem_fts USING fts5("
    "heading, text, content='doc_sections', content_rowid='id', "
    "tokenize='porter unicode61 remove_diacritics 2')",
    """CREATE TRIGGER IF NOT EXISTS doc_sections_stem_ai AFTER INSERT ON doc_sections BEGIN
         INSERT INTO doc_sections_stem_fts(rowid, heading, text)
         VALUES (new.id, new.heading, new.text);
       END""",
    """CREATE TRIGGER IF NOT EXISTS doc_sections_stem_ad AFTER DELETE ON doc_sections BEGIN
         INSERT INTO doc_sections_stem_fts(doc_sections_stem_fts, rowid, heading, text)
         VALUES ('delete', old.id, old.heading, old.text);
       END""",
    """CREATE TRIGGER IF NOT EXISTS doc_sections_stem_au AFTER UPDATE ON doc_sections BEGIN
         INSERT INTO doc_sections_stem_fts(doc_sections_stem_fts, rowid, heading, text)
         VALUES ('delete', old.id, old.heading, old.text);
         INSERT INTO doc_sections_stem_fts(rowid, heading, text)
         VALUES (new.id, new.heading, new.text);
       END""",
]

# Migration 0011's, 0013's, the flow migration's (5.4) and the calendar migration's (7)
# append-only triggers (ADR 0005
# follow-up: a trigger added by a migration is mirrored here). `_truncate` drops them around its DELETEs and re-creates them.
_APPEND_ONLY_TRIGGERS = (
    "weekly_report_submissions_no_update",
    "weekly_report_submissions_no_delete",
    "doc_page_versions_no_update",
    "doc_page_versions_no_delete",
    "team_settings_changes_no_update",
    "team_settings_changes_no_delete",
    "meeting_changes_no_update",
    "meeting_changes_no_delete",
)
_APPEND_ONLY_DDL = [
    "CREATE TRIGGER IF NOT EXISTS weekly_report_submissions_no_update "
    "BEFORE UPDATE ON weekly_report_submissions "
    "BEGIN SELECT RAISE(ABORT, 'weekly_report_submissions is append-only'); END;",
    "CREATE TRIGGER IF NOT EXISTS weekly_report_submissions_no_delete "
    "BEFORE DELETE ON weekly_report_submissions "
    "BEGIN SELECT RAISE(ABORT, 'weekly_report_submissions is append-only'); END;",
    "CREATE TRIGGER IF NOT EXISTS doc_page_versions_no_update "
    "BEFORE UPDATE ON doc_page_versions "
    "BEGIN SELECT RAISE(ABORT, 'doc_page_versions is append-only'); END;",
    "CREATE TRIGGER IF NOT EXISTS doc_page_versions_no_delete "
    "BEFORE DELETE ON doc_page_versions "
    "BEGIN SELECT RAISE(ABORT, 'doc_page_versions is append-only'); END;",
    "CREATE TRIGGER IF NOT EXISTS team_settings_changes_no_update "
    "BEFORE UPDATE ON team_settings_changes "
    "BEGIN SELECT RAISE(ABORT, 'team_settings_changes is append-only'); END;",
    "CREATE TRIGGER IF NOT EXISTS team_settings_changes_no_delete "
    "BEFORE DELETE ON team_settings_changes "
    "BEGIN SELECT RAISE(ABORT, 'team_settings_changes is append-only'); END;",
    "CREATE TRIGGER IF NOT EXISTS meeting_changes_no_update "
    "BEFORE UPDATE ON meeting_changes "
    "BEGIN SELECT RAISE(ABORT, 'meeting_changes is append-only'); END;",
    "CREATE TRIGGER IF NOT EXISTS meeting_changes_no_delete "
    "BEFORE DELETE ON meeting_changes "
    "BEGIN SELECT RAISE(ABORT, 'meeting_changes is append-only'); END;",
]


@pytest.fixture(autouse=True, scope="session")
async def _init_db():
    from sqlalchemy import text as sa_text

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        for ddl in _FTS_DDL + _APPEND_ONLY_DDL:
            await conn.execute(sa_text(ddl))
    yield


@pytest.fixture(autouse=True)
async def _truncate(_init_db):
    """Between tests, wipe all non-FTS tables so each test sees a fresh DB."""
    from sqlalchemy import text as sa_text

    async with engine.begin() as conn:
        await conn.execute(sa_text("PRAGMA foreign_keys=OFF"))
        # Children before parents: the PRAGMA above is a no-op inside the BEGIN IMMEDIATE
        # transaction, so foreign keys are still enforced here. `cycles` goes after `tickets`
        # (tickets.cycle_id references it). The append-only triggers would abort the DELETE of
        # the report snapshots, so they are dropped first and re-created after the loop.
        for trigger in _APPEND_ONLY_TRIGGERS:
            await conn.execute(sa_text(f"DROP TRIGGER IF EXISTS {trigger}"))
        for table in (
            # Phase 7: the meeting tables, children first, all before users (FKs).
            "calendar_feeds",
            "meeting_notices",
            "meeting_notify_cursors",
            "meeting_changes",
            "meeting_occurrence_notes",
            "meeting_rsvps",
            "meeting_exceptions",
            "meeting_attendees",
            "meetings",
            # Phase 5.4: the daily's ticket links before daily_posts and tickets (FK CASCADE).
            "daily_post_tickets",
            "doc_comments",  # Phase 5: the docs tables, children first
            "doc_sections",
            "doc_page_versions",
            "doc_pages",
            "weekly_report_submissions",
            "weekly_reports",
            "cycle_tickets",
            "ticket_git_links",  # Phase 4: before tickets (FK ON DELETE CASCADE)
            "github_deliveries",
            "github_pull_requests",  # Phase 12: the org PR store (no FK)
            "github_unmapped_accounts",
            "scheduled_runs",
            "notifications",
            "activity_events",
            "watchers",
            "attachments",
            "comments",
            "ticket_assignees",
            # Phase 5.3: the ТЗ links reference tickets, ticket_imports and tz_items, so they go
            # first; tz_items goes after phases and before users (status_set_by, created_by).
            "tz_link_imports",
            "ticket_tz_links",
            "ticket_links",  # Phase 9: the dependency links reference tickets and users
            "ticket_imports",  # Phase 5.2: before tickets (FK ON DELETE SET NULL)
            "tickets",
            # Phase 5.2: after tickets (tickets.phase_id references phases), edges and the
            # importer's phase rows first.
            "phase_imports",
            "phase_links",
            "phases",
            "tz_items",
            "ticket_key_watermark",  # CR-GAP-01: the next create re-seeds it from MAX(tickets.id)
            "cycles",
            "api_tokens",
            "revoked_refresh_tokens",
            "auth_links",  # Phase 5.1: sign-in links and the mail outbox, before users
            "outbound_emails",
            "outbound_telegram",  # Phase 6: the Telegram outbox, tokens and state, before users
            # Phase 12: the subscriptions before their destinations, both before users (FKs).
            "telegram_subscriptions",
            "telegram_destinations",
            "telegram_link_tokens",
            "telegram_state",
            "db_schema_state",  # Phase 11: the schema refresh state (one row, no FK)
            # Phase 5.4: the lead's WIP settings, history and overrides, before users (FKs).
            "team_settings_changes",
            "team_settings_overrides",
            "team_settings",
            "daily_posts",  # Phase 5.4: before users (FK)
            "users",
        ):
            await conn.execute(sa_text(f"DELETE FROM {table}"))
        for ddl in _APPEND_ONLY_DDL:
            await conn.execute(sa_text(ddl))
        # Also reset FTS mirrors
        await conn.execute(sa_text("DELETE FROM tickets_fts"))
        await conn.execute(sa_text("DELETE FROM comments_fts"))
        await conn.execute(sa_text("DELETE FROM doc_sections_fts"))
        await conn.execute(sa_text("DELETE FROM doc_sections_stem_fts"))
        # The AUTOINCREMENT tables (phases, phase_imports, tz_items) keep their counters here.
        await conn.execute(sa_text("DELETE FROM sqlite_sequence"))
        await conn.execute(sa_text("PRAGMA foreign_keys=ON"))
    # In-process state about rows just wiped: when each failing meeting was last logged.
    from src.services import meeting_notify_service

    meeting_notify_service.reset_stuck_log()
    yield


@pytest.fixture(autouse=True)
def _fresh_bot_query_state() -> None:
    """Phase 10: each test starts as a fresh worker process for the bot's query answers."""
    from src.worker import telegram_queries

    telegram_queries._reset()


@pytest.fixture
async def file_db(tmp_path):
    """Two engines on one temp *file* DB, for real races (the shared in-memory test engine uses
    StaticPool, so it has a single connection and cannot interleave two transactions). Yields two
    session factories; the schema comes from `create_all` (ADR 0005)."""
    url = f"sqlite+aiosqlite:///{tmp_path / 'race.db'}"
    first, second = make_engine(url), make_engine(url)
    async with first.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield (
            async_sessionmaker(first, expire_on_commit=False, class_=AsyncSession),
            async_sessionmaker(second, expire_on_commit=False, class_=AsyncSession),
        )
    finally:
        await first.dispose()
        await second.dispose()


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


# Temporary password of the `pending_user` fixture (must_change_password=True).
PENDING_PW = "Temp-Pass-2345abcd"


async def _mk_user(
    username: str,
    name: str = "U",
    password: str = "pw-12345678",
    *,
    role: str = "member",
    must_change_password: bool = False,
    can_assign: bool = False,
) -> User:
    async with SessionLocal() as db:
        u = User(
            username=username,
            name=name,
            password_hash=hash_password(password),
            is_active=True,
            role=role,
            must_change_password=must_change_password,
            can_assign=can_assign,
        )
        db.add(u)
        await db.commit()
        await db.refresh(u)
        return u


async def _make_sub_lead(user: User) -> User:
    """Phase 8: turn `can_assign` on for an existing test user (the row and the passed object),
    opt-in for a test whose acting user assigns someone else (D-01). Defaults stay plain members.
    """
    async with SessionLocal() as db:
        row = await db.get(User, user.id)
        assert row is not None
        row.can_assign = True
        await db.commit()
    user.can_assign = True
    return user


@pytest.fixture
async def alice(_truncate) -> User:
    return await _mk_user("alice", "Alice")


@pytest.fixture
async def bob() -> User:
    return await _mk_user("bob", "Bob")


@pytest.fixture
async def carol() -> User:
    return await _mk_user("carol", "Carol")


async def _login(client: AsyncClient, username: str, password: str = "pw-12345678") -> dict:
    r = await client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
async def alice_auth(client: AsyncClient, alice: User) -> dict:
    return await _login(client, alice.username)


@pytest.fixture
async def bob_auth(client: AsyncClient, bob: User) -> dict:
    return await _login(client, bob.username)


@pytest.fixture
async def carol_auth(client: AsyncClient, carol: User) -> dict:
    return await _login(client, carol.username)


@pytest.fixture
async def lead(_truncate) -> User:
    return await _mk_user("lead", "Lead", role="lead")


@pytest.fixture
async def lead_auth(client: AsyncClient, lead: User) -> dict:
    return await _login(client, lead.username)


@pytest.fixture
async def member(_truncate) -> User:
    return await _mk_user("member", "Member")


@pytest.fixture
async def member_auth(client: AsyncClient, member: User) -> dict:
    return await _login(client, member.username)


# Phase 8: a member with `can_assign` (a sub-lead) may assign and unassign other people.
@pytest.fixture
async def sub_lead(_truncate) -> User:
    return await _mk_user("sublead", "Sub Lead", can_assign=True)


@pytest.fixture
async def sub_lead_auth(client: AsyncClient, sub_lead: User) -> dict:
    return await _login(client, sub_lead.username)


@pytest.fixture
async def pending_user(_truncate) -> User:
    return await _mk_user("newbie", "Newbie", PENDING_PW, must_change_password=True)


@pytest.fixture
async def pending_auth(client: AsyncClient, pending_user: User) -> dict:
    return await _login(client, pending_user.username, PENDING_PW)


# Re-export the helper as a fixture too for ad-hoc users in individual tests
@pytest.fixture
def mk_user():
    return _mk_user


@pytest.fixture
def login():
    return _login
