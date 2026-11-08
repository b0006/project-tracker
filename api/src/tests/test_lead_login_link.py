"""The lead's one-time sign-in link (AUTH-PL-07, D-10, D-11, D-22, A2): a lead, or the operator
through the CLI, gets a 24-hour, single-use `lead_login` link for a teammate, shown once. The
teammate opens it and presses Sign in. It is never offered over MCP.
"""

from __future__ import annotations

import logging
import re
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import time_machine
from httpx import AsyncClient
from sqlalchemy import select, update

from src.api.v1.auth import limiter
from src.core.config import settings
from src.core.db import SessionLocal
from src.core.security import decode_token, hash_secret
from src.models import AuthLink, User
from src.services import user_service

from .conftest import _login
from .test_cli import _cli, _run

CONSUME = "/api/v1/auth/email-link/consume"
CHANGE = "/api/v1/auth/change-password"
NEW_PW = "a-new-password-123"
T0 = datetime(2026, 11, 12, 9, 0, tzinfo=UTC)
MISSING_ID = 999_999
_CLI_LINE = re.compile(
    r"^One-time sign-in link for (\S+) \(works once, for 24 hours; shown once\): (\S+)$"
)
_PREFIX = settings.PUBLIC_UI_URL.rstrip("/") + "/signin/link#"


def _url(user_id: int) -> str:
    return f"/api/v1/users/{user_id}/login-link"


@pytest.fixture(autouse=True)
def _fresh_limits(monkeypatch: pytest.MonkeyPatch):
    # slowapi keeps its counters in process memory: start and end clean.
    for name in ("LINK_SPEND_RATE_LIMIT", "LINK_SPEND_GLOBAL_RATE_LIMIT"):
        monkeypatch.setattr(settings, name, "100000/minute")
    limiter.reset()
    yield
    limiter.reset()


def _token(url: str) -> str:
    assert url.startswith(_PREFIX), url
    token = url[len(_PREFIX) :]
    assert token and "#" not in token
    return token


def _assert_invalid_link(r) -> None:
    assert r.status_code == 400, r.text
    assert r.json()["code"] == "invalid_link"


async def _links(user_id: int) -> list[AuthLink]:
    async with SessionLocal() as db:
        return list(
            (
                await db.execute(
                    select(AuthLink).where(AuthLink.user_id == user_id).order_by(AuthLink.id)
                )
            )
            .scalars()
            .all()
        )


async def test_tracer_a_lead_copies_a_link_and_the_teammate_signs_in_with_it_once(
    client: AsyncClient, lead: User, lead_auth: dict, member: User
):
    before = datetime.now(UTC)
    r = await client.post(_url(member.id), headers=lead_auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body) == {"url", "expires_at"}
    token = _token(body["url"])
    expires_at = datetime.fromisoformat(body["expires_at"].replace("Z", "+00:00"))
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    assert timedelta(hours=24) <= expires_at - before <= timedelta(hours=24, seconds=5)

    (link,) = await _links(member.id)
    assert link.purpose == "lead_login"
    assert link.created_by == lead.id
    assert link.email is None and link.code_hash is None
    assert link.token_hash != token

    client.cookies.clear()
    r = await client.post(CONSUME, json={"token": token})
    assert r.status_code == 200, r.text
    assert r.json()["user"]["id"] == member.id
    assert decode_token(r.json()["access_token"]).amr == "link"

    client.cookies.clear()
    _assert_invalid_link(await client.post(CONSUME, json={"token": token}))


# ── refusals ───────────────────────────────────────────────────────────────────


async def _set(user_id: int, **values) -> None:
    async with SessionLocal() as db:
        await db.execute(update(User).where(User.id == user_id).values(**values))
        await db.commit()


async def _user(user_id: int) -> User:
    async with SessionLocal() as db:
        u = await db.get(User, user_id)
        assert u is not None
        return u


