"""The built-in `github` system user (D-18, GH-07, Pitfall 9).

It exists for attribution only: nobody signs in as it, holds a session or an API token for it, or
gives it a password or a role (REST, MCP, CLI); and it never shows up as a teammate.

The REST and MCP tests run on the shared in-memory DB, where `user_service.github_system_user`
creates the row lazily (`create_all` has no migration rows). The CLI test runs `python -m src.cli`
against a temp file DB built by `alembic upgrade head`, so it meets the row migration 0012 inserts.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from src import mcp_server as m
from src.core.db import SessionLocal
from src.core.security import create_access_token, generate_api_token
from src.models import ApiToken, User
from src.services import user_service

from .test_cli import _cli, _run

_PW = "pw-12345678"


def _bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _assert_code(r, status: int, code: str) -> None:
    assert r.status_code == status, r.text
    assert r.json()["code"] == code, r.text


async def _system_user() -> User:
    async with SessionLocal() as db:
        user = await user_service.github_system_user(db)
        await db.commit()
        await db.refresh(user)
        return user


@pytest.fixture
async def system_user(_truncate) -> User:
    return await _system_user()


@pytest.fixture
def as_user(monkeypatch):
    def _set(user):
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id if user else None)

    return _set


async def _api_token_for(user: User) -> str:
    raw, hashed = generate_api_token()
    async with SessionLocal() as db:
        db.add(ApiToken(user_id=user.id, name="sneaky", token_hash=hashed))
        await db.commit()
    return raw


# ── Task 1: get-or-create, sign-in and token refusals, admin refusals ────────


async def test_github_system_user_is_get_or_create_and_found_by_flag(_truncate):
    async with SessionLocal() as db:
        first = await user_service.github_system_user(db)
        await db.commit()
    async with SessionLocal() as db:
        # Renaming it does not matter: the helper finds it by `is_system`, never by username.
        row = await db.get(User, first.id)
        row.username = "renamed-bot"
        await db.commit()
    async with SessionLocal() as db:
        second = await user_service.github_system_user(db)
        await db.commit()
        count = (
            await db.execute(select(func.count()).select_from(User).where(User.is_system))
        ).scalar_one()
    assert second.id == first.id
    assert count == 1
    assert first.username == "github"
    assert first.name == "GitHub"
    assert first.role == "member"
    assert first.is_active is True
    assert first.must_change_password is False
    assert first.password_hash == "!system-account-no-login"


async def test_github_system_user_takes_the_fallback_name_when_github_is_taken(mk_user):
    human = await mk_user("GitHub", "A Human")
    bot = await _system_user()
    assert bot.id != human.id
    assert bot.username == "github-system"
    assert bot.is_system is True


async def test_login_as_github_is_invalid_credentials_whatever_the_password(
    client: AsyncClient, system_user
):
    for password in ("!system-account-no-login", "anything-at-all", _PW):
        r = await client.post(
            "/api/v1/auth/login", json={"username": "github", "password": password}
        )
        _assert_code(r, 401, "invalid_credentials")
    # Same code, same message as an unknown user: nothing tells the account exists.
    unknown = await client.post("/api/v1/auth/login", json={"username": "nobody", "password": _PW})
    gh = await client.post("/api/v1/auth/login", json={"username": "GITHUB", "password": _PW})
    assert gh.json() == unknown.json()


async def test_check_credentials_runs_the_dummy_hash_for_the_system_user(system_user, monkeypatch):
    from src.services import auth_service

    seen: list[str] = []

    def _spy(plain: str, hashed: str) -> bool:
        seen.append(hashed)
        return True  # even a "correct" verify must not let it in

    monkeypatch.setattr(auth_service, "verify_password", _spy)
    with pytest.raises(auth_service.AuthenticationError) as exc:
        await auth_service.check_credentials(system_user, "whatever")
    assert exc.value.code == "invalid_credentials"
    assert seen == [auth_service._dummy_hash()]


async def test_a_jwt_for_the_system_user_is_refused(client: AsyncClient, system_user):
    access, _, _ = create_access_token(
        system_user.id, system_user.username, system_user.name, system_user.token_version
    )
    _assert_code(
        await client.get("/api/v1/auth/me", headers=_bearer(access)), 401, "account_deactivated"
    )
    _assert_code(
        await client.get("/api/v1/tickets", headers=_bearer(access)), 401, "account_deactivated"
    )


async def test_an_api_token_for_the_system_user_is_refused_on_rest_and_mcp(
    client: AsyncClient, system_user, as_user
):
    raw = await _api_token_for(system_user)
    _assert_code(
        await client.get("/api/v1/auth/me", headers=_bearer(raw)), 401, "account_deactivated"
    )
    _assert_code(
        await client.get("/api/v1/tickets", headers=_bearer(raw)), 401, "account_deactivated"
    )
    assert await m.ApiTokenVerifier().verify_token(raw) is None
    # Even if a verified token somehow named it, `_actor` refuses it.
    as_user(system_user)
    with pytest.raises(m.ToolError, match="Not authenticated"):
        await m.whoami()


async def test_lead_admin_routes_refuse_the_system_user(
    client: AsyncClient, system_user, lead_auth
):
    before = await _snapshot(system_user.id)
    uid = system_user.id
    _assert_code(
        await client.patch(f"/api/v1/users/{uid}", json={"name": "Hacked"}, headers=lead_auth),
        409,
        "system_user",
    )
    _assert_code(
        await client.patch(f"/api/v1/users/{uid}/role", json={"role": "lead"}, headers=lead_auth),
        409,
        "system_user",
    )
    _assert_code(
        await client.post(f"/api/v1/users/{uid}/reset-password", headers=lead_auth),
        409,
        "system_user",
    )
    _assert_code(await client.delete(f"/api/v1/users/{uid}", headers=lead_auth), 409, "system_user")
    _assert_code(
        await client.post(f"/api/v1/users/{uid}/reactivate", headers=lead_auth),
        409,
        "system_user",
    )
    assert await _snapshot(uid) == before


async def test_a_member_still_gets_forbidden_first(client: AsyncClient, system_user, member_auth):
    # Authorization before the system-user check (ROLE-02 order).
    r = await client.post(f"/api/v1/users/{system_user.id}/reset-password", headers=member_auth)
    _assert_code(r, 403, "forbidden")


async def test_mcp_admin_tools_cannot_reach_the_system_user(system_user, lead, as_user):
    as_user(lead)
    for call in (
        m.set_user_role(username="github", role="lead"),
        m.set_user_active(username="github", active=False),
    ):
        with pytest.raises(m.ToolError, match="not_found"):
            await call


async def test_new_accounts_can_never_be_named_github(client: AsyncClient, lead_auth):
    for name in ("github", "GitHub", " GITHUB "):
        r = await client.post(
            "/api/v1/users",
            json={"username": name, "name": "X", "role": "member"},
            headers=lead_auth,
        )
        _assert_code(r, 409, "username_taken")
        assert "built-in GitHub account" in r.json()["detail"]


async def test_renaming_a_user_to_github_is_refused(client: AsyncClient, member, member_auth):
    r = await client.patch(
        f"/api/v1/users/{member.id}", json={"username": "github"}, headers=member_auth
    )
    _assert_code(r, 409, "username_taken")


async def test_renaming_onto_the_fallback_system_name_is_taken(
    client: AsyncClient, mk_user, lead_auth
):
    human = await mk_user("GitHub", "A Human")
    await _system_user()  # takes `github-system`
    r = await client.patch(
        f"/api/v1/users/{human.id}", json={"username": "github-system"}, headers=lead_auth
    )
    _assert_code(r, 409, "username_taken")


async def _snapshot(uid: int) -> tuple:
    async with SessionLocal() as db:
        u = await db.get(User, uid)
        return (
            u.username,
            u.name,
            u.role,
            u.is_active,
            u.password_hash,
            u.must_change_password,
            u.token_version,
        )


# ── CLI (subprocess against a migrated file DB, like test_cli.py) ────────────


def _system_row(tmp_path: Path) -> tuple:
    with sqlite3.connect(tmp_path / "cli.db") as conn:
        return conn.execute(
            "SELECT username, role, is_active, password_hash, must_change_password, token_version "
            "FROM users WHERE is_system = 1"
        ).fetchone()


def test_cli_refuses_the_system_user(tmp_path: Path):
    r = _run(tmp_path, "-m", "alembic", "upgrade", "head")
    assert r.returncode == 0, r.stdout + r.stderr
    before = _system_row(tmp_path)
    assert before[0] == "github"

    r = _cli(tmp_path, "create-user", "--username", "github", "--name", "X")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "username_taken" in r.stderr
    assert "Temporary password" not in r.stdout

    for args in (
        ("reset-password", "--username", "github"),
        ("reset-password", "--username", "GitHub"),
        ("set-role", "--username", "github", "--role", "lead"),
    ):
        r = _cli(tmp_path, *args)
        assert r.returncode == 1, r.stdout + r.stderr
        assert "(code: system_user)" in r.stderr, r.stderr
        assert "Temporary password" not in r.stdout

    assert _system_row(tmp_path) == before


# ── Task 2: never a teammate (users, assignees, MCP, mentions, team, report) ─


async def test_users_list_never_shows_it_and_detail_is_404(
    client: AsyncClient, system_user, lead_auth, member_auth, member
):
    for auth in (lead_auth, member_auth):
        r = await client.get("/api/v1/users", headers=auth)
        assert r.status_code == 200, r.text
        names = {u["username"] for u in r.json()}
        assert names == {"lead", "member"}
        _assert_code(
            await client.get(f"/api/v1/users/{system_user.id}", headers=auth), 404, "not_found"
        )
    # A real user's detail still works.
    r = await client.get(f"/api/v1/users/{member.id}", headers=member_auth)
    assert r.status_code == 200, r.text


async def test_it_cannot_be_assigned_on_rest(
    client: AsyncClient, system_user, member_auth, lead_auth
):
    # A lead passes the assignment rule, so the assignee check answers (a member is 403 first).
    unknown = await client.post(
        "/api/v1/tickets",
        json={"title": "t", "area": "FRONTEND", "assignees": [999_999]},
        headers=lead_auth,
    )
    r = await client.post(
        "/api/v1/tickets",
        json={"title": "t", "area": "FRONTEND", "assignees": [system_user.id]},
        headers=lead_auth,
    )
    assert r.status_code == unknown.status_code == 400, r.text
    assert str(system_user.id) in r.json()["detail"]

    r = await client.post(
        "/api/v1/tickets", json={"title": "t", "area": "FRONTEND"}, headers=member_auth
    )
    assert r.status_code == 201, r.text
    tid = r.json()["id"]
    # A plain member adding anyone else is refused by the assignment rule first (Phase 8, D-13);
    # a lead, who passes the rule, gets the 400 for the system account.
    r = await client.patch(
        f"/api/v1/tickets/{tid}", json={"assignees": [system_user.id]}, headers=member_auth
    )
    assert r.status_code == 403, r.text
    r = await client.patch(
        f"/api/v1/tickets/{tid}", json={"assignees": [system_user.id]}, headers=lead_auth
    )
    assert r.status_code == 400, r.text
    assert str(system_user.id) in r.json()["detail"]
    r = await client.get(f"/api/v1/tickets/{tid}", headers=member_auth)
    assert r.json()["assignees"] == []


async def test_mcp_never_resolves_it(system_user, alice, bob, as_user, mk_user):
    as_user(alice)
    me = await m.whoami()
    assert {u["username"] for u in me["teammates"]} == {"alice", "bob"}
    for name in ("github", "GitHub"):
        with pytest.raises(m.ToolError) as exc:
            await m.list_tickets(assignee=name)
        assert f"Unknown user '{name}'" in str(exc.value)
        assert "github" not in str(exc.value).split("Valid usernames:")[1]
    # A lead passes the assignment rule (IN-01: a plain member hears `forbidden` first) and then
    # learns the name is unknown.
    as_user(await mk_user("boss", "Boss", role="lead"))
    with pytest.raises(m.ToolError, match="Unknown user 'github'"):
        await m.create_ticket(title="t", area="FRONTEND", assignees=["github"])


async def test_at_github_in_a_comment_notifies_nobody(
    client: AsyncClient, system_user, alice_auth, bob
):
    from src.models import Notification

    r = await client.post(
        "/api/v1/tickets", json={"title": "t", "area": "FRONTEND"}, headers=alice_auth
    )
    tid = r.json()["id"]
    r = await client.post(
        f"/api/v1/tickets/{tid}/comments",
        json={"body_md": "ping @github and @GitHub and @bob"},
        headers=alice_auth,
    )
    assert r.status_code == 201, r.text
    async with SessionLocal() as db:
        to_bot = (
            await db.execute(
                select(func.count())
                .select_from(Notification)
                .where(Notification.user_id == system_user.id)
            )
        ).scalar_one()
        to_bob = (
            await db.execute(
                select(func.count())
                .select_from(Notification)
                .where(Notification.user_id == bob.id, Notification.reason == "mention")
            )
        ).scalar_one()
    assert to_bot == 0
    assert to_bob == 1


async def test_team_status_has_no_github_person(
    client: AsyncClient, system_user, alice, alice_auth, as_user
):
    r = await client.get("/api/v1/team/status", headers=alice_auth)
    assert r.status_code == 200, r.text
    assert [p["username"] for p in r.json()["people"]] == ["alice"]
    as_user(alice)
    assert [p["username"] for p in (await m.team_status())["people"]] == ["alice"]


async def test_report_roster_skips_it(client: AsyncClient, system_user, alice, lead_auth):
    r = await client.get("/api/v1/reports/team", params={"cycle": "current"}, headers=lead_auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["expected"] == 1  # alice only: neither the lead nor GitHub counts
    assert [u["username"] for u in body["missing"]] == ["alice"]

    r = await client.post(
        "/api/v1/reports/team/drafts", json={"cycle": "current"}, headers=lead_auth
    )
    assert r.status_code == 200, r.text
    from src.models import WeeklyReport

    async with SessionLocal() as db:
        owners = (await db.execute(select(WeeklyReport.user_id))).scalars().all()
    assert owners == [alice.id]
