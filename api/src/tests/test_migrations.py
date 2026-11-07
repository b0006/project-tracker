"""Alembic migrations against real file DBs, run as subprocesses like the deploy does.

The rest of the suite builds its schema with `create_all`, so only these tests see what the
migrations actually produce (e.g. the tickets FTS triggers that 0003 silently dropped).
"""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

API_ROOT = Path(__file__).resolve().parents[2]

ALL_TRIGGERS = {
    "tickets_ai",
    "tickets_ad",
    "tickets_au",
    "comments_ai",
    "comments_ad",
    "comments_au",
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
    assert _version(db) == "0006"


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
    assert rows == {"andrew": ("lead", 0, 0), "zed": ("member", 0, 0)}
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

    _ok(db, "downgrade", "-1")
    assert _version(db) == "0005"
    cols = _columns(db, "users")
    assert not {"role", "must_change_password", "token_version"} & cols
    assert "ix_users_username" in _names(db, "index")
    assert "uq_users_username_lower" not in _names(db, "index")
    assert _q(db, "SELECT username FROM users") == [("andrew",)]

    _ok(db, "upgrade", "head")
    assert _version(db) == "0006"
    assert _q(db, "SELECT username, role FROM users") == [("andrew", "lead")]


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
