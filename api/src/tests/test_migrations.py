"""Alembic migrations against real file DBs, run as subprocesses like the deploy does.

The rest of the suite builds its schema with `create_all`, so only these tests see what the
migrations actually produce (e.g. the tickets FTS triggers that 0003 silently dropped).
"""

from __future__ import annotations

import importlib.util
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from src.core.security import verify_password

API_ROOT = Path(__file__).resolve().parents[2]


def _load_migration(slug: str, name: str):
    (path,) = sorted((API_ROOT / "alembic" / "versions").glob(f"*_{slug}.py"))
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _flow_migration():
    """The Phase 5.4 migration, found by its `*_daily.py` slug, so the D-27 renumber touches
    only that file."""
    return _load_migration("daily", "flow_migration")


def _calendar_migration():
    """The Phase 7 migration, found by its `*_calendar.py` slug, so the D-40 renumber touches
    only that file."""
    return _load_migration("calendar", "calendar_migration")


def _sub_lead_migration():
    """The Phase 8 migration, found by its `*_sub_lead.py` slug, so a renumber touches only that
    file."""
    return _load_migration("sub_lead", "sub_lead_migration")


def _deps_migration():
    """The Phase 9 migration, found by its `*_ticket_links.py` slug, so a renumber touches only
    that file."""
    return _load_migration("ticket_links", "deps_migration")


def _db_schema_migration():
    """The Phase 11 migration, found by its `*_db_schema.py` slug, so a renumber touches only
    that file."""
    return _load_migration("db_schema", "db_schema_migration")


def _pr_digest_migration():
    """The Phase 12 migration, found by its `*_pr_digest.py` slug, so a renumber touches only
    that file."""
    return _load_migration("pr_digest", "pr_digest_migration")


_FLOW = _flow_migration()
_CAL = _calendar_migration()
_SUB = _sub_lead_migration()
_DEPS = _deps_migration()
_DBS = _db_schema_migration()
_PRD = _pr_digest_migration()
# The phase-dates migration (ADR 0031), found by its `*_phase_dates.py` slug.
_PDATES = _load_migration("phase_dates", "phase_dates_migration")
HEAD = _PDATES.revision
# The PR-digest migration (Phase 12) and the revision before it.
PRD_REV = _PRD.revision
PRD_PREV = _PRD.down_revision
# The db-schema migration (Phase 11) and the revision before it.
DBS_REV = _DBS.revision
DBS_PREV = _DBS.down_revision
# The sub-lead migration (Phase 8) and the revision before it; the sub-lead test uses only these
# two, so it does not move when HEAD does.
SUB_REV = _SUB.revision
SUB_PREV = _SUB.down_revision
# The calendar migration (Phase 7) and the revision before it; the calendar tests use only these
# two, so they do not move when HEAD does.
CAL_REV = _CAL.revision
CAL_PREV = _CAL.down_revision
# The flow migration (Phase 5.4) and the revision before it; the flow tests below use only these
# two, so they do not move when HEAD does.
FLOW_REV = _FLOW.revision
FLOW_PREV = _FLOW.down_revision
# The ТЗ migration (Phase 5.3) and the revision before it, pinned so the ТЗ tests do not move
# when HEAD does.
TZ_REV = "0018"
TZ_PREV = "0017"
# The roadmap migration (Phase 5.2) and the revision before it, pinned so the roadmap tests do not
# move when HEAD does.
ROADMAP_REV = "0016"
ROADMAP_PREV = "0015"

ALL_TRIGGERS = {
    "tickets_ai",
    "tickets_ad",
    "tickets_au",
    "comments_ai",
    "comments_ad",
    "comments_au",
}
# 0011: the report snapshots are append-only. A downgrade below 0011 drops these two.
APPEND_ONLY_TRIGGERS = {
    "weekly_report_submissions_no_update",
    "weekly_report_submissions_no_delete",
}
# 0013: the docs history is append-only and the doc sections feed doc_sections_fts; 0014 adds the
# three that feed doc_sections_stem_fts. A downgrade below 0013 drops these eight.
DOCS_TRIGGERS = {
    "doc_page_versions_no_update",
    "doc_page_versions_no_delete",
    "doc_sections_ai",
    "doc_sections_ad",
    "doc_sections_au",
    "doc_sections_stem_ai",
    "doc_sections_stem_ad",
    "doc_sections_stem_au",
}
_STEM_TRIGGERS = {"doc_sections_stem_ai", "doc_sections_stem_ad", "doc_sections_stem_au"}
# The flow migration (5.4): the settings history is append-only. A downgrade below it drops these.
FLOW_TRIGGERS = {"team_settings_changes_no_update", "team_settings_changes_no_delete"}
# The calendar migration (Phase 7): the meeting history is append-only. A downgrade below it drops
# these; CAL_TABLES are its tables.
CAL_TRIGGERS = {"meeting_changes_no_update", "meeting_changes_no_delete"}
CAL_TABLES = {
    "meetings",
    "meeting_attendees",
    "meeting_exceptions",
    "meeting_rsvps",
    "meeting_occurrence_notes",
    "meeting_changes",
    # 07-11: the meeting_notify job's per-meeting cursors and its dedupe ledger.
    "meeting_notify_cursors",
    "meeting_notices",
    # 07-14: the calendar subscriptions (only the token's sha256).
    "calendar_feeds",
}


def _alembic(db: Path, *args: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "DATABASE_URL": f"sqlite+aiosqlite:///{db}"}
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=API_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


def _ok(db: Path, *args: str) -> subprocess.CompletedProcess:
    r = _alembic(db, *args)
    assert r.returncode == 0, f"alembic {' '.join(args)} failed:\n{r.stdout}\n{r.stderr}"
    return r


def _q(db: Path, sql: str, params: tuple = ()) -> list[tuple]:
    con = sqlite3.connect(db)
    try:
        return con.execute(sql, params).fetchall()
    finally:
        con.close()


def _exec(db: Path, *statements: tuple[str, tuple]) -> None:
    con = sqlite3.connect(db)
    try:
        for sql, params in statements:
            con.execute(sql, params)
        con.commit()
    finally:
        con.close()


def _names(db: Path, type_: str) -> set[str]:
    return {r[0] for r in _q(db, "SELECT name FROM sqlite_master WHERE type = ?", (type_,))}


def _version(db: Path) -> str:
    return _q(db, "SELECT version_num FROM alembic_version")[0][0]


def _columns(db: Path, table: str) -> set[str]:
    return {r[1] for r in _q(db, f"PRAGMA table_info({table})")}


_INSERT_USER = (
    "INSERT INTO users (username, name, password_hash, is_active, created_at, updated_at) "
    "VALUES (?, ?, 'x', 1, datetime('now'), datetime('now'))"
)


@pytest.fixture
def db(tmp_path: Path) -> Path:
    return tmp_path / "x.db"


def test_upgrade_from_empty(db: Path):
    _ok(db, "upgrade", "head")
    assert _names(db, "trigger") >= ALL_TRIGGERS
    assert "uq_users_username_lower" in _names(db, "index")
    assert "ix_users_username" not in _names(db, "index")
    assert "revoked_refresh_tokens" in _names(db, "table")
    assert "successor_jti" in _columns(db, "revoked_refresh_tokens")
    assert _version(db) == HEAD


def test_upgrade_from_0005_state_with_andrew(db: Path):
    _ok(db, "upgrade", "0005")
    _exec(
        db,
        (_INSERT_USER, ("andrew", "Andrew")),
        (_INSERT_USER, ("zed", "Zed")),
        (
            "INSERT INTO api_tokens (user_id, name, token_hash, created_at, updated_at) "
            "SELECT id, 'laptop', 'hash-andrew-1', datetime('now'), datetime('now') "
            "FROM users WHERE username = 'andrew'",
            (),
        ),
        (
            "INSERT INTO tickets (title, body_md, area, status, reporter_id, "
            "created_at, updated_at) SELECT 'Legacy searchable ticket', '', 'BACKEND', 'TODO', "
            "id, datetime('now'), datetime('now') FROM users WHERE username = 'andrew'",
            (),
        ),
    )
    # The bug being repaired: at 0005 the tickets triggers are gone, so the ticket isn't indexed.
    assert not {"tickets_ai", "tickets_ad", "tickets_au"} & _names(db, "trigger")

    _ok(db, "upgrade", "head")

    rows = dict(
        (u, (role, mcp, tv))
        for u, role, mcp, tv in _q(
            db, "SELECT username, role, must_change_password, token_version FROM users"
        )
    )
    # 0012 adds the built-in `github` member (D-18); the humans keep their 0006 roles.
    assert rows == {
        "andrew": ("lead", 0, 0),
        "zed": ("member", 0, 0),
        "github": ("member", 0, 0),
    }
    tokens = _q(
        db,
        "SELECT u.username, t.name, t.token_hash, t.revoked_at FROM api_tokens t "
        "JOIN users u ON u.id = t.user_id",
    )
    assert tokens == [("andrew", "laptop", "hash-andrew-1", None)]
    hits = _q(
        db,
        "SELECT t.title FROM tickets_fts JOIN tickets t ON t.id = tickets_fts.rowid "
        "WHERE tickets_fts MATCH 'Legacy'",
    )
    assert hits == [("Legacy searchable ticket",)]

    # And the restored triggers keep new writes searchable.
    _exec(db, ("UPDATE tickets SET title = 'Renamed brightly' WHERE id = 1", ()))
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'brightly'") == [(1,)]
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Legacy'") == []


def test_lead_falls_back_to_lowest_active_id(db: Path):
    _ok(db, "upgrade", "0005")
    _exec(
        db,
        (_INSERT_USER, ("first", "First")),
        (_INSERT_USER, ("second", "Second")),
        ("UPDATE users SET is_active = 0 WHERE username = 'first'", ()),
    )
    _ok(db, "upgrade", "head")
    assert dict(_q(db, "SELECT username, role FROM users")) == {
        "first": "member",
        "second": "lead",
        "github": "member",  # 0012's system user, never the lead
    }


def test_duplicate_usernames_abort(db: Path):
    _ok(db, "upgrade", "0005")
    _exec(db, (_INSERT_USER, ("Andrey", "A1")), (_INSERT_USER, ("andrey", "A2")))

    r = _alembic(db, "upgrade", "head")

    assert r.returncode != 0
    out = r.stdout + r.stderr
    assert "Andrey" in out and "andrey" in out
    assert _version(db) == "0005"
    assert "role" not in _columns(db, "users")
    assert "ix_users_username" in _names(db, "index")


def test_downgrade_and_reupgrade(db: Path):
    _ok(db, "upgrade", "head")
    _exec(db, (_INSERT_USER, ("andrew", "Andrew")))

    _ok(db, "downgrade", "0005")
    assert _version(db) == "0005"
    cols = _columns(db, "users")
    assert not {"role", "must_change_password", "token_version"} & cols
    assert "ix_users_username" in _names(db, "index")
    assert "uq_users_username_lower" not in _names(db, "index")
    # The 0012 system user row survives the downgrade, inactive (events may name it).
    assert _q(db, "SELECT username, is_active FROM users ORDER BY username") == [
        ("andrew", 1),
        ("github", 0),
    ]

    _ok(db, "upgrade", "head")
    assert _version(db) == HEAD
    # Inactive at 0006, the system row can never become the lead; 0012 re-adopts it.
    assert _q(db, "SELECT username, role, is_system FROM users ORDER BY username") == [
        ("andrew", "lead", 0),
        ("github", "member", 1),
    ]


# ── 0007: revoked_refresh_tokens (WR-02) ─────────────────────────────────────

_INSERT_REVOKED = (
    "INSERT INTO revoked_refresh_tokens (jti, user_id, reason, revoked_at, expires_at) "
    "VALUES (?, ?, 'logout', datetime('now'), datetime('now', '+7 days'))"
)


def test_0007_upgrade_from_0006_state_keeps_data_and_triggers(db: Path):
    _ok(db, "upgrade", "0006")
    _exec(
        db,
        (_INSERT_USER, ("andrew", "Andrew")),
        (
            "INSERT INTO tickets (title, body_md, area, status, reporter_id, "
            "created_at, updated_at) SELECT 'Kept ticket', '', 'BACKEND', 'TODO', "
            "id, datetime('now'), datetime('now') FROM users WHERE username = 'andrew'",
            (),
        ),
    )
    triggers = _names(db, "trigger")
    assert triggers >= ALL_TRIGGERS

    _ok(db, "upgrade", "0007")

    assert _version(db) == "0007"
    assert _names(db, "trigger") == triggers
    assert _q(db, "SELECT username, role FROM users") == [("andrew", "member")]
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Kept'") == [(1,)]
    assert _columns(db, "revoked_refresh_tokens") == {
        "jti",
        "user_id",
        "reason",
        "revoked_at",
        "expires_at",
    }
    assert {
        "ix_revoked_refresh_tokens_user_id",
        "ix_revoked_refresh_tokens_expires_at",
    } <= _names(db, "index")

    _exec(db, (_INSERT_REVOKED, ("jti-1", 1)))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (_INSERT_REVOKED, ("jti-1", 1)))


def test_0007_downgrade_drops_only_the_denylist(db: Path):
    _ok(db, "upgrade", "0007")
    _exec(db, (_INSERT_USER, ("andrew", "Andrew")), (_INSERT_REVOKED, ("jti-1", 1)))

    _ok(db, "downgrade", "0006")

    assert _version(db) == "0006"
    assert "revoked_refresh_tokens" not in _names(db, "table")
    assert _names(db, "trigger") >= ALL_TRIGGERS
    assert _q(db, "SELECT username, role FROM users") == [("andrew", "member")]

    _ok(db, "upgrade", "head")
    assert _version(db) == HEAD
    assert _q(db, "SELECT count(*) FROM revoked_refresh_tokens") == [(0,)]


# ── 0008: revoked_refresh_tokens.successor_jti (WR-31) ───────────────────────


def test_0008_upgrade_from_0007_state_keeps_rows_and_triggers(db: Path):
    _ok(db, "upgrade", "0007")
    _exec(
        db,
        (_INSERT_USER, ("andrew", "Andrew")),
        (
            "INSERT INTO tickets (title, body_md, area, status, reporter_id, "
            "created_at, updated_at) SELECT 'Kept ticket', '', 'BACKEND', 'TODO', "
            "id, datetime('now'), datetime('now') FROM users WHERE username = 'andrew'",
            (),
        ),
        (_INSERT_REVOKED, ("jti-before-0008", 1)),
    )
    triggers = _names(db, "trigger")
    indexes = _names(db, "index")
    assert triggers >= ALL_TRIGGERS

    _ok(db, "upgrade", "0008")

    assert _version(db) == "0008"
    # A plain ADD COLUMN: no table rebuild, so triggers and indexes are exactly as before.
    assert _names(db, "trigger") == triggers
    assert _names(db, "index") == indexes
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Kept'") == [(1,)]
    assert _columns(db, "revoked_refresh_tokens") == {
        "jti",
        "user_id",
        "reason",
        "revoked_at",
        "expires_at",
        "successor_jti",
    }
    # Existing rows survive with no successor ("unknown").
    assert _q(db, "SELECT jti, reason, successor_jti FROM revoked_refresh_tokens") == [
        ("jti-before-0008", "logout", None)
    ]
    _exec(
        db,
        (
            "INSERT INTO revoked_refresh_tokens "
            "(jti, user_id, reason, revoked_at, expires_at, successor_jti) "
            "VALUES ('jti-2', 1, 'rotated', datetime('now'), datetime('now', '+7 days'), 'jti-3')",
            (),
        ),
    )
    assert _q(db, "SELECT successor_jti FROM revoked_refresh_tokens WHERE jti = 'jti-2'") == [
        ("jti-3",)
    ]


def test_0008_downgrade_drops_only_the_column(db: Path):
    _ok(db, "upgrade", "0008")
    _exec(db, (_INSERT_USER, ("andrew", "Andrew")), (_INSERT_REVOKED, ("jti-1", 1)))
    triggers = _names(db, "trigger")

    _ok(db, "downgrade", "0007")

    assert _version(db) == "0007"
    assert "successor_jti" not in _columns(db, "revoked_refresh_tokens")
    assert _q(db, "SELECT jti, reason FROM revoked_refresh_tokens") == [("jti-1", "logout")]
    assert _names(db, "trigger") == triggers
    assert {
        "ix_revoked_refresh_tokens_user_id",
        "ix_revoked_refresh_tokens_expires_at",
    } <= _names(db, "index")

    _ok(db, "upgrade", "head")
    assert _version(db) == HEAD
    assert _q(db, "SELECT jti, successor_jti FROM revoked_refresh_tokens") == [("jti-1", None)]


# ── 0009: weekly cycles (D-08, D-15) ─────────────────────────────────────────

_INSERT_CYCLE = (
    "INSERT INTO cycles (iso_year, iso_week, starts_at, ends_at, status, created_at) "
    "VALUES (2026, ?, datetime('now'), datetime('now', '+7 days'), ?, datetime('now'))"
)


def test_0009_upgrade_from_0008_state_keeps_rows_and_triggers(db: Path):
    _ok(db, "upgrade", "0008")
    _exec(
        db,
        (_INSERT_USER, ("andrew", "Andrew")),
        (
            "INSERT INTO tickets (title, body_md, area, status, reporter_id, "
            "created_at, updated_at) SELECT 'Kept ticket', 'body', 'BACKEND', 'TODO', "
            "id, datetime('now'), datetime('now') FROM users WHERE username = 'andrew'",
            (),
        ),
    )
    before = _q(db, "SELECT id, title, body_md, area, status, reporter_id FROM tickets")

    _ok(db, "upgrade", "0009")

    assert _version(db) == "0009"
    assert _q(db, "SELECT id, title, body_md, area, status, reporter_id FROM tickets") == before
    assert _q(db, "SELECT cycle_id FROM tickets") == [(None,)]
    assert {"tickets_ai", "tickets_ad", "tickets_au"} <= _names(db, "trigger")
    assert _names(db, "trigger") >= ALL_TRIGGERS
    fks = {r[2] for r in _q(db, "PRAGMA foreign_key_list(tickets)")}
    assert "cycles" in fks
    assert {"cycles", "cycle_tickets"} <= _names(db, "table")
    assert {
        "uq_cycles_one_active",
        "ix_cycles_starts_at",
        "ix_cycle_tickets_ticket_id",
        "ix_tickets_cycle_id",
    } <= _names(db, "index")
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Kept'") == [(1,)]

    # Exactly one active cycle; any number of closed ones.
    _exec(db, (_INSERT_CYCLE, (45, "active")))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (_INSERT_CYCLE, (46, "active")))
    _exec(db, (_INSERT_CYCLE, (43, "closed")), (_INSERT_CYCLE, (44, "closed")))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (_INSERT_CYCLE, (44, "planned")))
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (_INSERT_CYCLE, (47, "archived")))
    insert_row = (
        "INSERT INTO cycle_tickets (cycle_id, ticket_id, added_at, outcome) "
        "VALUES (1, 1, datetime('now'), ?)"
    )
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (insert_row, ("lost",)))
    _exec(db, (insert_row, (None,)))
    assert _q(db, "SELECT added_mid_cycle, outcome FROM cycle_tickets") == [(0, None)]


