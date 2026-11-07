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
from pathlib import Path

import pytest

from src.core.security import TEMP_PASSWORD_ALPHABET, verify_password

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
    }


def _run(tmp_path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *args],
        cwd=API_ROOT,
        env=_env(tmp_path),
        capture_output=True,
        text=True,
        timeout=120,
    )


def _cli(tmp_path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return _run(tmp_path, "-m", "src.cli", *args)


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
