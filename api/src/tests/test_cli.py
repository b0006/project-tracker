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