def test_0009_downgrade_drops_only_the_cycle_schema(db: Path):
    _ok(db, "upgrade", "head")
    _exec(db, (_INSERT_USER, ("andrew", "Andrew")))
    triggers = _names(db, "trigger")

    _ok(db, "downgrade", "0008")

    assert _version(db) == "0008"
    assert not {"cycles", "cycle_tickets"} & _names(db, "table")
    assert "cycle_id" not in _columns(db, "tickets")
    assert "ix_tickets_cycle_id" not in _names(db, "index")
    assert (
        _names(db, "trigger")
        == triggers - APPEND_ONLY_TRIGGERS - DOCS_TRIGGERS - FLOW_TRIGGERS - CAL_TRIGGERS
    )
    assert _q(db, "SELECT username FROM users ORDER BY username") == [("andrew",), ("github",)]

    _ok(db, "upgrade", "head")
    assert _version(db) == HEAD
    assert "cycle_id" in _columns(db, "tickets")


# ── 0010: ticket_key_watermark (CR-GAP-01) ───────────────────────────────────

_INSERT_TICKET = (
    "INSERT INTO tickets (title, body_md, area, status, reporter_id, created_at, updated_at) "
    "VALUES (?, '', 'BACKEND', 'TODO', 1, datetime('now'), datetime('now'))"
)


def test_0010_upgrade_with_tickets_seeds_the_watermark_and_keeps_triggers(db: Path):
    _ok(db, "upgrade", "0009")
    _exec(
        db,
        (_INSERT_USER, ("andrew", "Andrew")),
        (_INSERT_TICKET, ("Kept one",)),
        (_INSERT_TICKET, ("Kept two",)),
        (_INSERT_TICKET, ("Kept three",)),
        ("DELETE FROM tickets WHERE id = 2", ()),
    )
    before = _q(db, "SELECT id, title FROM tickets ORDER BY id")
    triggers = _names(db, "trigger")
    indexes = _names(db, "index")
    assert triggers >= ALL_TRIGGERS

    _ok(db, "upgrade", "0010")

    assert _version(db) == "0010"
    assert _q(db, "SELECT id, high_water FROM ticket_key_watermark") == [(1, 3)]
    # `tickets` is not rebuilt: rows, triggers and indexes are exactly as before.
    assert (
        _q(db, "SELECT id, title FROM tickets ORDER BY id")
        == before
        == [
            (1, "Kept one"),
            (3, "Kept three"),
        ]
    )
    assert _names(db, "trigger") == triggers
    assert indexes <= _names(db, "index")
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'three'") == [(3,)]
    _exec(db, ("UPDATE tickets SET title = 'Renamed brightly' WHERE id = 3", ()))
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'brightly'") == [(3,)]

    # One row only.
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, ("INSERT INTO ticket_key_watermark (id, high_water) VALUES (2, 0)", ()))
    with pytest.raises(sqlite3.IntegrityError, match="NOT NULL"):
        _exec(db, ("UPDATE ticket_key_watermark SET high_water = NULL", ()))


def test_0010_upgrade_from_empty_seeds_zero(db: Path):
    _ok(db, "upgrade", "head")
    assert _q(db, "SELECT id, high_water FROM ticket_key_watermark") == [(1, 0)]
    assert _names(db, "trigger") >= ALL_TRIGGERS


def test_0010_downgrade_drops_only_the_watermark(db: Path):
    _ok(db, "upgrade", "head")
    _exec(db, (_INSERT_USER, ("andrew", "Andrew")), (_INSERT_TICKET, ("Kept",)))
    triggers = _names(db, "trigger")

    _ok(db, "downgrade", "0009")

    assert _version(db) == "0009"
    assert "ticket_key_watermark" not in _names(db, "table")
    assert (
        _names(db, "trigger")
        == triggers - APPEND_ONLY_TRIGGERS - DOCS_TRIGGERS - FLOW_TRIGGERS - CAL_TRIGGERS
    )
    assert _q(db, "SELECT id, title FROM tickets") == [(1, "Kept")]

    _ok(db, "upgrade", "head")
    assert _version(db) == HEAD
    assert _q(db, "SELECT high_water FROM ticket_key_watermark") == [(1,)]


# ── 0011: weekly reports, append-only snapshots, notifications.reason (D-25) ──

_INSERT_W46 = (
    "INSERT INTO cycles (iso_year, iso_week, starts_at, ends_at, status, created_at) "
    "VALUES (2026, 46, '2026-11-08 21:00:00', '2026-11-15 21:00:00', 'active', datetime('now'))"
)
_INSERT_REPORT = (
    "INSERT INTO weekly_reports (user_id, cycle_id, generated_at, updated_at) "
    "VALUES (1, 1, datetime('now'), datetime('now'))"
)
_INSERT_SUBMISSION = (
    "INSERT INTO weekly_report_submissions (report_id, user_id, cycle_id, version, done_text, "
    "planned_text, problems_text, rendered_text, ticket_refs_json, submitted_at, submitted_by) "
    "VALUES (1, 1, 1, 1, '- UL-1 Kept', '', 'Нет', 'Andrew (@andrew)', '[]', datetime('now'), 1)"
)


def test_0011_upgrade_from_0010_state_adds_reports_and_reason(db: Path):
    _ok(db, "upgrade", "0010")
    _exec(
        db,
        (_INSERT_USER, ("andrew", "Andrew")),
        (_INSERT_TICKET, ("Kept",)),
        (
            "INSERT INTO activity_events (ticket_id, actor_id, kind, payload_json, created_at) "
            "VALUES (1, 1, 'CREATE', '{}', datetime('now'))",
            (),
        ),
        (
            "INSERT INTO notifications (user_id, event_id, created_at) "
            "VALUES (1, 1, datetime('now'))",
            (),
        ),
    )
    triggers = _names(db, "trigger")
    assert triggers >= ALL_TRIGGERS

    _ok(db, "upgrade", "0011")

    assert _version(db) == "0011"
    assert {"weekly_reports", "weekly_report_submissions"} <= _names(db, "table")
    assert _names(db, "trigger") == triggers | APPEND_ONLY_TRIGGERS
    assert "ix_weekly_report_submissions_cycle_user" in _names(db, "index")
    # The old notification row gets the default reason; tickets are untouched.
    assert _q(db, "SELECT id, reason FROM notifications") == [(1, "watching")]
    assert _q(db, "SELECT id, title FROM tickets") == [(1, "Kept")]

    _exec(db, (_INSERT_W46, ()), (_INSERT_REPORT, ()), (_INSERT_SUBMISSION, ()))
    assert _q(
        db, "SELECT done_text, planned_text, problems_text, revision FROM weekly_reports"
    ) == [("", "", "", 1)]
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        _exec(db, ("UPDATE weekly_report_submissions SET problems_text = 'changed'", ()))
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        _exec(db, ("DELETE FROM weekly_report_submissions", ()))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (_INSERT_REPORT, ()))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (_INSERT_SUBMISSION, ()))
    assert _q(db, "SELECT version, problems_text FROM weekly_report_submissions") == [(1, "Нет")]


def test_0011_downgrade_drops_only_the_report_schema(db: Path):
    _ok(db, "upgrade", "head")
    _exec(db, (_INSERT_USER, ("andrew", "Andrew")), (_INSERT_TICKET, ("Kept",)))

    _ok(db, "downgrade", "0010")

    assert _version(db) == "0010"
    assert not {"weekly_reports", "weekly_report_submissions"} & _names(db, "table")
    assert not APPEND_ONLY_TRIGGERS & _names(db, "trigger")
    assert _names(db, "trigger") >= ALL_TRIGGERS
    assert "reason" not in _columns(db, "notifications")
    assert _q(db, "SELECT id, title FROM tickets") == [(1, "Kept")]

    _ok(db, "upgrade", "head")
    assert _version(db) == HEAD
    assert _names(db, "trigger") >= ALL_TRIGGERS | APPEND_ONLY_TRIGGERS


# ── 0012: github and worker (D-31); notifications rebuilt for event-less reminders (D-06) ──

GITHUB_TABLES = {
    "scheduled_runs",
    "github_deliveries",
    "ticket_git_links",
    "github_unmapped_accounts",
}
GITHUB_INDEXES = {
    "ix_github_deliveries_status_id",
    "uq_git_links_pr",
    "uq_git_links_branch",
    "ix_git_links_repo_pr",
    "ix_git_links_repo_sha",
    "ix_git_links_ticket",
    "uq_users_github_login_lower",
    "uq_users_github_user_id",
}
USER_GITHUB_COLUMNS = {"github_login", "github_user_id", "is_system"}
_INSERT_LINK = (
    "INSERT INTO ticket_git_links (ticket_id, repo_full_name, kind, pr_number, ref, state, "
    "created_at, updated_at) VALUES (1, 'org/repo', ?, ?, ?, 'open', datetime('now'), "
    "datetime('now'))"
)
NOTIFICATION_INDEXES = {
    "ix_notifications_user_id",
    "ix_notifications_event_id",
    "ix_notifications_created_at",
}
_INSERT_NOTE = (
    "INSERT INTO notifications (user_id, event_id, reason, created_at) "
    "VALUES (?, ?, ?, datetime('now'))"
)


def _seed_0011(db: Path) -> None:
    _exec(
        db,
        (_INSERT_USER, ("andrew", "Andrew")),
        (_INSERT_USER, ("zed", "Zed")),
        (_INSERT_TICKET, ("Kept",)),
        (
            "INSERT INTO activity_events (ticket_id, actor_id, kind, payload_json, created_at) "
            "VALUES (1, 1, 'CREATE', '{}', datetime('now'))",
            (),
        ),
        (_INSERT_NOTE, (1, 1, "assigned")),
        (_INSERT_NOTE, (2, 1, "mention")),
        ("UPDATE notifications SET read_at = datetime('now') WHERE user_id = 2", ()),
    )


def _event_id_notnull(db: Path) -> int:
    return next(r[3] for r in _q(db, "PRAGMA table_info(notifications)") if r[1] == "event_id")


def test_0012_upgrade_from_0011_state_keeps_rows_and_triggers(db: Path):
    _ok(db, "upgrade", "0011")
    _seed_0011(db)
    before = _q(db, "SELECT id, user_id, event_id, reason, read_at, created_at FROM notifications")
    triggers = _names(db, "trigger")
    assert triggers >= ALL_TRIGGERS | APPEND_ONLY_TRIGGERS
    assert _event_id_notnull(db) == 1

    _ok(db, "upgrade", "0012")

    assert _version(db) == "0012"
    # The rebuild keeps every row, the indexes, the FK cascades and every trigger.
    assert (
        _q(db, "SELECT id, user_id, event_id, reason, read_at, created_at FROM notifications")
        == before
    )
    assert _q(db, "SELECT link FROM notifications") == [(None,), (None,)]
    assert _event_id_notnull(db) == 0
    assert "link" in _columns(db, "notifications")
    assert _names(db, "index") >= NOTIFICATION_INDEXES
    assert _names(db, "trigger") == triggers
    assert _names(db, "trigger") >= ALL_TRIGGERS | APPEND_ONLY_TRIGGERS
    fks = {(r[2], r[6]) for r in _q(db, "PRAGMA foreign_key_list(notifications)")}
    assert fks == {("users", "CASCADE"), ("activity_events", "CASCADE")}
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Kept'") == [(1,)]

    # A NULL event is allowed only for the report reminder.
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (_INSERT_NOTE, (1, None, "watching")))
    _exec(
        db,
        (
            "INSERT INTO notifications (user_id, event_id, reason, link, created_at) "
            "VALUES (1, NULL, 'report_reminder', '/report', datetime('now'))",
            (),
        ),
    )
    assert _q(db, "SELECT reason, link FROM notifications WHERE event_id IS NULL") == [
        ("report_reminder", "/report")
    ]

    # The rest of the Phase 4 schema (D-31).
    assert _names(db, "table") >= GITHUB_TABLES
    assert _names(db, "index") >= GITHUB_INDEXES
    assert _columns(db, "users") >= USER_GITHUB_COLUMNS
    table_sql = dict(_q(db, "SELECT name, sql FROM sqlite_master WHERE type = 'table'"))
    assert "uq_scheduled_runs_job_period" in table_sql["scheduled_runs"]
    assert "uq_github_deliveries_delivery_id" in table_sql["github_deliveries"]
    assert "uq_github_unmapped_user_id" in table_sql["github_unmapped_accounts"]
    assert "ON DELETE CASCADE" in table_sql["ticket_git_links"]

    # Exactly one system user (D-18): `github`, active, a member, and it can never log in. The
    # human rows are untouched.
    system = _q(
        db,
        "SELECT username, name, role, is_active, must_change_password, token_version, "
        "password_hash FROM users WHERE is_system = 1",
    )
    assert len(system) == 1
    username, name, role, active, mcp, tv, password_hash = system[0]
    assert (username, name, role, active, mcp, tv) == ("github", "GitHub", "member", 1, 0, 0)
    for guess in ("", "github", "!system-account-no-login", password_hash):
        assert not verify_password(guess, password_hash)
    assert _q(db, "SELECT username, is_system FROM users WHERE is_system = 0 ORDER BY id") == [
        ("andrew", 0),
        ("zed", 0),
    ]

    # Link identity is a partial unique index per kind (RESEARCH Pitfall 5).
    _exec(db, (_INSERT_LINK, ("branch", None, "feat/UL-1-x")))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (_INSERT_LINK, ("branch", None, "feat/UL-1-x")))
    _exec(db, (_INSERT_LINK, ("pr", 7, "feat/UL-1-x")))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (_INSERT_LINK, ("pr", 7, "feat/UL-1-other")))
    _exec(db, (_INSERT_LINK, ("pr", 8, "feat/UL-1-x")))
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (_INSERT_LINK, ("tag", None, "v1")))
    assert _q(
        db,
        "SELECT kind, pr_number, source, review_state, ci_state, draft, drives, "
        "requested_reviewers_json, reviews_json, checks_json FROM ticket_git_links ORDER BY id",
    ) == [
        ("branch", None, "webhook", "none", "none", 0, 0, "[]", "{}", "{}"),
        ("pr", 7, "webhook", "none", "none", 0, 0, "[]", "{}", "{}"),
        ("pr", 8, "webhook", "none", "none", 0, 0, "[]", "{}", "{}"),
    ]
    # Deleting the ticket cascades to its links (foreign keys on, as the app runs them).
    con = sqlite3.connect(db)
    try:
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("DELETE FROM notifications")
        con.execute("DELETE FROM activity_events")
        con.execute("DELETE FROM tickets WHERE id = 1")
        con.commit()
    finally:
        con.close()
    assert _q(db, "SELECT count(*) FROM ticket_git_links") == [(0,)]

    # The other uniques and CHECKs.
    run = (
        "INSERT INTO scheduled_runs (job, period_key, status, started_at) "
        "VALUES ('friday_drafts', '2026-W46', ?, datetime('now'))"
    )
    _exec(db, (run, ("done",)))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (run, ("running",)))
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (run.replace("2026-W46", "2026-W47"), ("stuck",)))
    assert _q(db, "SELECT attempts FROM scheduled_runs") == [(0,)]
    delivery = (
        "INSERT INTO github_deliveries (delivery_id, event, received_at, status) "
        "VALUES ('d-1', 'push', datetime('now'), ?)"
    )
    _exec(db, (delivery, ("pending",)))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (delivery, ("pending",)))
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (delivery.replace("'d-1'", "'d-2'"), ("lost",)))
    unmapped = (
        "INSERT INTO github_unmapped_accounts (github_user_id, login, first_seen, last_seen) "
        "VALUES (42, ?, datetime('now'), datetime('now'))"
    )
    _exec(db, (unmapped, ("octo",)))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (unmapped, ("octo-renamed",)))
    _exec(db, ("UPDATE users SET github_login = 'Octo', github_user_id = 42 WHERE id = 1", ()))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, ("UPDATE users SET github_login = 'octo' WHERE id = 2", ()))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, ("UPDATE users SET github_user_id = 42 WHERE id = 2", ()))


def test_0012_system_user_avoids_a_human_named_github(db: Path):
    _ok(db, "upgrade", "0011")
    _exec(db, (_INSERT_USER, ("GitHub", "A human")))

    _ok(db, "upgrade", "0012")

    assert _q(db, "SELECT username, is_system FROM users ORDER BY id") == [
        ("GitHub", 0),
        ("github-system", 1),
    ]


def test_0012_downgrade_restores_notifications(db: Path):
    _ok(db, "upgrade", "0011")
    _seed_0011(db)
    _ok(db, "upgrade", "head")
    _exec(
        db,
        (
            "INSERT INTO notifications (user_id, event_id, reason, link, created_at) "
            "VALUES (1, NULL, 'report_reminder', '/report', datetime('now'))",
            (),
        ),
    )
    triggers = _names(db, "trigger")

    _ok(db, "downgrade", "0011")

    assert _version(db) == "0011"
    assert _event_id_notnull(db) == 1
    assert "link" not in _columns(db, "notifications")
    # The reminder rows are gone; the ticket notifications and the tickets are kept.
    assert _q(db, "SELECT id, user_id, event_id, reason FROM notifications ORDER BY id") == [
        (1, 1, 1, "assigned"),
        (2, 2, 1, "mention"),
    ]
    assert _q(db, "SELECT id, title FROM tickets") == [(1, "Kept")]
    assert _names(db, "index") >= NOTIFICATION_INDEXES
    assert _names(db, "trigger") == triggers - DOCS_TRIGGERS - FLOW_TRIGGERS - CAL_TRIGGERS
    with pytest.raises(sqlite3.IntegrityError, match="NOT NULL"):
        _exec(db, (_INSERT_NOTE, (1, None, "report_reminder")))
    # The Phase 4 tables, indexes and users columns are gone; the system user row stays (events
    # may name it) but is inactive.
    assert not GITHUB_TABLES & _names(db, "table")
    assert not GITHUB_INDEXES & _names(db, "index")
    assert not USER_GITHUB_COLUMNS & _columns(db, "users")
    assert "uq_users_username_lower" in _names(db, "index")
    assert _q(db, "SELECT username, is_active FROM users ORDER BY id") == [
        ("andrew", 1),
        ("zed", 1),
        ("github", 0),
    ]

    # Re-upgrading re-adopts that row instead of creating a second system account.
    _ok(db, "upgrade", "head")
    assert _version(db) == HEAD
    assert _event_id_notnull(db) == 0
    assert _q(db, "SELECT username, is_active FROM users WHERE is_system = 1") == [("github", 1)]
    assert _q(db, "SELECT count(*) FROM users") == [(3,)]