async def test_the_system_user_is_refused_with_system_user(client: AsyncClient, lead_auth: dict):
    async with SessionLocal() as db:
        system = await user_service.github_system_user(db)
        await db.commit()
    r = await client.post(_url(system.id), headers=lead_auth)
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "system_user"
    assert await _links(system.id) == []


async def test_a_deactivated_user_is_refused_with_account_deactivated(
    client: AsyncClient, lead_auth: dict, member: User
):
    await _set(member.id, is_active=False)
    r = await client.post(_url(member.id), headers=lead_auth)
    assert r.status_code == 409, r.text
    assert r.json() == {
        "detail": "This account is deactivated. Reactivate it first.",
        "code": "account_deactivated",
    }
    assert await _links(member.id) == []


async def test_a_member_is_forbidden_before_any_lookup(
    client: AsyncClient, member_auth: dict, lead: User
):
    for target in (lead.id, MISSING_ID):
        r = await client.post(_url(target), headers=member_auth)
        assert r.status_code == 403, r.text
        assert r.json()["code"] == "forbidden"
    assert await _links(lead.id) == []


async def test_an_unknown_id_is_not_found_for_a_lead(client: AsyncClient, lead_auth: dict):
    r = await client.post(_url(MISSING_ID), headers=lead_auth)
    assert r.status_code == 404, r.text
    assert r.json()["code"] == "not_found"


# ── lifetime and single use ────────────────────────────────────────────────────


async def test_a_new_link_supersedes_the_older_one(
    client: AsyncClient, lead_auth: dict, member: User
):
    first = _token((await client.post(_url(member.id), headers=lead_auth)).json()["url"])
    second = _token((await client.post(_url(member.id), headers=lead_auth)).json()["url"])
    assert first != second
    client.cookies.clear()
    _assert_invalid_link(await client.post(CONSUME, json={"token": first}))
    r = await client.post(CONSUME, json={"token": second})
    client.cookies.clear()
    assert r.status_code == 200, r.text
    assert r.json()["user"]["id"] == member.id


async def test_a_user_without_an_email_gets_a_working_link(
    client: AsyncClient, lead_auth: dict, member: User
):
    assert (await _user(member.id)).email is None
    token = _token((await client.post(_url(member.id), headers=lead_auth)).json()["url"])
    client.cookies.clear()
    r = await client.post(CONSUME, json={"token": token})
    client.cookies.clear()
    assert r.status_code == 200, r.text
    assert (await _user(member.id)).email_verified_at is None


async def test_spending_a_lead_link_never_verifies_the_email(
    client: AsyncClient, lead_auth: dict, member: User
):
    await _set(member.id, email="member@example.com", email_verified_at=None)
    token = _token((await client.post(_url(member.id), headers=lead_auth)).json()["url"])
    client.cookies.clear()
    r = await client.post(CONSUME, json={"token": token})
    client.cookies.clear()
    assert r.status_code == 200, r.text
    assert (await _user(member.id)).email_verified_at is None


async def _lead_auth_now(client: AsyncClient, lead: User) -> dict:
    """Sign the lead in at the frozen clock, so the access JWT is valid at T0."""
    auth = await _login(client, lead.username)
    client.cookies.clear()
    return auth


async def test_the_link_works_at_23_59(client: AsyncClient, lead: User, member: User):
    with time_machine.travel(T0, tick=False) as traveller:
        auth = await _lead_auth_now(client, lead)
        token = _token((await client.post(_url(member.id), headers=auth)).json()["url"])
        traveller.move_to(T0 + timedelta(hours=23, minutes=59))
        r = await client.post(CONSUME, json={"token": token})
        client.cookies.clear()
        assert r.status_code == 200, r.text


async def test_the_link_is_dead_at_24_01(client: AsyncClient, lead: User, member: User):
    with time_machine.travel(T0, tick=False) as traveller:
        auth = await _lead_auth_now(client, lead)
        r = await client.post(_url(member.id), headers=auth)
        assert r.status_code == 200, r.text
        token = _token(r.json()["url"])
        traveller.move_to(T0 + timedelta(hours=24, minutes=1))
        _assert_invalid_link(await client.post(CONSUME, json={"token": token}))