# ── 0013: docs (D-04, D-19) ──────────────────────────────────────────────────

DOCS_TABLES = {"doc_pages", "doc_page_versions", "doc_sections", "doc_comments"}
DOCS_INDEXES = {"ix_doc_sections_page_id", "ix_doc_comments_page_id"}
_INSERT_PAGE = (
    "INSERT INTO doc_pages (path, title, source, spec_labels, created_at, updated_at) "
    "VALUES (?, ?, 'team', '[]', datetime('now'), datetime('now'))"
)
_INSERT_VERSION = (
    "INSERT INTO doc_page_versions (page_id, version, title, body_md, spec_labels, created_at) "
    "VALUES (1, 1, 'Login', '# Login', '[]', datetime('now'))"
)
_INSERT_SECTION = (
    "INSERT INTO doc_sections (page_id, anchor, heading, level, position, text) "
    "VALUES (1, 'refresh', 'Refresh', 2, 1, 'single-flight token refresh')"
)


def test_0013_upgrade_from_0012_creates_the_docs_schema(db: Path):
    _ok(db, "upgrade", "0012")
    _exec(db, (_INSERT_USER, ("andrew", "Andrew")), (_INSERT_TICKET, ("Kept",)))
    users = _q(db, "SELECT id, username FROM users ORDER BY id")

    _ok(db, "upgrade", "0013")

    assert _version(db) == "0013"
    assert _names(db, "table") >= DOCS_TABLES | {"doc_sections_fts"}
    assert _names(db, "index") >= DOCS_INDEXES
    assert _names(db, "trigger") >= ALL_TRIGGERS | APPEND_ONLY_TRIGGERS | (
        DOCS_TRIGGERS - _STEM_TRIGGERS
    )
    assert _q(db, "SELECT id, username FROM users ORDER BY id") == users
    assert _q(db, "SELECT id, title FROM tickets") == [(1, "Kept")]
    assert "visibility" in _columns(db, "doc_pages")
    assert "visibility" in _columns(db, "doc_page_versions")
    assert "lead_only" in _columns(db, "doc_comments")  # R2 WR-05
    assert _q(db, "SELECT visibility FROM doc_pages") == []

    _exec(db, (_INSERT_PAGE, ("product/login", "Login")), (_INSERT_VERSION, ()))
    assert _q(
        db, "SELECT kind, visibility, position, current_version, revision FROM doc_pages"
    ) == [("page", "team", 0, 0, 1)]
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        _exec(db, ("UPDATE doc_page_versions SET body_md = 'rewritten'", ()))
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        _exec(db, ("DELETE FROM doc_page_versions", ()))
    assert _q(db, "SELECT body_md FROM doc_page_versions") == [("# Login",)]
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(
            db,
            (
                "INSERT INTO doc_pages (path, title, source, visibility, spec_labels, created_at, "
                "updated_at) VALUES ('tracker/x', 'X', 'repo', 'lead', '[]', datetime('now'), "
                "datetime('now'))",
                (),
            ),
        )

    _exec(db, (_INSERT_SECTION, ()))
    assert _q(db, "SELECT rowid FROM doc_sections_fts WHERE doc_sections_fts MATCH 'flight'") == [
        (1,)
    ]
    _exec(db, ("DELETE FROM doc_sections", ()))
    assert _q(db, "SELECT rowid FROM doc_sections_fts WHERE doc_sections_fts MATCH 'flight'") == []


def test_0013_downgrade_drops_only_the_docs_schema(db: Path):
    _ok(db, "upgrade", "head")
    _exec(
        db,
        (_INSERT_USER, ("andrew", "Andrew")),
        (_INSERT_TICKET, ("Kept",)),
        (_INSERT_PAGE, ("product/login", "Login")),
        (_INSERT_VERSION, ()),
        (_INSERT_SECTION, ()),
    )
    triggers = _names(db, "trigger")

    _ok(db, "downgrade", "0012")

    assert _version(db) == "0012"
    assert not (DOCS_TABLES | {"doc_sections_fts"}) & _names(db, "table")
    assert not [t for t in _names(db, "table") if t.startswith("doc_")]
    assert not DOCS_INDEXES & _names(db, "index")
    assert not DOCS_TRIGGERS & _names(db, "trigger")
    assert _names(db, "trigger") == triggers - DOCS_TRIGGERS - FLOW_TRIGGERS - CAL_TRIGGERS
    assert _names(db, "trigger") >= ALL_TRIGGERS | APPEND_ONLY_TRIGGERS
    assert _q(db, "SELECT id, title FROM tickets") == [(1, "Kept")]

    _ok(db, "upgrade", "head")
    assert _version(db) == HEAD
    assert _names(db, "trigger") >= ALL_TRIGGERS | APPEND_ONLY_TRIGGERS | DOCS_TRIGGERS


# ── 0014: docs search dual index (05 WR-01, R2 WR-02) ────────────────────────

_FTS_SQL = "SELECT sql FROM sqlite_master WHERE name = 'doc_sections_fts'"
_STEM_SQL = "SELECT sql FROM sqlite_master WHERE name = 'doc_sections_stem_fts'"
_PREFIX = "SELECT rowid FROM doc_sections_fts WHERE doc_sections_fts MATCH ?"
_STEM = "SELECT rowid FROM doc_sections_stem_fts WHERE doc_sections_stem_fts MATCH ?"
_INSERT_SECTION_2 = (
    "INSERT INTO doc_sections (page_id, anchor, heading, level, position, text) "
    "VALUES (1, 'conventions', 'Conventions', 2, 2, 'authentication and migrations')"
)


def test_0014_builds_the_unstemmed_and_the_stemmed_docs_index_and_keeps_every_section(db: Path):
    _ok(db, "upgrade", "0013")
    _exec(
        db,
        (_INSERT_PAGE, ("product/login", "Login")),
        (_INSERT_SECTION, ()),
        (_INSERT_SECTION_2, ()),
    )
    # Porter stems: a partly typed word finds nothing under 0013.
    assert _q(db, _PREFIX, ('"authenticat"*',)) == []
    tickets_sql = _q(
        db, "SELECT sql FROM sqlite_master WHERE name IN ('tickets_fts', 'comments_fts')"
    )
    triggers = _names(db, "trigger")

    _ok(db, "upgrade", "0014")

    assert _version(db) == "0014"
    [(sql,)] = _q(db, _FTS_SQL)
    assert "unicode61 remove_diacritics 2" in sql and "porter" not in sql
    [(stem_sql,)] = _q(db, _STEM_SQL)
    assert "porter unicode61 remove_diacritics 2" in stem_sql
    # The existing sections were refilled from doc_sections, and prefixes now match.
    assert _q(db, _PREFIX, ('"authenticat"*',)) == [(2,)]
    assert _q(db, _PREFIX, ('"conventi"*',)) == [(2,)]
    assert _q(db, _PREFIX, ("flight",)) == [(1,)]
    # The stem index was refilled too: a longer inflected word finds the stored form.
    assert _q(db, _STEM, ('"migration"',)) == [(2,)]
    assert _q(db, _STEM, ('"authenticated"',)) == [(2,)]
    assert _q(db, _PREFIX, ('"authenticated"*',)) == []
    # The triggers follow the new table, the stem index has its own three; tickets and comments
    # FTS are untouched.
    assert _names(db, "trigger") == triggers | _STEM_TRIGGERS
    assert _q(
        db, "SELECT sql FROM sqlite_master WHERE name IN ('tickets_fts', 'comments_fts')"
    ) == (tickets_sql)
    _exec(db, ("DELETE FROM doc_sections WHERE id = 1", ()))
    assert _q(db, _PREFIX, ("flight",)) == []
    _exec(db, ("UPDATE doc_sections SET text = 'refreshed tokens' WHERE id = 2", ()))
    assert _q(db, _PREFIX, ('"refresh"*',)) == [(2,)]
    assert _q(db, _PREFIX, ('"authenticat"*',)) == []
    assert _q(db, _STEM, ('"refreshing"',)) == [(2,)]
    assert _q(db, _STEM, ("flight",)) == []

    _ok(db, "downgrade", "0013")
    [(sql,)] = _q(db, _FTS_SQL)
    assert "porter unicode61" in sql
    assert _q(db, _PREFIX, ("refreshed",)) == [(2,)]
    assert _q(db, _STEM_SQL) == []
    assert _names(db, "trigger") == triggers

    _ok(db, "upgrade", "head")
    assert _q(db, _STEM, ('"refreshing"',)) == [(2,)]


# ── 0015: sign-in (D-01 as amended by D-27, D-06, D-13 + A4/A5, D-21) ────────────

SIGNIN_TABLES = {"auth_links", "outbound_emails"}
SIGNIN_INDEXES = {
    "uq_users_email_lower",
    "uq_users_telegram_lower",
    "ix_auth_links_user_purpose",
    "ix_outbound_emails_status_next",
}
USER_SIGNIN_COLUMNS = {"email", "email_verified_at", "telegram_handle", "self_registered_at"}
_INSERT_EVENTLESS = (
    "INSERT INTO notifications (user_id, event_id, reason, link, subject_user_id, created_at) "
    "VALUES (?, NULL, ?, ?, ?, datetime('now'))"
)
_INSERT_AUTH_LINK = (
    "INSERT INTO auth_links (user_id, purpose, token_hash, created_at, expires_at) "
    "VALUES (1, ?, ?, datetime('now'), datetime('now', '+15 minutes'))"
)
_INSERT_OUTBOUND = (
    "INSERT INTO outbound_emails (kind, to_email, subject, idempotency_key, created_at, "
    "next_attempt_at) VALUES ('login_link', 'a@x.io', 'Sign in', ?, datetime('now'), "
    "datetime('now'))"
)
_NOTE_COLUMNS = "id, user_id, event_id, reason, link, read_at, created_at"


def _seed_0014(db: Path) -> None:
    _exec(
        db,
        (_INSERT_USER, ("andrew", "Andrew")),
        (_INSERT_USER, ("zed", "Zed")),
        (_INSERT_TICKET, ("Kept",)),
        (
            "INSERT INTO activity_events (ticket_id, actor_id, kind, payload_json, created_at) "
            "VALUES (1, 1, 'CREATE', '{}', datetime('now'))",
            (),
        ),
        (_INSERT_NOTE, (2, 1, "assigned")),
        (
            "INSERT INTO notifications (user_id, event_id, reason, link, created_at) "
            "VALUES (2, NULL, 'report_reminder', '/report', datetime('now'))",
            (),
        ),
    )


def test_0015_upgrade_from_0014_keeps_rows_and_adds_the_signin_schema(db: Path):
    _ok(db, "upgrade", "0014")
    _seed_0014(db)
    users = _q(db, "SELECT id, username, name, password_hash, is_active, is_system FROM users")
    notes = _q(db, f"SELECT {_NOTE_COLUMNS} FROM notifications ORDER BY id")
    triggers = _names(db, "trigger")
    assert triggers >= ALL_TRIGGERS | APPEND_ONLY_TRIGGERS | DOCS_TRIGGERS

    _ok(db, "upgrade", "0015")

    assert _version(db) == "0015"
    # Every users and notifications row and every trigger survive (the rebuild is notifications
    # only; users gets plain ADD COLUMNs).
    assert (
        _q(db, "SELECT id, username, name, password_hash, is_active, is_system FROM users") == users
    )
    assert _q(db, f"SELECT {_NOTE_COLUMNS} FROM notifications ORDER BY id") == notes
    assert _names(db, "trigger") == triggers
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Kept'") == [(1,)]

    assert _columns(db, "users") >= USER_SIGNIN_COLUMNS
    assert _q(db, "SELECT DISTINCT email, telegram_handle, self_registered_at FROM users") == [
        (None, None, None)
    ]
    assert _names(db, "table") >= SIGNIN_TABLES
    assert _names(db, "index") >= SIGNIN_INDEXES | NOTIFICATION_INDEXES
    assert "subject_user_id" in _columns(db, "notifications")
    assert _q(db, "SELECT DISTINCT subject_user_id FROM notifications") == [(None,)]
    fks = {(r[2], r[3], r[6]) for r in _q(db, "PRAGMA foreign_key_list(notifications)")}
    assert fks == {
        ("users", "user_id", "CASCADE"),
        ("activity_events", "event_id", "CASCADE"),
        ("users", "subject_user_id", "SET NULL"),
    }
    table_sql = dict(_q(db, "SELECT name, sql FROM sqlite_master WHERE type = 'table'"))
    assert "uq_auth_links_token_hash" in table_sql["auth_links"]
    assert "ON DELETE CASCADE" in table_sql["auth_links"]
    assert "uq_outbound_emails_idempotency_key" in table_sql["outbound_emails"]

    # The second event-less reason (D-21) carries who registered; any other reason still needs
    # an event.
    _exec(db, (_INSERT_EVENTLESS, (1, "member_joined", "/users?user=2", 2)))
    assert _q(
        db,
        "SELECT user_id, reason, link, subject_user_id FROM notifications "
        "WHERE reason = 'member_joined'",
    ) == [(1, "member_joined", "/users?user=2", 2)]
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (_INSERT_EVENTLESS, (1, "watching", None, None)))

    # Emails and Telegram handles are unique regardless of letter case.
    _exec(db, ("UPDATE users SET email = 'Ivan@Example.com' WHERE id = 1", ()))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, ("UPDATE users SET email = 'ivan@example.COM' WHERE id = 2", ()))
    _exec(db, ("UPDATE users SET telegram_handle = 'Ivan_TG' WHERE id = 1", ()))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, ("UPDATE users SET telegram_handle = 'ivan_tg' WHERE id = 2", ()))

    # auth_links: three purposes only (no invites, D-27), one row per token hash.
    _exec(db, (_INSERT_AUTH_LINK, ("login", "h" * 64)))
    assert _q(db, "SELECT purpose, attempts, used_at, superseded_at FROM auth_links") == [
        ("login", 0, None, None)
    ]
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (_INSERT_AUTH_LINK, ("lead_login", "h" * 64)))
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (_INSERT_AUTH_LINK, ("invite", "i" * 64)))

    # outbound_emails: pending with no attempts by default, one row per idempotency key (A4).
    _exec(db, (_INSERT_OUTBOUND, ("outbound-1",)))
    assert _q(db, "SELECT status, attempts, sent_at FROM outbound_emails") == [("pending", 0, None)]
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (_INSERT_OUTBOUND, ("outbound-1",)))
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(
            db,
            (
                "UPDATE outbound_emails SET status = 'queued' WHERE idempotency_key = ?",
                ("outbound-1",),
            ),
        )


def test_0015_downgrade_restores_0014(db: Path):
    _ok(db, "upgrade", "0014")
    _seed_0014(db)
    _ok(db, "upgrade", "head")
    _exec(
        db,
        (_INSERT_EVENTLESS, (1, "member_joined", "/users?user=2", 2)),
        (
            "UPDATE users SET email = 'andrew@example.com', telegram_handle = 'andrew_tg' "
            "WHERE username = 'andrew'",
            (),
        ),
        (_INSERT_AUTH_LINK, ("login", "h" * 64)),
        (_INSERT_OUTBOUND, ("outbound-1",)),
    )
    triggers = _names(db, "trigger")

    _ok(db, "downgrade", "0014")

    assert _version(db) == "0014"
    # Only the member_joined rows go; the ticket notification and the report reminder stay.
    assert _q(db, "SELECT user_id, event_id, reason, link FROM notifications ORDER BY id") == [
        (2, 1, "assigned", None),
        (2, None, "report_reminder", "/report"),
    ]
    assert "subject_user_id" not in _columns(db, "notifications")
    assert _names(db, "index") >= NOTIFICATION_INDEXES
    assert not SIGNIN_TABLES & _names(db, "table")
    assert not SIGNIN_INDEXES & _names(db, "index")
    assert not USER_SIGNIN_COLUMNS & _columns(db, "users")
    assert _q(db, "SELECT username FROM users WHERE is_system = 0 ORDER BY id") == [
        ("andrew",),
        ("zed",),
    ]
    assert _q(db, "SELECT id, title FROM tickets") == [(1, "Kept")]
    assert _names(db, "trigger") == triggers - FLOW_TRIGGERS - CAL_TRIGGERS
    # The 0012 CHECK is back: an event-less member_joined is refused again.
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(
            db,
            (
                "INSERT INTO notifications (user_id, event_id, reason, created_at) "
                "VALUES (1, NULL, 'member_joined', datetime('now'))",
                (),
            ),
        )

    _ok(db, "upgrade", "head")
    assert _version(db) == HEAD
    assert _columns(db, "users") >= USER_SIGNIN_COLUMNS


# ── Roadmap: phases, phase_links, phase_imports, ticket_imports, tickets.phase_id (5.2) ─

ROADMAP_TABLES = {"phases", "phase_links", "phase_imports", "ticket_imports"}
ROADMAP_INDEXES = {
    "ix_phase_links_depends_on_id",
    "ix_phase_imports_phase_id",
    "ix_ticket_imports_ticket_id",
    "ix_tickets_phase_id",
}
_INSERT_PHASE = (
    "INSERT INTO phases (num, title, area, status, created_at, updated_at) "
    "VALUES (?, 'Тема — a, b', 'BACKEND', ?, datetime('now'), datetime('now'))"
)
_INSERT_IMPORT = (
    "INSERT INTO ticket_imports (ticket_id, source, source_key, imported_at) "
    "VALUES (1, 'roadmap', ?, datetime('now'))"
)


_INSERT_PHASE_IMPORT = (
    "INSERT INTO phase_imports (phase_id, source, source_key, imported_at) "
    "VALUES (?, 'roadmap', ?, datetime('now'))"
)


def test_roadmap_migration_upgrade_keeps_tickets_and_triggers(db: Path):
    _ok(db, "upgrade", ROADMAP_PREV)
    _exec(db, (_INSERT_USER, ("andrew", "Andrew")), (_INSERT_TICKET, ("Kept ticket",)))
    before = _q(db, "SELECT id, title, body_md, area, status, reporter_id FROM tickets")
    triggers = _names(db, "trigger")

    _ok(db, "upgrade", ROADMAP_REV)

    assert _version(db) == ROADMAP_REV
    assert _q(db, "SELECT id, title, body_md, area, status, reporter_id FROM tickets") == before
    assert _q(db, "SELECT phase_id FROM tickets") == [(None,)]
    assert _names(db, "trigger") == triggers
    assert _names(db, "trigger") >= ALL_TRIGGERS
    assert "phases" in {r[2] for r in _q(db, "PRAGMA foreign_key_list(tickets)")}
    assert _names(db, "table") >= ROADMAP_TABLES
    assert _names(db, "index") >= ROADMAP_INDEXES
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Kept'") == [(1,)]
    # The triggers still fire: a ticket written after the upgrade is searchable.
    _exec(db, (_INSERT_TICKET, ("Fresh roadmap ticket",)))
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Fresh'") == [(2,)]

    _exec(db, (_INSERT_PHASE, ("1", "TODO")), (_INSERT_PHASE, ("2", "DONE")))
    assert _q(db, "SELECT goal, success_criteria, spec_labels, optional, revision FROM phases") == [
        ("", "[]", "[]", 0, 1),
        ("", "[]", "[]", 0, 1),
    ]
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (_INSERT_PHASE, ("3", "VERIFYING")))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (_INSERT_PHASE, ("1", "TODO")))
    _exec(db, ("INSERT INTO phase_links (phase_id, depends_on_id) VALUES (2, 1)", ()))
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, ("INSERT INTO phase_links (phase_id, depends_on_id) VALUES (1, 1)", ()))
    _exec(db, (_INSERT_IMPORT, ("1:kept ticket",)))
    assert _q(db, "SELECT tz_refs, extra FROM ticket_imports") == [("[]", "{}")]
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (_INSERT_IMPORT, ("1:kept ticket",)))
    # phase_imports: unique by (source, the file's number); a deleted phase leaves its row.
    _exec(db, (_INSERT_PHASE_IMPORT, (1, "1")), (_INSERT_PHASE_IMPORT, (2, "2")))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (_INSERT_PHASE_IMPORT, (2, "1")))
    _exec(db, ("PRAGMA foreign_keys=ON", ()), ("DELETE FROM phases WHERE id = 2", ()))
    assert _q(db, "SELECT source_key, phase_id FROM phase_imports ORDER BY id") == [
        ("1", 1),
        ("2", None),
    ]
    # IN-01 (round 2): AUTOINCREMENT, so the deleted phase's id 2 is never handed out again.
    _exec(db, (_INSERT_PHASE, ("3", "TODO")))
    assert _q(db, "SELECT id FROM phases WHERE num = '3'") == [(3,)]
    table_sql = dict(_q(db, "SELECT name, sql FROM sqlite_master WHERE type = 'table'"))
    assert "AUTOINCREMENT" in table_sql["phases"]
    assert "AUTOINCREMENT" in table_sql["phase_imports"]


def test_roadmap_migration_downgrade_drops_only_the_roadmap_schema(db: Path):
    _ok(db, "upgrade", ROADMAP_REV)
    _exec(
        db,
        (_INSERT_USER, ("andrew", "Andrew")),
        (_INSERT_TICKET, ("Kept ticket",)),
        (_INSERT_PHASE, ("1", "TODO")),
        (_INSERT_IMPORT, ("1:kept ticket",)),
    )
    triggers = _names(db, "trigger")

    _ok(db, "downgrade", ROADMAP_PREV)

    assert _version(db) == ROADMAP_PREV
    assert not ROADMAP_TABLES & _names(db, "table")
    assert not ROADMAP_INDEXES & _names(db, "index")
    assert "phase_id" not in _columns(db, "tickets")
    assert _names(db, "trigger") == triggers
    assert _q(db, "SELECT id, title FROM tickets") == [(1, "Kept ticket")]
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Kept'") == [(1,)]

    _ok(db, "upgrade", ROADMAP_REV)
    assert _version(db) == ROADMAP_REV
    assert "phase_id" in _columns(db, "tickets")


# ── 0017: Telegram (D-01..D-04 as amended by A2 and A6) ─────────────────────────────

TELEGRAM_TABLES = {"telegram_link_tokens", "telegram_state", "outbound_telegram"}
TELEGRAM_INDEXES = {
    "uq_users_telegram_chat_id",
    "ix_telegram_link_tokens_user_purpose",
    "ix_outbound_telegram_status_not_before",
}
USER_TELEGRAM_COLUMNS = {
    "telegram_chat_id",
    "telegram_username",
    "telegram_linked_at",
    "telegram_notify",
}
_NOTE_COLUMNS_0015 = "id, user_id, event_id, reason, link, subject_user_id, read_at, created_at"
_NOTIFICATIONS_DDL = "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'notifications'"
_INSERT_TG_TOKEN = (
    "INSERT INTO telegram_link_tokens (user_id, purpose, token_hash, created_at, expires_at) "
    "VALUES (1, ?, ?, datetime('now'), datetime('now', '+30 minutes'))"
)
_INSERT_TG_OUTBOX = (
    "INSERT INTO outbound_telegram (kind, dedupe_key, not_before, created_at) "
    "VALUES (?, ?, datetime('now'), datetime('now'))"
)
_INSERT_WATCHING = (
    "INSERT INTO notifications (user_id, event_id, reason, created_at) "
    "VALUES (1, 1, 'watching', datetime('now'))"
)
_INSERT_EVENTLESS_WATCHING = (
    "INSERT INTO notifications (user_id, event_id, reason, created_at) "
    "VALUES (1, NULL, 'watching', datetime('now'))"
)


def _seed_0015(db: Path) -> None:
    """Two users, a ticket with its event, and three notices: an assignment, an event-less
    report reminder and an event-less member_joined."""
    _seed_0014(db)
    _exec(db, (_INSERT_EVENTLESS, (1, "member_joined", "/users?user=2", 2)))


def _max_note_id(db: Path) -> int:
    return _q(db, "SELECT MAX(id) FROM notifications")[0][0]


def test_0017_upgrade_from_0016_keeps_rows_and_adds_the_telegram_schema(db: Path):
    _ok(db, "upgrade", "0016")
    _seed_0015(db)
    users = _q(db, "SELECT id, username, name, password_hash, is_active, is_system FROM users")
    notes = _q(db, f"SELECT {_NOTE_COLUMNS_0015} FROM notifications ORDER BY id")
    assert len(notes) == 3
    triggers = _names(db, "trigger")
    assert triggers >= ALL_TRIGGERS | APPEND_ONLY_TRIGGERS | DOCS_TRIGGERS
    assert "AUTOINCREMENT" not in _q(db, _NOTIFICATIONS_DDL)[0][0]

    _ok(db, "upgrade", "0017")

    assert _version(db) == "0017"
    # Every users and notifications row and every trigger survive (users gets plain ADD COLUMNs,
    # notifications is rebuilt with its ids).
    assert (
        _q(db, "SELECT id, username, name, password_hash, is_active, is_system FROM users") == users
    )
    assert _q(db, f"SELECT {_NOTE_COLUMNS_0015} FROM notifications ORDER BY id") == notes
    assert _names(db, "trigger") == triggers
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Kept'") == [(1,)]

    # users: the four columns, existing users with DMs on and nothing bound (D-01).
    assert _columns(db, "users") >= USER_TELEGRAM_COLUMNS
    assert _q(
        db,
        "SELECT DISTINCT telegram_chat_id, telegram_username, telegram_linked_at, telegram_notify "
        "FROM users",
    ) == [(None, None, None, 1)]
    assert _names(db, "table") >= TELEGRAM_TABLES
    assert _names(db, "index") >= TELEGRAM_INDEXES | NOTIFICATION_INDEXES | SIGNIN_INDEXES

    # notifications: AUTOINCREMENT (A2), the 0015 CHECK and both cascades kept.
    ddl = _q(db, _NOTIFICATIONS_DDL)[0][0]
    assert "AUTOINCREMENT" in ddl
    assert "ck_notifications_event_or_reminder" in ddl
    fks = {(r[2], r[3], r[6]) for r in _q(db, "PRAGMA foreign_key_list(notifications)")}
    assert fks == {
        ("users", "user_id", "CASCADE"),
        ("activity_events", "event_id", "CASCADE"),
        ("users", "subject_user_id", "SET NULL"),
    }

    # telegram_state: one row, the watermark at the newest notice so nothing replays (D-03).
    assert _q(
        db, "SELECT id, notify_watermark, update_offset, last_update_at FROM telegram_state"
    ) == [(1, _max_note_id(db), None, None)]
    # The binding generation starts at 0 (outbox HI-02).
    assert _q(db, "SELECT team_binding_gen FROM telegram_state") == [(0,)]
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, ("INSERT INTO telegram_state (id, notify_watermark) VALUES (2, 0)", ()))

    # One chat, one account; any number of unbound users.
    _exec(db, ("UPDATE users SET telegram_chat_id = 4242 WHERE username = 'andrew'", ()))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, ("UPDATE users SET telegram_chat_id = 4242 WHERE username = 'zed'", ()))
    _exec(db, (_INSERT_USER, ("ivan", "Ivan")), (_INSERT_USER, ("olga", "Olga")))
    assert _q(
        db,
        "SELECT username FROM users WHERE username IN ('ivan', 'olga') "
        "AND telegram_chat_id IS NULL ORDER BY id",
    ) == [("ivan",), ("olga",)]

    # telegram_link_tokens: two purposes, one row per token hash.
    _exec(db, (_INSERT_TG_TOKEN, ("user_link", "h" * 64)))
    assert _q(db, "SELECT purpose, used_at, superseded_at FROM telegram_link_tokens") == [
        ("user_link", None, None)
    ]
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (_INSERT_TG_TOKEN, ("team_chat", "h" * 64)))
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (_INSERT_TG_TOKEN, ("invite", "i" * 64)))

    # outbound_telegram: pending with no attempts by default, CHECKed kind and status, one row
    # per dedupe key.
    _exec(db, (_INSERT_TG_OUTBOX, ("dm", "n:1")))
    assert _q(
        db, "SELECT kind, status, attempts, sent_at, binding_gen, chat_title FROM outbound_telegram"
    ) == [("dm", "pending", 0, None, None, None)]
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (_INSERT_TG_OUTBOX, ("team_report", "n:1")))
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (_INSERT_TG_OUTBOX, ("email", "n:2")))
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, ("UPDATE outbound_telegram SET status = 'queued' WHERE dedupe_key = 'n:1'", ()))

    # The event-less rule of 0015 still holds after the rebuild.
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (_INSERT_EVENTLESS_WATCHING, ()))


def test_0017_notification_ids_are_never_reused(db: Path):
    # An empty database seeds the watermark at 0.
    _ok(db, "upgrade", "head")
    assert _q(db, "SELECT id, notify_watermark FROM telegram_state") == [(1, 0)]
    db.unlink()

    # The premise: on 0015 a deleted top id is handed out again.
    _ok(db, "upgrade", "0016")
    _seed_0015(db)
    top = _max_note_id(db)
    _exec(db, ("DELETE FROM notifications WHERE id = ?", (top,)), (_INSERT_WATCHING, ()))
    assert _max_note_id(db) == top

    # After 0016 it never is, also for rows copied by the rebuild (A2).
    _ok(db, "upgrade", "0017")
    assert _q(db, "SELECT notify_watermark FROM telegram_state") == [(top,)]
    _exec(db, ("DELETE FROM notifications WHERE id = ?", (top,)), (_INSERT_WATCHING, ()))
    assert _max_note_id(db) == top + 1
    _exec(db, ("DELETE FROM notifications", ()), (_INSERT_WATCHING, ()))
    assert _q(db, "SELECT id FROM notifications") == [(top + 2,)]


def test_0017_downgrade_restores_0016(db: Path):
    _ok(db, "upgrade", "0016")
    _seed_0015(db)
    _ok(db, "upgrade", "head")
    _exec(
        db,
        (_INSERT_WATCHING, ()),
        (
            "UPDATE users SET telegram_chat_id = 4242, telegram_username = 'andrew_tg', "
            "telegram_linked_at = datetime('now'), telegram_notify = 0 WHERE username = 'andrew'",
            (),
        ),
        (_INSERT_TG_TOKEN, ("user_link", "h" * 64)),
        (_INSERT_TG_OUTBOX, ("dm", "n:1")),
        ("UPDATE telegram_state SET update_offset = 99, team_chat_id = -100123 WHERE id = 1", ()),
    )
    notes = _q(db, f"SELECT {_NOTE_COLUMNS_0015} FROM notifications ORDER BY id")
    assert len(notes) == 4
    triggers = _names(db, "trigger")

    _ok(db, "downgrade", "0016")

    assert _version(db) == "0016"
    assert not TELEGRAM_TABLES & _names(db, "table")
    assert not TELEGRAM_INDEXES & _names(db, "index")
    assert not USER_TELEGRAM_COLUMNS & _columns(db, "users")
    # Every notice is kept, with its id; notifications is a plain INTEGER PRIMARY KEY again.
    assert _q(db, f"SELECT {_NOTE_COLUMNS_0015} FROM notifications ORDER BY id") == notes
    ddl = _q(db, _NOTIFICATIONS_DDL)[0][0]
    assert "AUTOINCREMENT" not in ddl
    assert "ck_notifications_event_or_reminder" in ddl
    assert _names(db, "index") >= NOTIFICATION_INDEXES | SIGNIN_INDEXES
    fks = {(r[2], r[3], r[6]) for r in _q(db, "PRAGMA foreign_key_list(notifications)")}
    assert fks == {
        ("users", "user_id", "CASCADE"),
        ("activity_events", "event_id", "CASCADE"),
        ("users", "subject_user_id", "SET NULL"),
    }
    assert _q(db, "SELECT username FROM users WHERE is_system = 0 ORDER BY id") == [
        ("andrew",),
        ("zed",),
    ]
    assert _q(db, "SELECT id, title FROM tickets") == [(1, "Kept")]
    # The downgrade below the flow migration (Phase 5.4) also drops its append-only triggers.
    assert _names(db, "trigger") == triggers - FLOW_TRIGGERS - CAL_TRIGGERS
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (_INSERT_EVENTLESS_WATCHING, ()))

    # And up again: the watermark is re-seeded at the newest notice.
    _ok(db, "upgrade", "head")
    assert _version(db) == HEAD
    assert _q(db, "SELECT notify_watermark FROM telegram_state") == [(_max_note_id(db),)]
    assert _q(db, "SELECT DISTINCT telegram_chat_id, telegram_notify FROM users") == [(None, 1)]


# ── ТЗ coverage: tz_items, ticket_tz_links, tz_link_imports (5.3) ────────────

TZ_TABLES = {"tz_items", "ticket_tz_links", "tz_link_imports"}
TZ_INDEXES = {"ix_ticket_tz_links_tz_item_id"}
_INSERT_TZ_ITEM = (
    "INSERT INTO tz_items (code, section, text, created_at, updated_at) "
    "VALUES (?, 'CHAT', 'Создание каналов', datetime('now'), datetime('now'))"
)
_INSERT_TZ_LINK = (
    "INSERT INTO ticket_tz_links (ticket_id, tz_item_id, created_at) VALUES (?, ?, datetime('now'))"
)


def test_tz_migration_upgrade_keeps_tickets_and_triggers(db: Path):
    _ok(db, "upgrade", TZ_PREV)
    _exec(db, (_INSERT_USER, ("andrew", "Andrew")), (_INSERT_TICKET, ("Kept ticket",)))
    before = _q(db, "SELECT id, title, body_md, area, status, reporter_id FROM tickets")
    columns = _columns(db, "tickets")
    triggers = _names(db, "trigger")

    _ok(db, "upgrade", TZ_REV)

    assert _version(db) == TZ_REV
    assert _q(db, "SELECT id, title, body_md, area, status, reporter_id FROM tickets") == before
    assert _columns(db, "tickets") == columns
    assert _names(db, "trigger") == triggers
    assert _names(db, "trigger") >= ALL_TRIGGERS
    assert _names(db, "table") >= TZ_TABLES
    assert _names(db, "index") >= TZ_INDEXES
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Kept'") == [(1,)]
    # The triggers still fire: a ticket written after the upgrade is searchable.
    _exec(db, (_INSERT_TICKET, ("Fresh tz ticket",)))
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Fresh'") == [(2,)]

    _exec(db, (_INSERT_TZ_ITEM, ("TZ-CHAT-01",)), (_INSERT_TZ_ITEM, ("TZ-CHAT-02",)))
    assert _q(db, "SELECT code, status, optional, spec_line FROM tz_items ORDER BY id") == [
        ("TZ-CHAT-01", "NOT_STARTED", 0, None),
        ("TZ-CHAT-02", "NOT_STARTED", 0, None),
    ]
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(
            db,
            (
                "INSERT INTO tz_items (code, section, text, status, created_at, updated_at) "
                "VALUES ('TZ-CHAT-09', 'CHAT', 't', 'VERIFYING', datetime('now'), datetime('now'))",
                (),
            ),
        )
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (_INSERT_TZ_ITEM, ("TZ-CHAT-01",)))
    table_sql = dict(_q(db, "SELECT name, sql FROM sqlite_master WHERE type = 'table'"))
    assert "AUTOINCREMENT" in table_sql["tz_items"]

    # Links: both tickets link item 1, ticket 2 links item 2; deleting ticket 1 drops its link.
    _exec(db, (_INSERT_TZ_LINK, (1, 1)), (_INSERT_TZ_LINK, (2, 1)), (_INSERT_TZ_LINK, (2, 2)))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (_INSERT_TZ_LINK, (1, 1)))
    _exec(db, (_INSERT_IMPORT, ("1:kept ticket",)))
    _exec(
        db,
        (
            "INSERT INTO tz_link_imports (ticket_import_id, tz_item_id, imported_at) "
            "VALUES (1, 1, datetime('now'))",
            (),
        ),
    )
    _exec(
        db,
        ("PRAGMA foreign_keys=ON", ()),
        ("DELETE FROM tickets WHERE id = 1", ()),
    )
    assert _q(db, "SELECT ticket_id, tz_item_id FROM ticket_tz_links ORDER BY 1, 2") == [
        (2, 1),
        (2, 2),
    ]
    # The import record survives the ticket (ticket_imports.ticket_id is SET NULL) ...
    assert _q(db, "SELECT ticket_import_id, tz_item_id FROM tz_link_imports") == [(1, 1)]
    # ... and deleting the item drops its links and its import records.
    _exec(db, ("PRAGMA foreign_keys=ON", ()), ("DELETE FROM tz_items WHERE id = 1", ()))
    assert _q(db, "SELECT ticket_id, tz_item_id FROM ticket_tz_links") == [(2, 2)]
    assert _q(db, "SELECT * FROM tz_link_imports") == []