# ── a lead's lockdown kills pending links (CR-01) ──────────────────────────────


async def test_a_lead_reset_kills_a_pending_lead_link_and_an_emailed_login_link(
    client: AsyncClient, lead_auth: dict, member: User, monkeypatch: pytest.MonkeyPatch
):
    """A link session skips the current password on change-password, so a link that survived
    the reset would hand the account back to whoever holds it."""
    monkeypatch.setattr(settings, "EMAIL_LINK_RATE_LIMIT", "100000/minute")
    monkeypatch.setattr(settings, "EMAIL_LINK_GLOBAL_RATE_LIMIT", "100000/minute")
    await _set(member.id, email="member@example.com")
    lead_token = _token((await client.post(_url(member.id), headers=lead_auth)).json()["url"])
    r = await client.post("/api/v1/auth/email-link", json={"email": "member@example.com"})
    assert r.status_code == 202, r.text
    assert {link.purpose for link in await _links(member.id)} == {"lead_login", "login"}

    r = await client.post(f"/api/v1/users/{member.id}/reset-password", headers=lead_auth)
    assert r.status_code == 200, r.text

    assert all(link.superseded_at is not None for link in await _links(member.id))
    client.cookies.clear()
    _assert_invalid_link(await client.post(CONSUME, json={"token": lead_token}))


async def test_deactivate_then_reactivate_never_revives_a_pending_lead_link(
    client: AsyncClient, lead_auth: dict, member: User
):
    token = _token((await client.post(_url(member.id), headers=lead_auth)).json()["url"])
    r = await client.delete(f"/api/v1/users/{member.id}", headers=lead_auth)
    assert r.status_code == 204, r.text
    r = await client.post(f"/api/v1/users/{member.id}/reactivate", headers=lead_auth)
    assert r.status_code == 200, r.text

    client.cookies.clear()
    _assert_invalid_link(await client.post(CONSUME, json={"token": token}))
    # A link the lead copies after the reactivation works as usual.
    fresh = _token((await client.post(_url(member.id), headers=lead_auth)).json()["url"])
    client.cookies.clear()
    r = await client.post(CONSUME, json={"token": fresh})
    client.cookies.clear()
    assert r.status_code == 200, r.text


# ── the must-change teammate (D-10) ────────────────────────────────────────────


async def test_a_must_change_user_sets_a_password_through_the_link_without_the_temporary_one(
    client: AsyncClient, lead_auth: dict, pending_user: User
):
    token = _token((await client.post(_url(pending_user.id), headers=lead_auth)).json()["url"])
    client.cookies.clear()
    r = await client.post(CONSUME, json={"token": token})
    client.cookies.clear()
    assert r.status_code == 200, r.text
    assert r.json()["user"]["must_change_password"] is True

    access = r.json()["access_token"]
    r = await client.post(
        CHANGE, json={"new_password": NEW_PW}, headers={"Authorization": f"Bearer {access}"}
    )
    client.cookies.clear()
    assert r.status_code == 200, r.text
    assert r.json()["user"]["must_change_password"] is False
    assert (await _user(pending_user.id)).must_change_password is False


# ── the audit line (D-22) ──────────────────────────────────────────────────────


def _audit_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        rec.getMessage()
        for rec in caplog.records
        if rec.getMessage().startswith("lead sign-in link created")
    ]


async def test_rest_creation_logs_ids_and_never_the_token_or_url(
    client: AsyncClient, lead: User, lead_auth: dict, member: User, caplog
):
    caplog.set_level(logging.DEBUG)
    r = await client.post(_url(member.id), headers=lead_auth)
    assert r.status_code == 200, r.text
    url = r.json()["url"]
    token = _token(url)
    (link,) = await _links(member.id)
    assert _audit_lines(caplog) == [
        f"lead sign-in link created actor={lead.id} target={member.id} link={link.id}"
    ]
    assert token not in caplog.text and url not in caplog.text