def test_tz_migration_downgrade_drops_only_the_tz_schema(db: Path):
    _ok(db, "upgrade", TZ_REV)
    _exec(
        db,
        (_INSERT_USER, ("andrew", "Andrew")),
        (_INSERT_TICKET, ("Kept ticket",)),
        (_INSERT_TZ_ITEM, ("TZ-CHAT-01",)),
        (_INSERT_TZ_LINK, (1, 1)),
    )
    tables = _names(db, "table")
    indexes = _names(db, "index")
    columns = _columns(db, "tickets")
    triggers = _names(db, "trigger")

    _ok(db, "downgrade", TZ_PREV)

    assert _version(db) == TZ_PREV
    assert _names(db, "table") == tables - TZ_TABLES
    # The tables' own sqlite_autoindex_* (their primary and unique keys) go with them.
    autoindexes = {
        i for i in indexes if i.startswith(("sqlite_autoindex_tz_", "sqlite_autoindex_ticket_tz_"))
    }
    assert _names(db, "index") == indexes - TZ_INDEXES - autoindexes
    assert _columns(db, "tickets") == columns
    assert _names(db, "trigger") == triggers
    assert _names(db, "table") >= ROADMAP_TABLES
    assert _q(db, "SELECT id, title FROM tickets") == [(1, "Kept ticket")]
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Kept'") == [(1,)]

    _ok(db, "upgrade", TZ_REV)
    assert _version(db) == TZ_REV
    assert _names(db, "table") >= TZ_TABLES
    assert _q(db, "SELECT count(*) FROM tz_items") == [(0,)]


# ── Flow (5.4): the lead's WIP settings, overrides and their append-only history ─────
# These tests use only FLOW_REV and FLOW_PREV (read from `*_daily.py`), so they do not move when
# HEAD does.

FLOW_TABLES = {
    "team_settings",
    "team_settings_overrides",
    "team_settings_changes",
    "daily_posts",
    "daily_post_tickets",
}
FLOW_INDEXES = {
    "ix_team_settings_changes_changed_at",
    "ix_daily_posts_day",
    "ix_daily_post_tickets_ticket_section",
}
_INSERT_CHANGE = (
    "INSERT INTO team_settings_changes (field, old_value, new_value, changed_by, changed_at) "
    "VALUES ('wip_review_limit', NULL, 7, 1, datetime('now'))"
)
_INSERT_OVERRIDE = (
    "INSERT INTO team_settings_overrides (user_id, wip_person_limit, updated_at) "
    "VALUES (1, ?, datetime('now'))"
)
_INSERT_DAILY = (
    "INSERT INTO daily_posts (user_id, day, created_at, updated_at) "
    "VALUES (1, ?, datetime('now'), datetime('now'))"
)
_INSERT_DAILY_TICKET = (
    "INSERT INTO daily_post_tickets (post_id, ticket_id, section) VALUES (?, ?, ?)"
)


_FLOW_NOTE_COLUMNS = "id, user_id, event_id, reason, link, subject_user_id, read_at, created_at"


def _notification_fks(db: Path) -> set[tuple]:
    """(table, from, to, on_delete) of each notifications FK. A set: the batch rebuild may
    write the FKs in another order (the subprocess's hash seed), which changes the PRAGMA ids."""
    return {(r[2], r[3], r[4], r[6]) for r in _q(db, "PRAGMA foreign_key_list(notifications)")}


def _seed_flow_notifications(db: Path) -> None:
    """A ticket notification, a report reminder and a member_joined notice (users 1 and 2)."""
    _exec(
        db,
        (_INSERT_USER, ("zed", "Zed")),
        (
            "INSERT INTO activity_events (ticket_id, actor_id, kind, payload_json, created_at) "
            "VALUES (1, 1, 'CREATE', '{}', datetime('now'))",
            (),
        ),
        (_INSERT_NOTE, (2, 1, "assigned")),
        ("UPDATE notifications SET read_at = datetime('now') WHERE user_id = 2", ()),
        (_INSERT_EVENTLESS, (2, "report_reminder", "/report", None)),
        (_INSERT_EVENTLESS, (1, "member_joined", "/users?user=2", 2)),
    )


def _autoincrement(db: Path, table: str) -> tuple[bool, int | None]:
    """Whether `table` is AUTOINCREMENT (its DDL in `sqlite_master`) and its `sqlite_sequence`
    high-water mark (None when it has no row there)."""
    sql = dict(_q(db, "SELECT name, sql FROM sqlite_master WHERE type = 'table'"))[table]
    has_sequence = bool(_q(db, "SELECT 1 FROM sqlite_master WHERE name = 'sqlite_sequence'"))
    seq = _q(db, "SELECT seq FROM sqlite_sequence WHERE name = ?", (table,)) if has_sequence else []
    return "AUTOINCREMENT" in sql.upper(), seq[0][0] if seq else None


def _assert_notifications_autoincrement_kept(db: Path, before: tuple[bool, int | None]) -> None:
    """D-27: the batch rebuild of `notifications` keeps whatever AUTOINCREMENT it had, and its
    `sqlite_sequence` high-water mark. The flow tests make the table AUTOINCREMENT at the
    previous revision (`_make_notifications_autoincrement`, the shape Phase 6 leaves it in) and
    delete the top row, so the mark is above `max(id)` and a reset to `max(id)` shows."""
    after = _autoincrement(db, "notifications")
    assert after[0] == before[0], "the notifications rebuild changed its AUTOINCREMENT flag"
    if before[0] and before[1] is not None:
        # The high-water mark survives too, so no id is ever handed out again.
        assert after[1] is not None and after[1] >= before[1]


def _make_notifications_autoincrement(db: Path) -> None:
    """Rebuild `notifications` as AUTOINCREMENT, the shape Phase 6 (the Telegram watermark)
    leaves it in: the same DDL with `id … PRIMARY KEY AUTOINCREMENT`, rows and indexes copied.
    Plain sqlite3, foreign keys off (the default). A no-op when the table is already
    AUTOINCREMENT (after the D-27 rebase, FLOW_PREV is Phase 6's revision), so the flow tests
    need no change at the rebase."""
    ((sql,),) = _q(
        db, "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'notifications'"
    )
    if "AUTOINCREMENT" in sql.upper():
        return
    indexes = [
        r[0]
        for r in _q(
            db,
            "SELECT sql FROM sqlite_master "
            "WHERE type = 'index' AND tbl_name = 'notifications' AND sql IS NOT NULL",
        )
    ]
    new_sql = sql.replace('"notifications"', "_ai_notifications", 1)
    new_sql = re.sub(
        r"\bid INTEGER NOT NULL,",
        "id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,",
        new_sql,
        count=1,
    )
    new_sql = new_sql.replace("PRIMARY KEY (id),", "", 1)
    assert "AUTOINCREMENT" in new_sql and "PRIMARY KEY (id)" not in new_sql
    con = sqlite3.connect(db)
    try:
        con.execute(new_sql)
        con.execute("INSERT INTO _ai_notifications SELECT * FROM notifications")
        con.execute("DROP TABLE notifications")
        con.execute("ALTER TABLE _ai_notifications RENAME TO notifications")
        for index_sql in indexes:
            con.execute(index_sql)
        con.commit()
    finally:
        con.close()
    assert _autoincrement(db, "notifications")[0]


def test_make_notifications_autoincrement_is_a_no_op_on_an_autoincrement_table(db: Path):
    """R3 WR-01: after the D-27 rebase FLOW_PREV already has an AUTOINCREMENT table; the helper
    then leaves it (rows, DDL and mark) as it is, so the flow tests run unchanged."""
    _ok(db, "upgrade", FLOW_PREV)
    _make_notifications_autoincrement(db)
    _exec(db, (_INSERT_USER, ("andrew", "Andrew")))
    _exec(db, (_INSERT_EVENTLESS, (1, "report_reminder", "/report", None)))
    _exec(db, (_INSERT_EVENTLESS, (1, "report_reminder", "/report", None)))
    _exec(db, ("DELETE FROM notifications WHERE id = 2", ()))
    ddl = _q(db, "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'notifications'")
    before = (_autoincrement(db, "notifications"), ddl)

    _make_notifications_autoincrement(db)

    after = (
        _autoincrement(db, "notifications"),
        _q(db, "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'notifications'"),
    )
    assert after == before
    assert before[0] == (True, 2)
    assert _q(db, "SELECT id FROM notifications") == [(1,)]


def _next_notification_id(db: Path) -> int:
    """Insert one event-less notice and return the id SQLite gave it."""
    _exec(db, (_INSERT_EVENTLESS, (1, "report_reminder", "/report", None)))
    return _q(db, "SELECT MAX(id) FROM notifications")[0][0]


def test_flow_migration_upgrade_keeps_rows_and_adds_the_flow_schema(db: Path):
    _ok(db, "upgrade", FLOW_PREV)
    _make_notifications_autoincrement(db)
    _exec(db, (_INSERT_USER, ("andrew", "Andrew")), (_INSERT_TICKET, ("Kept ticket",)))
    _seed_flow_notifications(db)
    # Ids 1..5, then the top row goes (as an FK cascade does): the mark (5) is above max(id) (4).
    _exec(db, (_INSERT_EVENTLESS, (1, "report_reminder", "/report", None)))
    _exec(db, (_INSERT_EVENTLESS, (1, "report_reminder", "/report", None)))
    _exec(db, ("DELETE FROM notifications WHERE id = 5", ()))
    assert _autoincrement(db, "notifications") == (True, 5)
    before = _q(db, "SELECT id, title, body_md, area, status, reporter_id FROM tickets")
    notes = _q(db, f"SELECT {_FLOW_NOTE_COLUMNS} FROM notifications ORDER BY id")
    fks = _notification_fks(db)
    triggers = _names(db, "trigger")
    autoincrement = _autoincrement(db, "notifications")

    _ok(db, "upgrade", FLOW_REV)

    assert _version(db) == FLOW_REV
    _assert_notifications_autoincrement_kept(db, autoincrement)
    # notifications is rebuilt for the widened CHECK (D-16): every row, column, index and FK
    # cascade survives.
    assert _q(db, f"SELECT {_FLOW_NOTE_COLUMNS} FROM notifications ORDER BY id") == notes
    assert "subject_user_id" in _columns(db, "notifications")
    assert _names(db, "index") >= NOTIFICATION_INDEXES
    assert (
        _notification_fks(db)
        == fks
        == {
            ("users", "user_id", "id", "CASCADE"),
            ("activity_events", "event_id", "id", "CASCADE"),
            ("users", "subject_user_id", "id", "SET NULL"),
        }
    )
    # The third event-less reason is accepted; any other reason still needs an event. D-27: it
    # gets id 6, not the deleted 5 (the rebuild kept the high-water mark).
    _exec(db, (_INSERT_EVENTLESS, (2, "daily_reminder", "/daily", None)))
    assert _q(
        db, "SELECT id, user_id, event_id, link FROM notifications WHERE reason = 'daily_reminder'"
    ) == [(6, 2, None, "/daily")]
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (_INSERT_EVENTLESS, (2, "watching", None, None)))
    assert _q(db, "SELECT id, title, body_md, area, status, reporter_id FROM tickets") == before
    assert _names(db, "trigger") == triggers | FLOW_TRIGGERS
    assert _names(db, "trigger") >= ALL_TRIGGERS | APPEND_ONLY_TRIGGERS | DOCS_TRIGGERS
    assert _names(db, "table") >= FLOW_TABLES
    assert _names(db, "index") >= FLOW_INDEXES
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Kept'") == [(1,)]
    # The FTS triggers still fire: a ticket written after the upgrade is searchable.
    _exec(db, (_INSERT_TICKET, ("Fresh flow ticket",)))
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Fresh'") == [(2,)]

    # The one seeded row: every limit NULL (the env default), revision 1.
    assert _q(
        db,
        "SELECT id, wip_person_limit, wip_blocked_extra, wip_review_limit, revision "
        "FROM team_settings",
    ) == [(1, None, None, None, 1)]
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, ("INSERT INTO team_settings (id, revision) VALUES (2, 1)", ()))
    for column, bad in (
        ("wip_person_limit", 6),
        ("wip_person_limit", 0),
        ("wip_blocked_extra", 4),
        ("wip_blocked_extra", -1),
        ("wip_review_limit", 21),
        ("wip_review_limit", 0),
    ):
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            _exec(db, (f"UPDATE team_settings SET {column} = ?", (bad,)))
    _exec(db, ("UPDATE team_settings SET wip_person_limit = 5, wip_review_limit = 20", ()))
    for bad in (0, 6):
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            _exec(db, (_INSERT_OVERRIDE, (bad,)))
    _exec(db, (_INSERT_OVERRIDE, (3,)))

    _exec(db, (_INSERT_CHANGE, ()))
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        _exec(db, ("UPDATE team_settings_changes SET new_value = 1", ()))
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        _exec(db, ("DELETE FROM team_settings_changes", ()))
    assert _q(db, "SELECT field, old_value, new_value FROM team_settings_changes") == [
        ("wip_review_limit", None, 7)
    ]
    table_sql = dict(_q(db, "SELECT name, sql FROM sqlite_master WHERE type = 'table'"))
    assert "AUTOINCREMENT" in table_sql["team_settings_changes"]

    # The daily: one post per person per day, a known section, links that die with the ticket.
    assert "AUTOINCREMENT" in table_sql["daily_posts"]
    _exec(db, (_INSERT_DAILY, ("2026-11-10",)))
    assert _q(db, "SELECT progress_md, blocker_md, help_md, revision FROM daily_posts") == [
        ("", "", "", 1)
    ]
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (_INSERT_DAILY, ("2026-11-10",)))
    _exec(db, (_INSERT_DAILY, ("2026-11-11",)))
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (_INSERT_DAILY_TICKET, (1, 1, "other")))
    _exec(
        db,
        (_INSERT_DAILY_TICKET, (1, 1, "progress")),
        (_INSERT_DAILY_TICKET, (1, 1, "blocker")),
        (_INSERT_DAILY_TICKET, (1, 2, "help")),
    )
    con = sqlite3.connect(db)
    try:
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("DELETE FROM tickets WHERE id = 1")
        con.commit()
    finally:
        con.close()
    assert _q(db, "SELECT post_id, ticket_id, section FROM daily_post_tickets") == [(1, 2, "help")]
    # The rebuilt notifications keep their cascade: the ticket's event and its notice went too.
    assert _q(db, "SELECT id, reason FROM notifications ORDER BY id") == [
        (2, "report_reminder"),
        (3, "member_joined"),
        (4, "report_reminder"),
        (6, "daily_reminder"),
    ]
    assert _q(db, "SELECT id, day FROM daily_posts ORDER BY id") == [
        (1, "2026-11-10"),
        (2, "2026-11-11"),
    ]


def test_flow_migration_downgrade_drops_only_the_flow_schema(db: Path):
    _ok(db, "upgrade", FLOW_PREV)
    _make_notifications_autoincrement(db)
    _ok(db, "upgrade", FLOW_REV)
    _exec(
        db,
        (_INSERT_USER, ("andrew", "Andrew")),
        (_INSERT_TICKET, ("Kept ticket",)),
        (_INSERT_OVERRIDE, (2,)),
        (_INSERT_CHANGE, ()),
        (_INSERT_DAILY, ("2026-11-10",)),
        (_INSERT_DAILY_TICKET, (1, 1, "blocker")),
    )
    _seed_flow_notifications(db)
    _exec(db, (_INSERT_EVENTLESS, (2, "daily_reminder", "/daily", None)))
    # Ids 1..5 (4 is the daily_reminder the downgrade deletes), then the top row goes: the mark
    # (5) is above max(id) (4).
    _exec(db, (_INSERT_EVENTLESS, (1, "report_reminder", "/report", None)))
    _exec(db, ("DELETE FROM notifications WHERE id = 5", ()))
    triggers = _names(db, "trigger")
    autoincrement = _autoincrement(db, "notifications")
    assert autoincrement == (True, 5)

    _ok(db, "downgrade", FLOW_PREV)

    assert _version(db) == FLOW_PREV
    _assert_notifications_autoincrement_kept(db, autoincrement)
    assert not FLOW_TABLES & _names(db, "table")
    assert not {"daily_posts", "daily_post_tickets"} & _names(db, "table")
    assert not FLOW_INDEXES & _names(db, "index")
    assert _names(db, "trigger") == triggers - FLOW_TRIGGERS
    assert _q(db, "SELECT id, title FROM tickets") == [(1, "Kept ticket")]
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Kept'") == [(1,)]
    # Only the daily_reminder rows go; the previous CHECK is back and refuses a new one.
    assert _q(db, "SELECT user_id, event_id, reason, link FROM notifications ORDER BY id") == [
        (2, 1, "assigned", None),
        (2, None, "report_reminder", "/report"),
        (1, None, "member_joined", "/users?user=2"),
    ]
    assert "subject_user_id" in _columns(db, "notifications")
    assert _names(db, "index") >= NOTIFICATION_INDEXES
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (_INSERT_EVENTLESS, (2, "daily_reminder", "/daily", None)))
    # D-27: the next id is 6, neither the deleted daily_reminder's 4 nor the deleted top row's 5.
    assert _next_notification_id(db) == 6

    _ok(db, "upgrade", FLOW_REV)
    assert _version(db) == FLOW_REV
    _assert_notifications_autoincrement_kept(db, autoincrement)
    _exec(db, ("DELETE FROM notifications WHERE id = 6", ()))
    assert _next_notification_id(db) == 7
    assert _names(db, "trigger") == triggers
    assert _q(db, "SELECT id, revision FROM team_settings") == [(1, 1)]
    assert _q(db, "SELECT COUNT(*) FROM daily_posts") == [(0,)]


def test_check_and_single_head(db: Path):
    _ok(db, "upgrade", "head")
    r = _ok(db, "check")
    assert "No new upgrade operations detected" in r.stdout + r.stderr
    heads = _ok(db, "heads").stdout
    assert heads.count("(head)") == 1, heads


def test_constraints(db: Path):
    _ok(db, "upgrade", "head")
    _exec(db, (_INSERT_USER, ("andrew", "Andrew")))

    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (_INSERT_USER, ("ANDREW", "Shadow")))

    insert_with_role = (
        "INSERT INTO users (username, name, password_hash, is_active, created_at, updated_at, "
        "role) VALUES (?, 'R', 'x', 1, datetime('now'), datetime('now'), ?)"
    )
    for i, bad in enumerate(("admin", "Lead", "LEAD", "")):
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            _exec(db, (insert_with_role, (f"bad{i}", bad)))
    with pytest.raises(sqlite3.IntegrityError, match="NOT NULL"):
        _exec(db, (insert_with_role, ("nullrole", None)))

    _exec(db, (_INSERT_USER, ("plain", "Plain")))
    assert _q(
        db, "SELECT role, must_change_password, token_version FROM users WHERE username = 'plain'"
    ) == [("member", 0, 0)]
    # lowercase 'lead' is the only accepted spelling of the lead role
    _exec(db, (insert_with_role, ("okay", "lead")))


# ── Calendar (Phase 7): users.timezone and the meeting tables; the later Phase 7 plans extend
# these tests ─────────────
# These tests use only CAL_REV and CAL_PREV (read from `*_calendar.py`).


def _users_column(db: Path, column: str) -> tuple | None:
    """The `PRAGMA table_info(users)` row of one column, or None."""
    rows = [r for r in _q(db, "PRAGMA table_info(users)") if r[1] == column]
    return rows[0] if rows else None