# ── the CLI (actor SYSTEM) ─────────────────────────────────────────────────────


async def test_cli_login_link_in_process_signs_in_once_as_system_and_logs_ids_only(
    client: AsyncClient, member: User, caplog
):
    from src import cli

    caplog.set_level(logging.DEBUG)
    user, url, expires_at = await cli._login_link("MEMBER")
    assert user.id == member.id
    token = _token(url)
    (link,) = await _links(member.id)
    assert link.created_by is None and link.purpose == "lead_login"
    assert expires_at == link.expires_at.replace(tzinfo=expires_at.tzinfo)
    assert link.expires_at - link.created_at == timedelta(hours=24)
    assert _audit_lines(caplog) == [
        f"lead sign-in link created actor=SYSTEM target={member.id} link={link.id}"
    ]
    assert token not in caplog.text and url not in caplog.text

    client.cookies.clear()
    r = await client.post(CONSUME, json={"token": token})
    client.cookies.clear()
    assert r.status_code == 200, r.text
    assert r.json()["user"]["id"] == member.id
    _assert_invalid_link(await client.post(CONSUME, json={"token": token}))


@pytest.fixture
def cli_db(tmp_path: Path) -> Path:
    r = _run(tmp_path, "-m", "alembic", "upgrade", "head")
    assert r.returncode == 0, r.stdout + r.stderr
    return tmp_path


def _cli_links(tmp_path: Path) -> list[tuple]:
    with sqlite3.connect(tmp_path / "cli.db") as conn:
        return conn.execute(
            "SELECT user_id, purpose, token_hash, created_by, email, used_at FROM auth_links"
        ).fetchall()


def test_cli_login_link_prints_one_line_with_the_url(cli_db: Path):
    assert _cli(cli_db, "create-user", "-u", "Mira", "-n", "Mira").returncode == 0
    r = _cli(cli_db, "login-link", "--username", "MIRA")
    assert r.returncode == 0, r.stdout + r.stderr
    lines = [line for line in r.stdout.splitlines() if line.strip()]
    assert len(lines) == 1, r.stdout
    match = _CLI_LINE.match(lines[0])
    assert match, r.stdout
    assert match.group(1) == "Mira"
    url = match.group(2)
    assert "/signin/link#" in url
    token = url.split("#", 1)[1]
    assert token not in r.stderr

    ((user_id, purpose, token_hash, created_by, email, used_at),) = _cli_links(cli_db)
    assert purpose == "lead_login" and created_by is None and email is None and used_at is None
    assert token_hash == hash_secret(token)
    with sqlite3.connect(cli_db / "cli.db") as conn:
        (mira_id,) = conn.execute("SELECT id FROM users WHERE username = 'Mira'").fetchone()
    assert user_id == mira_id

    # -u works too, and a second link supersedes the first.
    r = _cli(cli_db, "login-link", "-u", "mira")
    assert r.returncode == 0, r.stdout + r.stderr
    assert len(_cli_links(cli_db)) == 2


def test_cli_login_link_refuses_unknown_system_and_deactivated_users(cli_db: Path):
    r = _cli(cli_db, "login-link", "--username", "nobody")
    assert r.returncode == 1 and "(code: not_found)" in r.stderr
    r = _cli(cli_db, "login-link", "--username", "github")
    assert r.returncode == 1 and "(code: system_user)" in r.stderr
    assert _cli(cli_db, "create-user", "-u", "gone", "-n", "Gone").returncode == 0
    with sqlite3.connect(cli_db / "cli.db") as conn:
        conn.execute("UPDATE users SET is_active = 0 WHERE username = 'gone'")
    r = _cli(cli_db, "login-link", "--username", "gone")
    assert r.returncode == 1 and "(code: account_deactivated)" in r.stderr
    assert _cli_links(cli_db) == []