def test_calendar_migration_adds_and_drops_users_timezone(db: Path):
    _ok(db, "upgrade", CAL_PREV)
    _exec(db, (_INSERT_USER, ("andrew", "Andrew")), (_INSERT_TICKET, ("Kept ticket",)))
    assert _users_column(db, "timezone") is None
    triggers = _names(db, "trigger")

    _ok(db, "upgrade", CAL_REV)

    assert _version(db) == CAL_REV
    col = _users_column(db, "timezone")
    assert col is not None
    # (cid, name, type, notnull, dflt_value, pk): VARCHAR(64), nullable, no default.
    assert (col[2], col[3], col[4]) == ("VARCHAR(64)", 0, None)
    # Existing rows read NULL (the team default): no backfill.
    assert _q(db, "SELECT DISTINCT timezone FROM users") == [(None,)]
    assert _names(db, "trigger") == triggers | CAL_TRIGGERS
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Kept'") == [(1,)]
    _exec(db, ("UPDATE users SET timezone = 'Asia/Kolkata' WHERE username = 'andrew'", ()))

    _ok(db, "downgrade", CAL_PREV)

    assert _version(db) == CAL_PREV
    assert _users_column(db, "timezone") is None
    assert _q(db, "SELECT count(*) FROM users WHERE username = 'andrew'") == [(1,)]
    assert _names(db, "trigger") == triggers

    _ok(db, "upgrade", CAL_REV)
    assert _version(db) == CAL_REV
    assert _q(db, "SELECT DISTINCT timezone FROM users") == [(None,)]


def test_calendar_migration_creates_and_drops_the_meeting_tables(db: Path):
    _ok(db, "upgrade", CAL_PREV)
    _exec(db, (_INSERT_USER, ("andrew", "Andrew")), (_INSERT_TICKET, ("Kept ticket",)))
    tables = _names(db, "table")
    triggers = _names(db, "trigger")
    assert not CAL_TABLES & tables

    _ok(db, "upgrade", CAL_REV)

    assert _names(db, "table") == tables | CAL_TABLES
    assert _names(db, "trigger") == triggers | CAL_TRIGGERS
    assert "ix_meeting_changes_meeting_id_id" in _names(db, "index")
    assert "ix_meeting_attendees_user_id" in _names(db, "index")
    assert "ix_meeting_notices_created_at" in _names(db, "index")
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Kept'") == [(1,)]
    # A series, its audit row, and the append-only triggers at work.
    uid = _q(db, "SELECT id FROM users WHERE username = 'andrew'")[0][0]
    _exec(
        db,
        (
            "INSERT INTO meetings (title, kind, tz, start_local, duration_min, recurrence,"
            " audience, organizer_id, created_at, updated_at)"
            " VALUES ('Sync', 'sync', 'Europe/Berlin', '2026-10-15T20:00', 60, 'weekly', 'team',"
            " ?, '2026-10-10', '2026-10-10')",
            (uid,),
        ),
        (
            "INSERT INTO meeting_changes (meeting_id, actor_id, kind, payload_json, created_at)"
            " VALUES (1, ?, 'create', '{}', '2026-10-10')",
            (uid,),
        ),
    )
    for statement in ("UPDATE meeting_changes SET kind = 'edit'", "DELETE FROM meeting_changes"):
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            _exec(db, (statement, ()))
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(
            db,
            (
                "INSERT INTO meeting_exceptions (meeting_id, occurrence_date, action, created_by,"
                " created_at) VALUES (1, '2026-10-22', 'move', ?, '2026-10-10')",
                (uid,),
            ),
        )

    # The notify ledger: one row per (user, meeting, occurrence, kind, variant); the cursor
    # cascades with its meeting.
    ledger = (
        "INSERT INTO meeting_notices (user_id, meeting_id, occurrence_date, kind, variant,"
        " created_at) VALUES (?, 1, '2026-10-15', 'meeting_created', 'c1', '2026-10-10')"
    )
    _exec(db, (ledger, (uid,)), ("INSERT INTO meeting_notify_cursors VALUES (1, 1)", ()))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (ledger, (uid,)))
    assert _q(db, "SELECT last_change_id FROM meeting_notify_cursors") == [(1,)]
    assert _q(db, "SELECT name FROM sqlite_sequence WHERE name = 'meeting_notices'") == [
        ("meeting_notices",)
    ]
    # The calendar subscription (07-14, D-26): one row per user, a token hash used once.
    feed = (
        "INSERT INTO calendar_feeds (user_id, token_sha256, created_at)"
        " VALUES (?, '" + "a" * 64 + "', '2026-10-10')"
    )
    _exec(db, (feed, (uid,)), (_INSERT_USER, ("bella", "Bella")))
    assert _q(db, "SELECT last_fetched_at FROM calendar_feeds") == [(None,)]
    other = _q(db, "SELECT id FROM users WHERE username = 'bella'")[0][0]
    with pytest.raises(sqlite3.IntegrityError, match=r"calendar_feeds\.token_sha256"):
        _exec(db, (feed, (other,)))
    with pytest.raises(sqlite3.IntegrityError, match=r"calendar_feeds\.user_id"):
        _exec(db, (feed.replace("a" * 64, "b" * 64), (uid,)))
    assert "uq_calendar_feeds_token_sha256" in str(
        _q(db, "SELECT sql FROM sqlite_master WHERE name = 'calendar_feeds'")
    )

    _ok(db, "downgrade", CAL_PREV)

    assert _version(db) == CAL_PREV
    assert _names(db, "table") == tables
    assert _names(db, "trigger") == triggers
    assert "ix_meeting_notices_created_at" not in _names(db, "index")
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Kept'") == [(1,)]

    _ok(db, "upgrade", CAL_REV)
    assert _version(db) == CAL_REV
    assert _names(db, "table") == tables | CAL_TABLES
    assert _names(db, "trigger") == triggers | CAL_TRIGGERS


_MEETING_PREFS = ("meeting_remind_24h", "meeting_remind_15m", "meeting_15m_quiet_bypass")


def test_calendar_migration_adds_and_drops_the_meeting_prefs(db: Path):
    _ok(db, "upgrade", CAL_PREV)
    _exec(db, (_INSERT_USER, ("andrew", "Andrew")), (_INSERT_TICKET, ("Kept ticket",)))
    assert all(_users_column(db, c) is None for c in _MEETING_PREFS)

    _ok(db, "upgrade", CAL_REV)

    for column in _MEETING_PREFS:
        col = _users_column(db, column)
        assert col is not None, column
        # (cid, name, type, notnull, dflt_value, pk): BOOLEAN NOT NULL DEFAULT true.
        assert (col[2], col[3]) == ("BOOLEAN", 1), column
        assert col[4] in ("1", "true", "'1'"), col
    # The row that existed before the upgrade has every switch on.
    assert _q(db, f"SELECT {', '.join(_MEETING_PREFS)} FROM users WHERE username = 'andrew'") == [
        (1, 1, 1)
    ]
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Kept'") == [(1,)]
    _exec(db, ("UPDATE users SET meeting_remind_15m = 0 WHERE username = 'andrew'", ()))

    _ok(db, "downgrade", CAL_PREV)

    assert all(_users_column(db, c) is None for c in _MEETING_PREFS)
    assert _q(db, "SELECT count(*) FROM users WHERE username = 'andrew'") == [(1,)]

    _ok(db, "upgrade", CAL_REV)
    assert _q(db, f"SELECT {', '.join(_MEETING_PREFS)} FROM users WHERE username = 'andrew'") == [
        (1, 1, 1)
    ]


# outbound_telegram.expires_at and quiet_bypass (07-13, D-22, D-24, A7): a plain ADD COLUMN, no
# rebuild (only `notifications` is rebuilt in 0020).
_TG_CALENDAR_COLUMNS = ("expires_at", "quiet_bypass")


def _outbound_column(db: Path, column: str) -> tuple | None:
    rows = [r for r in _q(db, "PRAGMA table_info(outbound_telegram)") if r[1] == column]
    return rows[0] if rows else None


def test_calendar_migration_adds_and_drops_the_outbound_telegram_columns(db: Path):
    _ok(db, "upgrade", CAL_PREV)
    _exec(db, (_INSERT_TG_OUTBOX, ("dm", "n:1")))
    assert all(_outbound_column(db, c) is None for c in _TG_CALENDAR_COLUMNS)
    before = _columns(db, "outbound_telegram")

    _ok(db, "upgrade", CAL_REV)

    expires = _outbound_column(db, "expires_at")
    bypass = _outbound_column(db, "quiet_bypass")
    assert expires is not None and (expires[2], expires[3]) == ("DATETIME", 0)
    assert bypass is not None and (bypass[2], bypass[3]) == ("BOOLEAN", 1)
    assert bypass[4] in ("0", "false", "'0'"), bypass
    assert _columns(db, "outbound_telegram") == before | set(_TG_CALENDAR_COLUMNS)
    # The row queued before the upgrade: no expiry, no bypass.
    assert _q(db, "SELECT dedupe_key, expires_at, quiet_bypass FROM outbound_telegram") == [
        ("n:1", None, 0)
    ]

    _ok(db, "downgrade", CAL_PREV)

    assert _columns(db, "outbound_telegram") == before
    assert _q(db, "SELECT dedupe_key FROM outbound_telegram") == [("n:1",)]
    _ok(db, "upgrade", CAL_REV)
    assert _columns(db, "outbound_telegram") == before | set(_TG_CALENDAR_COLUMNS)


# The notifications rebuild (07-10, D-21, D-36): the CHECK gains the five meeting reasons, and
# the table gains meeting_id (FK meetings ON DELETE SET NULL) and payload_json, in one batch of
# `notifications` only.
CAL_NOTE_COLUMNS = {"meeting_id", "payload_json"}
_MEETING_REASONS = (
    "meeting_created",
    "meeting_changed",
    "meeting_cancelled",
    "meeting_reminder",
    "meeting_rsvp",
)
_MEETING_FK = ("meetings", "meeting_id", "id", "SET NULL")
_INSERT_MEETING = (
    "INSERT INTO meetings (title, kind, tz, start_local, duration_min, recurrence, audience,"
    " organizer_id, created_at, updated_at) VALUES ('Sync', 'sync', 'Europe/Berlin',"
    " '2026-10-15T20:00', 60, 'weekly', 'team', 1, '2026-10-10', '2026-10-10')"
)
_INSERT_MEETING_NOTE = (
    "INSERT INTO notifications (user_id, event_id, reason, link, meeting_id, payload_json,"
    " created_at) VALUES (?, NULL, ?, '/meetings?occ=1:2026-10-15', ?, ?, datetime('now'))"
)


def _fts_tables_sql(db: Path) -> dict[str, str]:
    """The DDL of tickets, comments, their FTS tables and their triggers."""
    return dict(
        _q(
            db,
            "SELECT name, sql FROM sqlite_master WHERE tbl_name IN"
            " ('tickets', 'comments', 'tickets_fts', 'comments_fts')",
        )
    )


def _notifications_check(db: Path) -> str:
    (ddl,) = _q(db, _NOTIFICATIONS_DDL)[0]
    match = re.search(r"CONSTRAINT ck_notifications_event_or_reminder CHECK \((.*?)\)(,|\n)", ddl)
    assert match, ddl
    return match.group(1)


def _seed_calendar_notifications(db: Path) -> None:
    """Users 1 and 2, a ticket, an event notice, a report reminder, a member_joined notice and a
    daily_reminder (ids 1..4), then a fifth row deleted: the mark (5) is above max(id) (4)."""
    _make_notifications_autoincrement(db)
    _exec(db, (_INSERT_USER, ("andrew", "Andrew")), (_INSERT_TICKET, ("Kept ticket",)))
    _seed_flow_notifications(db)
    _exec(db, (_INSERT_EVENTLESS, (2, "daily_reminder", "/daily", None)))
    _exec(db, (_INSERT_EVENTLESS, (1, "report_reminder", "/report", None)))
    _exec(db, ("DELETE FROM notifications WHERE id = 5", ()))


def test_calendar_check_prev_is_the_flow_check():
    """The downgrade restores exactly the CHECK 0019 set, and the upgrade keeps all of it."""
    assert _CAL._CHECK_PREV == _FLOW._CHECK_DAILY
    assert _CAL._CHECK_CALENDAR.startswith(_FLOW._CHECK_DAILY[:-1] + ", ")
    assert set(re.findall(r"'([^']*)'", _CAL._CHECK_CALENDAR)) == set(
        re.findall(r"'([^']*)'", _FLOW._CHECK_DAILY)
    ) | set(_MEETING_REASONS)
    assert tuple(_CAL.MEETING_REASONS) == _MEETING_REASONS


def test_calendar_migration_rebuilds_notifications_safely(db: Path):
    _ok(db, "upgrade", CAL_PREV)
    _seed_calendar_notifications(db)
    assert _autoincrement(db, "notifications") == (True, 5)
    notes = _q(db, f"SELECT {_FLOW_NOTE_COLUMNS} FROM notifications ORDER BY id")
    columns = _columns(db, "notifications")
    fks = _notification_fks(db)
    triggers = _names(db, "trigger")
    fts_sql = _fts_tables_sql(db)
    autoincrement = _autoincrement(db, "notifications")
    assert _notifications_check(db) == _FLOW._CHECK_DAILY

    _ok(db, "upgrade", CAL_REV)

    assert _version(db) == CAL_REV
    _assert_notifications_autoincrement_kept(db, autoincrement)
    # Every row survives, read by the 0019 release's named columns.
    assert _q(db, f"SELECT {_FLOW_NOTE_COLUMNS} FROM notifications ORDER BY id") == notes
    # Only the two nullable columns are new, so the previous release's ORM still reads the table.
    assert columns < _columns(db, "notifications")
    assert _columns(db, "notifications") - columns == CAL_NOTE_COLUMNS
    assert _q(db, "SELECT DISTINCT meeting_id, payload_json FROM notifications") == [(None, None)]
    assert _names(db, "index") >= NOTIFICATION_INDEXES
    assert _notification_fks(db) == fks | {_MEETING_FK}
    assert _notifications_check(db) == _CAL._CHECK_CALENDAR
    # tickets and comments are untouched: same DDL, same triggers, FTS still matching.
    assert _fts_tables_sql(db) == fts_sql
    assert _names(db, "trigger") == triggers | CAL_TRIGGERS
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Kept'") == [(1,)]
    _exec(db, (_INSERT_TICKET, ("Fresh calendar ticket",)))
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Fresh'") == [(2,)]

    # A meeting notice with no event is accepted, and gets id 6, not the deleted 5.
    _exec(db, (_INSERT_MEETING, ()))
    _exec(db, (_INSERT_MEETING_NOTE, (2, "meeting_reminder", 1, '{"lead": "15m"}')))
    assert _q(
        db, "SELECT id, event_id, meeting_id, payload_json FROM notifications WHERE meeting_id = 1"
    ) == [(6, None, 1, '{"lead": "15m"}')]
    for reason in _MEETING_REASONS:
        _exec(db, (_INSERT_MEETING_NOTE, (2, reason, 1, None)))
    # The 0019 release writes by named columns and still can.
    _exec(db, (_INSERT_EVENTLESS, (2, "daily_reminder", "/daily", None)))
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (_INSERT_MEETING_NOTE, (2, "bogus", 1, None)))
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (_INSERT_EVENTLESS, (2, "watching", None, None)))
    # ON DELETE SET NULL: the notice outlives its meeting.
    con = sqlite3.connect(db)
    try:
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("DELETE FROM meetings WHERE id = 1")
        con.commit()
    finally:
        con.close()
    assert _q(db, "SELECT COUNT(*) FROM notifications WHERE reason LIKE 'meeting_%'") == [(6,)]
    assert _q(db, "SELECT COUNT(*) FROM notifications WHERE meeting_id IS NOT NULL") == [(0,)]


def test_calendar_migration_downgrade_drops_the_waiting_meeting_dms(db: Path):
    """R1 IN-05: the 0019 sender has no `expires_at`, so a meeting DM still waiting at the
    downgrade would go out after its call started. Waiting meeting DMs go with their notices;
    a sent one and every other DM stay."""
    _ok(db, "upgrade", CAL_REV)
    _seed_calendar_notifications(db)  # ids 1..4, none of them a meeting notice
    _exec(db, (_INSERT_MEETING, ()))
    for reason in ("meeting_reminder", "meeting_changed", "meeting_created"):  # ids 6..8
        _exec(db, (_INSERT_MEETING_NOTE, (2, reason, 1, None)))
    insert = (
        "INSERT INTO outbound_telegram (kind, user_id, notification_id, dedupe_key, status,"
        " not_before, created_at) VALUES ('dm', 2, ?, ?, ?, datetime('now'), datetime('now'))"
    )
    _exec(
        db,
        (insert, (6, "n:6", "pending")),
        (insert, (7, "n:7", "sending")),
        (insert, (8, "n:8", "sent")),
        (insert, (2, "n:2", "pending")),
    )

    _ok(db, "downgrade", CAL_PREV)

    assert _q(db, "SELECT dedupe_key, status FROM outbound_telegram ORDER BY id") == [
        ("n:8", "sent"),
        ("n:2", "pending"),
    ]


def test_calendar_migration_downgrade_restores_the_0019_notifications(db: Path):
    _ok(db, "upgrade", CAL_PREV)
    _make_notifications_autoincrement(db)
    columns = _columns(db, "notifications")
    fks = _notification_fks(db)
    _ok(db, "upgrade", CAL_REV)
    _seed_calendar_notifications(db)
    _exec(db, (_INSERT_MEETING, ()))
    for reason in _MEETING_REASONS:  # ids 6..10
        _exec(db, (_INSERT_MEETING_NOTE, (2, reason, 1, '{"occurrence_date": "2026-10-15"}')))
    _exec(db, (_INSERT_EVENTLESS, (1, "report_reminder", "/report", None)))  # id 11
    _exec(db, ("DELETE FROM notifications WHERE id = 11", ()))
    kept = _q(
        db,
        f"SELECT {_FLOW_NOTE_COLUMNS} FROM notifications WHERE reason NOT LIKE 'meeting_%'"
        " ORDER BY id",
    )
    triggers = _names(db, "trigger")
    fts_sql = _fts_tables_sql(db)
    autoincrement = _autoincrement(db, "notifications")
    assert autoincrement == (True, 11)

    _ok(db, "downgrade", CAL_PREV)

    assert _version(db) == CAL_PREV
    _assert_notifications_autoincrement_kept(db, autoincrement)
    # Only the meeting notices go; every other row is as it was.
    assert _q(db, f"SELECT {_FLOW_NOTE_COLUMNS} FROM notifications ORDER BY id") == kept
    assert [r[0] for r in kept] == [1, 2, 3, 4]
    assert _columns(db, "notifications") == columns
    assert not CAL_NOTE_COLUMNS & _columns(db, "notifications")
    assert _notification_fks(db) == fks
    assert _notifications_check(db) == _FLOW._CHECK_DAILY
    assert _names(db, "index") >= NOTIFICATION_INDEXES
    assert _fts_tables_sql(db) == fts_sql
    assert _names(db, "trigger") == triggers - CAL_TRIGGERS
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Kept'") == [(1,)]
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (_INSERT_EVENTLESS, (2, "meeting_reminder", "/meetings", None)))
    # No id comes back: neither the meeting notices' 6..10 nor the deleted top row's 11.
    assert _next_notification_id(db) == 12

    _ok(db, "upgrade", CAL_REV)
    assert _version(db) == CAL_REV
    _assert_notifications_autoincrement_kept(db, autoincrement)
    assert _columns(db, "notifications") == columns | CAL_NOTE_COLUMNS
    assert _notification_fks(db) == fks | {_MEETING_FK}
    assert _names(db, "trigger") == triggers
    _exec(db, ("DELETE FROM notifications WHERE id = 12", ()))
    assert _next_notification_id(db) == 13


# ── Sub-lead (Phase 8): users.can_assign ─────────────────────────────────────────────────────
# This test uses only SUB_REV and SUB_PREV (read from `*_sub_lead.py`).


def test_sub_lead_migration_adds_and_drops_can_assign(db: Path):
    _ok(db, "upgrade", SUB_PREV)
    _exec(db, (_INSERT_USER, ("andrew", "Andrew")), (_INSERT_TICKET, ("Kept ticket",)))
    assert _users_column(db, "can_assign") is None
    triggers = _names(db, "trigger")

    _ok(db, "upgrade", SUB_REV)

    assert _version(db) == SUB_REV
    col = _users_column(db, "can_assign")
    assert col is not None
    # (cid, name, type, notnull, dflt_value, pk): BOOLEAN NOT NULL DEFAULT false.
    assert (col[2], col[3]) == ("BOOLEAN", 1), col
    assert col[4] in ("0", "false", "'0'"), col
    # The row that existed before the upgrade is a plain member.
    assert _q(db, "SELECT can_assign FROM users WHERE username = 'andrew'") == [(0,)]
    # A plain ADD COLUMN on users: no trigger lost, the tickets index still matches.
    assert _names(db, "trigger") == triggers
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Kept'") == [(1,)]
    _exec(db, ("UPDATE users SET can_assign = 1 WHERE username = 'andrew'", ()))

    _ok(db, "downgrade", SUB_PREV)

    assert _version(db) == SUB_PREV
    assert _users_column(db, "can_assign") is None
    assert _q(db, "SELECT count(*) FROM users WHERE username = 'andrew'") == [(1,)]
    assert _names(db, "trigger") == triggers

    _ok(db, "upgrade", SUB_REV)
    assert _q(db, "SELECT can_assign FROM users WHERE username = 'andrew'") == [(0,)]


# ── Ticket dependencies (Phase 9): ticket_links ──────────────────────────────────────────────
# These tests use only the ticket_links revision and its down revision (read from
# `*_ticket_links.py`), so they do not move when HEAD does.

DEPS_REV = _DEPS.revision
DEPS_PREV = _DEPS.down_revision
DEPS_TABLES = {"ticket_links"}
DEPS_INDEXES = {"ix_ticket_links_depends_on_id"}
_INSERT_DEP_LINK = (
    "INSERT INTO ticket_links (ticket_id, depends_on_id, created_at) VALUES (?, ?, datetime('now'))"
)


def test_deps_migration_upgrade_keeps_tickets_and_triggers(db: Path):
    _ok(db, "upgrade", DEPS_PREV)
    _exec(
        db,
        (_INSERT_USER, ("andrew", "Andrew")),
        (_INSERT_TICKET, ("Kept ticket",)),
        (_INSERT_TICKET, ("Middle ticket",)),
        (_INSERT_TICKET, ("Last ticket",)),
    )
    before = _q(db, "SELECT id, title, body_md, area, status, reporter_id FROM tickets")
    columns = _columns(db, "tickets")
    triggers = _names(db, "trigger")
    tables = _names(db, "table")
    assert not DEPS_TABLES & tables

    _ok(db, "upgrade", DEPS_REV)

    assert _version(db) == DEPS_REV
    assert _names(db, "table") == tables | DEPS_TABLES
    assert _names(db, "index") >= DEPS_INDEXES
    assert _q(db, "SELECT id, title, body_md, area, status, reporter_id FROM tickets") == before
    assert _columns(db, "tickets") == columns
    assert _names(db, "trigger") == triggers
    assert _names(db, "trigger") >= ALL_TRIGGERS
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Kept'") == [(1,)]
    _exec(db, (_INSERT_TICKET, ("Fresh deps ticket",)))
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Fresh'") == [(4,)]

    # The CHECK refuses a self link; the primary key refuses a duplicate.
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (_INSERT_DEP_LINK, (1, 1)))
    _exec(db, (_INSERT_DEP_LINK, (2, 1)), (_INSERT_DEP_LINK, (3, 2)), (_INSERT_DEP_LINK, (4, 1)))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (_INSERT_DEP_LINK, (2, 1)))
    # `created_by` is optional (NULL for the system actor).
    assert _q(db, "SELECT created_by FROM ticket_links WHERE ticket_id = 2") == [(None,)]

    # Deleting ticket 2 drops its links in both directions (2 → 1 and 3 → 2), nothing else.
    _exec(db, ("PRAGMA foreign_keys=ON", ()), ("DELETE FROM tickets WHERE id = 2", ()))
    assert _q(db, "SELECT ticket_id, depends_on_id FROM ticket_links") == [(4, 1)]


def test_deps_migration_downgrade_drops_only_the_dependency_schema(db: Path):
    _ok(db, "upgrade", DEPS_REV)
    _exec(
        db,
        (_INSERT_USER, ("andrew", "Andrew")),
        (_INSERT_TICKET, ("Kept ticket",)),
        (_INSERT_TICKET, ("Needs it",)),
        (_INSERT_DEP_LINK, (2, 1)),
    )
    tables = _names(db, "table")
    indexes = _names(db, "index")
    columns = _columns(db, "tickets")
    triggers = _names(db, "trigger")

    _ok(db, "downgrade", DEPS_PREV)

    assert _version(db) == DEPS_PREV
    assert _names(db, "table") == tables - DEPS_TABLES
    autoindexes = {i for i in indexes if i.startswith("sqlite_autoindex_ticket_links")}
    assert _names(db, "index") == indexes - DEPS_INDEXES - autoindexes
    assert _columns(db, "tickets") == columns
    assert _names(db, "trigger") == triggers
    assert _q(db, "SELECT id, title FROM tickets ORDER BY id") == [
        (1, "Kept ticket"),
        (2, "Needs it"),
    ]
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Kept'") == [(1,)]

    _ok(db, "upgrade", DEPS_REV)
    assert _version(db) == DEPS_REV
    assert _names(db, "table") >= DEPS_TABLES
    assert _q(db, "SELECT count(*) FROM ticket_links") == [(0,)]


# ── DB schema view (Phase 11): generated doc pages, db_schema_state ──────────────────────────
# These tests use only the db_schema revision and its down revision (read from `*_db_schema.py`).
# The migration rebuilds `doc_pages`, which three tables reference (D-11), so they compare every
# docs row, the child tables' FK clauses, the triggers and both docs FTS indexes, both ways.

DBS_TABLES = {"db_schema_state"}
_DOC_CHILDREN = ("doc_page_versions", "doc_sections", "doc_comments")
_INSERT_DOC_PAGE = (
    "INSERT INTO doc_pages (id, path, title, source, visibility, spec_labels, current_version, "
    "revision, archived_at, created_at, updated_at, created_by, updated_by) "
    "VALUES (?, ?, ?, ?, ?, '[\"spec:x\"]', 2, 3, ?, '2026-11-01 10:00:00', "
    "'2026-11-02 11:00:00', ?, ?)"
)
_INSERT_DOC_VERSION = (
    "INSERT INTO doc_page_versions (page_id, version, title, body_md, visibility, spec_labels, "
    "author_id, source_ref, change_note, created_at) "
    "VALUES (?, ?, ?, ?, 'team', '[]', ?, ?, ?, '2026-11-01 10:00:00')"
)
_INSERT_DOC_SECTION = (
    "INSERT INTO doc_sections (page_id, anchor, heading, level, position, text) "
    "VALUES (?, ?, ?, 2, 1, ?)"
)
_INSERT_DOC_COMMENT = (
    "INSERT INTO doc_comments (page_id, author_id, body_md, created_at, updated_at, lead_only) "
    "VALUES (?, ?, ?, '2026-11-03 09:00:00', '2026-11-03 09:00:00', ?)"
)
_INSERT_GENERATED_PAGE = (
    "INSERT INTO doc_pages (path, title, source, visibility, spec_labels, created_at, updated_at) "
    "VALUES (?, 'Schema', 'generated', ?, '[]', datetime('now'), datetime('now'))"
)


def _seed_docs(db: Path) -> None:
    """A repo page, a team page and a lead-only team page, two versions each, one section each
    (indexed in both FTS tables) and two comments."""
    _exec(
        db,
        (_INSERT_USER, ("andrew", "Andrew")),
        (_INSERT_USER, ("zed", "Zed")),
        (_INSERT_TICKET, ("Kept ticket",)),
        (
            _INSERT_DOC_PAGE,
            (1, "tracker/architecture", "Architecture", "repo", "team", None, None, None),
        ),
        (_INSERT_DOC_PAGE, (2, "product/login", "Login", "team", "team", None, 1, 2)),
        (
            _INSERT_DOC_PAGE,
            (3, "lead/plan", "Plan", "team", "lead", "2026-11-05 12:00:00", 1, 1),
        ),
        (_INSERT_DOC_VERSION, (1, 1, "Architecture", "# A", None, "bundle1", None)),
        (_INSERT_DOC_VERSION, (1, 2, "Architecture", "# A2", None, "bundle2", None)),
        (_INSERT_DOC_VERSION, (2, 1, "Login", "# L", 1, None, "first")),
        (_INSERT_DOC_VERSION, (2, 2, "Login", "# L2", 2, None, None)),
        (_INSERT_DOC_VERSION, (3, 1, "Plan", "# P", 1, None, None)),
        (_INSERT_DOC_VERSION, (3, 2, "Plan", "# P2", 1, None, "lead edit")),
        (_INSERT_DOC_SECTION, (1, "layers", "Layers", "single-flight token refresh")),
        (_INSERT_DOC_SECTION, (2, "flow", "Flow", "authentication happens here")),
        (_INSERT_DOC_SECTION, (3, "budget", "Budget", "quarterly numbers")),
        (_INSERT_DOC_COMMENT, (2, 2, "Looks good", 0)),
        (_INSERT_DOC_COMMENT, (3, 1, "Lead only note", 1)),
    )


def _rows(db: Path, table: str, where: str = "") -> list[tuple]:
    """Every row of `table` with its columns in a fixed (sorted) order, ids included."""
    cols = sorted(_columns(db, table))
    return _q(db, f"SELECT {', '.join(cols)} FROM {table} {where} ORDER BY id")


def _docs_snapshot(db: Path) -> dict[str, list[tuple]]:
    return {t: _rows(db, t) for t in ("doc_pages", *_DOC_CHILDREN)}


def _source_type(db: Path) -> str:
    return next(r[2] for r in _q(db, "PRAGMA table_info(doc_pages)") if r[1] == "source")


def _assert_doc_links_intact(db: Path) -> None:
    for child in _DOC_CHILDREN:
        [(sql,)] = _q(
            db, "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (child,)
        )
        assert "REFERENCES doc_pages" in sql, child
    assert _q(db, "PRAGMA foreign_key_check") == []


def test_db_schema_migration_rebuilds_doc_pages_and_keeps_every_row(db: Path):
    _ok(db, "upgrade", DBS_PREV)
    _seed_docs(db)
    before = _docs_snapshot(db)
    assert len(before["doc_pages"]) == 3 and len(before["doc_page_versions"]) == 6
    triggers = _names(db, "trigger")
    tables = _names(db, "table")
    indexes = _names(db, "index")
    children_sql = _q(
        db,
        "SELECT name, sql FROM sqlite_master WHERE name IN (?, ?, ?) ORDER BY name",
        _DOC_CHILDREN,
    )
    assert _source_type(db) == "VARCHAR(8)"
    assert not DBS_TABLES & tables

    _ok(db, "upgrade", DBS_REV)

    assert _version(db) == DBS_REV
    # Every docs row and column value, ids included, is kept; the children are not rebuilt.
    assert _docs_snapshot(db) == before
    assert (
        _q(
            db,
            "SELECT name, sql FROM sqlite_master WHERE name IN (?, ?, ?) ORDER BY name",
            _DOC_CHILDREN,
        )
        == children_sql
    )
    _assert_doc_links_intact(db)
    assert _names(db, "table") == tables | DBS_TABLES
    assert _names(db, "index") == indexes
    assert _names(db, "trigger") == triggers
    assert _names(db, "trigger") >= ALL_TRIGGERS | APPEND_ONLY_TRIGGERS | DOCS_TRIGGERS
    assert _source_type(db) == "VARCHAR(16)"
    # Both docs indexes still answer, and still follow doc_sections.
    assert _q(db, _PREFIX, ('"flight"*',)) == [(1,)]
    assert _q(db, _STEM, ("authenticate",)) == [(2,)]
    _exec(db, (_INSERT_DOC_SECTION, (2, "more", "More", "zebradiagram everywhere")))
    assert _q(db, _PREFIX, ('"zebradiagram"*',)) == [(4,)]
    assert _q(db, _STEM, ("zebradiagram",)) == [(4,)]
    # The ticket search still follows the tickets (its triggers were not touched).
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Kept'") == [(1,)]
    # History is still append-only.
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        _exec(db, ("UPDATE doc_page_versions SET body_md = 'rewritten'", ()))

    # The new source is accepted, only team-visible; an unknown source is refused.
    _exec(db, (_INSERT_GENERATED_PAGE, ("generated/db-schema", "team")))
    assert _q(db, "SELECT id, source, visibility FROM doc_pages WHERE path LIKE 'generated/%'") == [
        (4, "generated", "team")
    ]
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (_INSERT_GENERATED_PAGE, ("generated/secret", "lead")))
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(
            db,
            (
                "INSERT INTO doc_pages (path, title, source, spec_labels, created_at, "
                "updated_at) VALUES ('x/y', 'X', 'other', '[]', datetime('now'), "
                "datetime('now'))",
                (),
            ),
        )
    # A version and a comment on the generated page reference it like any page.
    _exec(
        db,
        (_INSERT_DOC_VERSION, (4, 1, "Schema", "# Schema", None, "a" * 40, None)),
        (_INSERT_DOC_COMMENT, (4, 2, "Nice diagram", 0)),
    )
    _assert_doc_links_intact(db)

    # db_schema_state: one row only, outcome from the known set.
    assert _columns(db, "db_schema_state") >= {
        "id",
        "request_seq",
        "handled_seq",
        "outcome",
        "error",
        "commit_sha",
        "blob_sha",
        "generator_version",
    }
    _exec(db, ("INSERT INTO db_schema_state (id) VALUES (1)", ()))
    assert _q(db, "SELECT request_seq, handled_seq, outcome FROM db_schema_state") == [(0, 0, None)]
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, ("INSERT INTO db_schema_state (id) VALUES (2)", ()))
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, ("UPDATE db_schema_state SET outcome = 'bad' WHERE id = 1", ()))
    _exec(db, ("UPDATE db_schema_state SET outcome = 'unchanged' WHERE id = 1", ()))


def test_db_schema_migration_downgrade_parks_the_generated_page(db: Path):
    _ok(db, "upgrade", DBS_REV)
    _seed_docs(db)
    _exec(
        db,
        (_INSERT_GENERATED_PAGE, ("generated/db-schema", "team")),
        (_INSERT_GENERATED_PAGE, ("generated/old", "team")),
        ("UPDATE doc_pages SET archived_at = '2026-11-04 08:00:00' WHERE id = 5", ()),
        (_INSERT_DOC_VERSION, (4, 1, "Schema", "# Schema", None, "a" * 40, None)),
        (_INSERT_DOC_VERSION, (4, 2, "Schema", "# Schema 2", None, "b" * 40, None)),
        (_INSERT_DOC_SECTION, (4, "diagram", "Diagram", "zebradiagram entities")),
        (_INSERT_DOC_COMMENT, (4, 2, "Nice diagram", 0)),
        ("INSERT INTO db_schema_state (id, request_seq) VALUES (1, 3)", ()),
    )
    before = _docs_snapshot(db)
    others = _rows(db, "doc_pages", "WHERE id NOT IN (4, 5)")
    triggers = _names(db, "trigger")
    tables = _names(db, "table")

    _ok(db, "downgrade", DBS_PREV)

    assert _version(db) == DBS_PREV
    assert _names(db, "table") == tables - DBS_TABLES
    assert _names(db, "trigger") == triggers
    assert _source_type(db) == "VARCHAR(8)"
    _assert_doc_links_intact(db)
    # Every other page is unchanged; the generated pages are archived repo pages now (an
    # already archived one keeps its time), with every child row kept.
    assert _rows(db, "doc_pages", "WHERE id NOT IN (4, 5)") == others
    parked = _q(db, "SELECT id, source, archived_at IS NOT NULL FROM doc_pages WHERE id IN (4, 5)")
    assert parked == [(4, "repo", 1), (5, "repo", 1)]
    assert _q(db, "SELECT archived_at FROM doc_pages WHERE id = 5") == [("2026-11-04 08:00:00",)]
    for child in _DOC_CHILDREN:
        assert _rows(db, child) == before[child], child
    assert _q(db, _PREFIX, ('"zebradiagram"*',)) == [(4,)]
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (_INSERT_GENERATED_PAGE, ("generated/new", "team")))

    # Upgrading again brings the parked pages back as generated pages, history intact.
    _ok(db, "upgrade", DBS_REV)
    assert _version(db) == DBS_REV
    assert _q(db, "SELECT id, source FROM doc_pages WHERE id IN (4, 5)") == [
        (4, "generated"),
        (5, "generated"),
    ]
    assert _rows(db, "doc_pages", "WHERE id NOT IN (4, 5)") == others
    for child in _DOC_CHILDREN:
        assert _rows(db, child) == before[child], child
    assert _q(db, "SELECT version, source_ref FROM doc_page_versions WHERE page_id = 4") == [
        (1, "a" * 40),
        (2, "b" * 40),
    ]
    assert _names(db, "table") == tables
    assert _q(db, "SELECT count(*) FROM db_schema_state") == [(0,)]
    _assert_doc_links_intact(db)


# ── Phase 12: the PR store, the publication tables and the outbox rebuild (D-04, D-12, D-17) ──

PRD_TABLES = {"github_pull_requests", "telegram_destinations", "telegram_subscriptions"}
PRD_INDEXES = {
    "ix_github_pull_requests_state",
    "uq_telegram_destinations_user_dm",
    "uq_telegram_destinations_channel",
}
PRD_OUTBOX_COLUMNS = {"destination_id", "topic"}
# Exactly the columns of outbound_telegram at 0023, the ones the previous release names.
_TG_0023_COLUMNS = (
    "id",
    "kind",
    "user_id",
    "notification_id",
    "dedupe_key",
    "post_key",
    "body_html",
    "part",
    "parts",
    "status",
    "attempts",
    "not_before",
    "lease_until",
    "last_error",
    "created_at",
    "sent_at",
    "posted_by",
    "cycle_key",
    "binding_gen",
    "chat_title",
    "expires_at",
    "quiet_bypass",
)
_INSERT_TG_0023 = (
    f"INSERT INTO outbound_telegram ({', '.join(_TG_0023_COLUMNS)}) "
    f"VALUES ({', '.join('?' * len(_TG_0023_COLUMNS))})"
)
_SELECT_TG_0023 = f"SELECT {', '.join(_TG_0023_COLUMNS)} FROM outbound_telegram ORDER BY id"
# Non-contiguous ids, every status and both kinds, each column given a value somewhere.
_TG_0023_ROWS = (
    # A sent DM.
    (3, "dm", 1, 10, "n:10", None, None, None, None, "sent", 1, "2026-11-20 10:00:00",
     None, None, "2026-11-20 09:59:00", "2026-11-20 10:00:05", None, None, None, None, None, 0),
    # A waiting meeting reminder through the quiet hours.
    (4, "dm", 2, 11, "n:11", None, "<b>Sync</b> in 15 min", None, None, "pending", 0,
     "2026-11-25 21:45:00", None, None, "2026-11-25 21:44:00", None, None, None, None, None,
     "2026-11-25 22:00:00", 1),
    # A failed DM with its code.
    (7, "dm", 1, 12, "n:12", None, None, None, None, "failed", 5, "2026-11-21 08:00:00",
     None, "http_500", "2026-11-21 07:00:00", None, None, None, None, None, None, 0),
    # A skipped DM (the user turned DMs off).
    (8, "dm", 2, 13, "n:13", None, None, None, None, "skipped", 0, "2026-11-21 09:00:00",
     None, "dms_off", "2026-11-21 09:00:00", None, None, None, None, None, None, 0),
    # A DM in flight, with its lease.
    (9, "dm", 1, 14, "n:14", None, "<b>UL-1</b> assigned", None, None, "sending", 1,
     "2026-11-25 12:00:00", "2026-11-25 12:01:00", None, "2026-11-25 11:59:00", None, None,
     None, None, None, None, 0),
    # The two parts of one team report.
    (12, "team_report", None, None, "r:1:2026-W47:abc:1", "r:1:2026-W47:abc", "Part one", 1, 2,
     "sent", 1, "2026-11-21 15:00:00", None, None, "2026-11-21 15:00:00",
     "2026-11-21 15:00:02", 2, "2026-W47", 1, "Team chat", None, 0),
    (13, "team_report", None, None, "r:1:2026-W47:abc:2", "r:1:2026-W47:abc", "Part two", 2, 2,
     "pending", 0, "2026-11-21 15:00:03", None, None, "2026-11-21 15:00:00", None, 2,
     "2026-W47", 1, "Team chat", None, 0),
)  # fmt: skip
_OUTBOX_DDL = "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'outbound_telegram'"
_INSERT_PR = (
    "INSERT INTO github_pull_requests (repo_full_name, pr_number, title, state, gh_created_at, "
    "gh_updated_at, first_seen_at, updated_at) VALUES (?, ?, 'A PR', 'open', datetime('now'), "
    "datetime('now'), datetime('now'), datetime('now'))"
)
_INSERT_DESTINATION = (
    "INSERT INTO telegram_destinations (kind, user_id, created_at) VALUES ('user_dm', ?, "
    "datetime('now'))"
)
_INSERT_SUBSCRIPTION = (
    "INSERT INTO telegram_subscriptions (destination_id, topic, created_at, updated_at) "
    "VALUES (?, 'pr_digest', datetime('now'), datetime('now'))"
)
_INSERT_TOPIC_ROW = (
    "INSERT INTO outbound_telegram (id, kind, user_id, dedupe_key, status, not_before, "
    "created_at, destination_id, topic) VALUES (?, ?, 1, ?, ?, datetime('now'), datetime('now'), "
    "?, 'pr_digest')"
)


def _seed_outbox_0023(db: Path) -> None:
    """Users 1 and 2 (a team report's `posted_by`), then the 0023 outbox rows."""
    _exec(
        db,
        (_INSERT_USER, ("andrew", "Andrew")),
        (_INSERT_USER, ("bella", "Bella")),
        *((_INSERT_TG_0023, row) for row in _TG_0023_ROWS),
    )


def _outbox_kind_check(db: Path) -> str:
    (ddl,) = _q(db, _OUTBOX_DDL)[0]
    match = re.search(r"CONSTRAINT ck_outbound_telegram_kind CHECK \((.*?)\)(,|\n)", ddl)
    assert match, ddl
    return match.group(1)


def _assert_outbox_shape(db: Path) -> None:
    """The status CHECK, the unique dedupe key, the drain index and both users FKs survive."""
    (ddl,) = _q(db, _OUTBOX_DDL)[0]
    assert ddl.count("REFERENCES users") == 2, ddl
    assert "CONSTRAINT ck_outbound_telegram_status CHECK" in ddl
    assert "CONSTRAINT uq_outbound_telegram_dedupe_key UNIQUE (dedupe_key)" in ddl
    assert "ix_outbound_telegram_status_not_before" in _names(db, "index")
    fks = {(r[2], r[3], r[4], r[6]) for r in _q(db, "PRAGMA foreign_key_list(outbound_telegram)")}
    assert {("users", "user_id", "id", "SET NULL"), ("users", "posted_by", "id", "SET NULL")} <= fks
    assert _q(db, "PRAGMA foreign_key_check") == []
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (_INSERT_TG_OUTBOX, ("dm", "n:10")))
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, ("UPDATE outbound_telegram SET status = 'queued' WHERE id = 3", ()))


def test_pr_digest_kind_prev_is_the_0017_check():
    """The downgrade restores exactly the kind CHECK 0017 set; the upgrade keeps all of it."""
    (path,) = sorted((API_ROOT / "alembic" / "versions").glob("0017_*.py"))
    assert f'"{_PRD._KIND_PREV}", name="ck_outbound_telegram_kind"' in path.read_text()
    assert _PRD._KIND_PREV == "kind IN ('dm', 'team_report')"
    assert _PRD._KIND_NEW == "kind IN ('dm', 'team_report', 'pub')"
    assert PRD_PREV == DBS_REV


def test_pr_digest_migration_rebuilds_outbound_telegram_and_keeps_every_row(db: Path):
    _ok(db, "upgrade", PRD_PREV)
    _seed_outbox_0023(db)
    before = _q(db, _SELECT_TG_0023)
    assert len(before) == len(_TG_0023_ROWS)
    triggers = _names(db, "trigger")
    tables = _names(db, "table")
    indexes = _names(db, "index")
    columns = _columns(db, "outbound_telegram")
    untouched_sql = dict(
        _q(
            db,
            "SELECT name, sql FROM sqlite_master WHERE tbl_name IN "
            "('tickets', 'comments', 'notifications', 'ticket_git_links')",
        )
    )
    assert columns == set(_TG_0023_COLUMNS)
    assert not PRD_TABLES & tables

    _ok(db, "upgrade", PRD_REV)

    assert _version(db) == PRD_REV
    # Every row and every column value, ids included; the new columns are empty.
    assert _q(db, _SELECT_TG_0023) == before
    assert _q(db, "SELECT destination_id, topic FROM outbound_telegram") == [(None, None)] * len(
        _TG_0023_ROWS
    )
    assert _columns(db, "outbound_telegram") == columns | PRD_OUTBOX_COLUMNS
    (ddl,) = _q(db, _OUTBOX_DDL)[0]
    assert "REFERENCES telegram_destinations (id) ON DELETE SET NULL" in ddl
    assert "fk_outbound_telegram_destination_id_telegram_destinations" in ddl
    assert _outbox_kind_check(db) == _PRD._KIND_NEW
    _assert_outbox_shape(db)
    # The new tables and their indexes; nothing else came or went.
    assert _names(db, "table") == tables | PRD_TABLES
    assert {i for i in _names(db, "index") if not i.startswith("sqlite_autoindex")} == {
        i for i in indexes if not i.startswith("sqlite_autoindex")
    } | PRD_INDEXES
    # The ticket, comment and docs triggers are all still there; tickets, comments,
    # notifications and ticket_git_links are not rebuilt.
    assert _names(db, "trigger") == triggers
    assert _names(db, "trigger") >= ALL_TRIGGERS | APPEND_ONLY_TRIGGERS | DOCS_TRIGGERS
    assert (
        dict(
            _q(
                db,
                "SELECT name, sql FROM sqlite_master WHERE tbl_name IN "
                "('tickets', 'comments', 'notifications', 'ticket_git_links')",
            )
        )
        == untouched_sql
    )
    # The migration writes no data row.
    for table in PRD_TABLES:
        assert _q(db, f"SELECT COUNT(*) FROM {table}") == [(0,)], table


def test_pr_digest_migration_accepts_the_previous_release_rows(db: Path):
    _ok(db, "upgrade", PRD_REV)
    _exec(db, (_INSERT_USER, ("andrew", "Andrew")), (_INSERT_USER, ("bella", "Bella")))

    # The 0023 release inserts with exactly its own column list, and reads it back.
    dm, part = _TG_0023_ROWS[1], _TG_0023_ROWS[5]
    _exec(db, (_INSERT_TG_0023, dm), (_INSERT_TG_0023, part))
    assert _q(db, _SELECT_TG_0023) == [dm, part]
    assert _q(db, "SELECT destination_id, topic FROM outbound_telegram") == [(None, None)] * 2

    # The wider kind: `pub` is accepted, anything else is not.
    _exec(db, (_INSERT_TG_OUTBOX, ("pub", "p:1")))
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (_INSERT_TG_OUTBOX, ("other", "p:2")))

    # One PR row per repo and number.
    _exec(db, (_INSERT_PR, ("ulbi-project-group-12/api", 12)))
    _exec(db, (_INSERT_PR, ("ulbi-project-group-12/web", 12)))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (_INSERT_PR, ("ulbi-project-group-12/api", 12)))
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(
            db,
            (
                "UPDATE github_pull_requests SET state = 'draft' WHERE pr_number = 12",
                (),
            ),
        )

    # The destination CHECKs and partial unique indexes, the subscription's unique pair.
    _exec(db, (_INSERT_DESTINATION, (1,)))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (_INSERT_DESTINATION, (1,)))
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (_INSERT_DESTINATION, (None,)))
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(
            db,
            (
                "INSERT INTO telegram_destinations (kind, chat_id, created_at) "
                "VALUES ('team_chat', -100, datetime('now'))",
                (),
            ),
        )
    _exec(db, (_INSERT_SUBSCRIPTION, (1,)))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        _exec(db, (_INSERT_SUBSCRIPTION, (1,)))

    # Every new table is AUTOINCREMENT: an insert leaves its sqlite_sequence mark.
    marks = dict(_q(db, "SELECT name, seq FROM sqlite_sequence"))
    assert marks["github_pull_requests"] == 2
    assert marks["telegram_destinations"] == 1
    assert marks["telegram_subscriptions"] == 1
    assert "outbound_telegram" not in marks  # never AUTOINCREMENT (0017)


def test_pr_digest_migration_downgrade_drops_waiting_publications_only(db: Path):
    _ok(db, "upgrade", PRD_REV)
    _seed_outbox_0023(db)
    _exec(
        db,
        (_INSERT_DESTINATION, (1,)),
        (_INSERT_SUBSCRIPTION, (1,)),
        (_INSERT_PR, ("ulbi-project-group-12/api", 12)),
        (_INSERT_TOPIC_ROW, (20, "dm", "p:pr_digest:1:a", "sent", 1)),
        (_INSERT_TOPIC_ROW, (21, "dm", "p:pr_digest:1:b", "pending", 1)),
        (_INSERT_TOPIC_ROW, (22, "dm", "p:pr_digest:1:c", "sending", 1)),
        (_INSERT_TOPIC_ROW, (23, "dm", "p:pr_digest:1:d", "failed", 1)),
        (_INSERT_TOPIC_ROW, (24, "pub", "p:pr_digest:2:a", "sent", None)),
        (_INSERT_TOPIC_ROW, (25, "pub", "p:pr_digest:2:b", "pending", None)),
    )
    kept_ids = (*(row[0] for row in _TG_0023_ROWS), 20, 23)
    kept = [r for r in _q(db, _SELECT_TG_0023) if r[0] in kept_ids]
    assert len(kept) == len(_TG_0023_ROWS) + 2
    tables = _names(db, "table")
    triggers = _names(db, "trigger")

    _ok(db, "downgrade", PRD_PREV)

    assert _version(db) == PRD_PREV
    # The 0023 rows and the sent and failed topic rows (now plain DM history) are identical;
    # the waiting topic rows and every `pub` row are gone.
    assert _q(db, _SELECT_TG_0023) == kept
    assert _columns(db, "outbound_telegram") == set(_TG_0023_COLUMNS)
    assert _outbox_kind_check(db) == _PRD._KIND_PREV
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _exec(db, (_INSERT_TG_OUTBOX, ("pub", "p:3")))
    (ddl,) = _q(db, _OUTBOX_DDL)[0]
    assert "telegram_destinations" not in ddl
    _assert_outbox_shape(db)
    assert _names(db, "table") == tables - PRD_TABLES
    assert not PRD_INDEXES & _names(db, "index")
    assert _names(db, "trigger") == triggers

    # Upgrading again works and keeps the rows.
    _ok(db, "upgrade", PRD_REV)
    assert _q(db, _SELECT_TG_0023) == kept
    assert _names(db, "table") == tables
    assert _outbox_kind_check(db) == _PRD._KIND_NEW


def _schema_clauses(db: Path) -> dict[str, list[str]]:
    """Each schema object's DDL as its sorted clauses (a batch rebuild may reorder the table
    constraints; their text and set are what must come back)."""
    return {
        name: sorted(line.strip().rstrip(",").strip() for line in (sql or "").splitlines())
        for name, sql in _q(
            db, "SELECT name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"
        )
    }


def test_pr_digest_migration_round_trip_restores_the_same_schema(db: Path):
    _ok(db, "upgrade", PRD_REV)
    schema = _schema_clauses(db)

    _ok(db, "downgrade", PRD_PREV)
    _ok(db, "upgrade", PRD_REV)

    assert _schema_clauses(db) == schema
    assert _q(db, "PRAGMA foreign_key_check") == []


# ── Phase dates (ADR 0031): phases.start_date, phases.due_date ───────────────────────────────
# These tests use only the phase-dates revision and its down revision (read from
# `*_phase_dates.py`), so they do not move when HEAD does.

PDATES_REV = _PDATES.revision
PDATES_PREV = _PDATES.down_revision


def _phases_column(db: Path, name: str) -> tuple | None:
    return next((c for c in _q(db, "PRAGMA table_info(phases)") if c[1] == name), None)


def test_phase_dates_migration_adds_and_drops_the_two_dates(db: Path):
    _ok(db, "upgrade", PDATES_PREV)
    _exec(
        db,
        (_INSERT_USER, ("andrew", "Andrew")),
        (_INSERT_TICKET, ("Kept ticket",)),
        (_INSERT_PHASE, ("1", "TODO")),
        (_INSERT_PHASE, ("2", "DONE")),
        ("UPDATE phases SET schedule = 'W1-W2' WHERE num = '1'", ()),
        ("UPDATE tickets SET phase_id = 1", ()),
        ("INSERT INTO phase_links (phase_id, depends_on_id) VALUES (2, 1)", ()),
    )
    assert _phases_column(db, "start_date") is None
    assert _phases_column(db, "due_date") is None
    triggers = _names(db, "trigger")
    indexes = _names(db, "index")
    before = _q(db, "SELECT id, num, title, area, status, schedule, revision FROM phases")

    _ok(db, "upgrade", PDATES_REV)

    assert _version(db) == PDATES_REV
    for name in ("start_date", "due_date"):
        col = _phases_column(db, name)
        # (cid, name, type, notnull, dflt_value, pk): DATE, nullable, no default.
        assert col is not None and (col[2], col[3], col[4]) == ("DATE", 0, None), col
    # Every phase kept as it was, with no dates; the free-text schedule is untouched.
    assert _q(db, "SELECT id, num, title, area, status, schedule, revision FROM phases") == before
    assert _q(db, "SELECT start_date, due_date FROM phases") == [(None, None), (None, None)]
    # A plain ADD COLUMN: no rebuild, so ids, links, the ticket's phase and every trigger stay.
    assert _q(db, "SELECT phase_id, depends_on_id FROM phase_links") == [(2, 1)]
    assert _q(db, "SELECT phase_id FROM tickets") == [(1,)]
    assert _names(db, "trigger") == triggers
    assert _names(db, "index") == indexes
    assert _q(db, "SELECT rowid FROM tickets_fts WHERE tickets_fts MATCH 'Kept'") == [(1,)]
    assert "AUTOINCREMENT" in _q(db, "SELECT sql FROM sqlite_master WHERE name = 'phases'")[0][0]
    # The previous release's insert (no date columns) still works: deploy-safe.
    _exec(
        db,
        (_INSERT_PHASE, ("3", "TODO")),
        ("UPDATE phases SET start_date = '2026-11-09', due_date = '2026-11-20' WHERE id = 1", ()),
    )
    assert _q(db, "SELECT start_date, due_date FROM phases WHERE id = 3") == [(None, None)]

    _ok(db, "downgrade", PDATES_PREV)

    assert _version(db) == PDATES_PREV
    assert _phases_column(db, "start_date") is None
    assert _phases_column(db, "due_date") is None
    assert _q(db, "SELECT id, num, schedule FROM phases ORDER BY id") == [
        (1, "1", "W1-W2"),
        (2, "2", None),
        (3, "3", None),
    ]
    assert _q(db, "SELECT phase_id, depends_on_id FROM phase_links") == [(2, 1)]
    assert _q(db, "SELECT phase_id FROM tickets") == [(1,)]
    assert _names(db, "trigger") == triggers

    _ok(db, "upgrade", PDATES_REV)
    assert _q(db, "SELECT start_date, due_date FROM phases WHERE id = 1") == [(None, None)]
