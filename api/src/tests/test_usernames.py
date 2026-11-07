"""Case-insensitive usernames everywhere (SEC-06, D-19) and login that does not reveal whether an
account exists (CONCERNS "login timing")."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from src import mcp_server as m
from src.core.db import SessionLocal
from src.services import auth_service, user_service

_PW = "pw-12345678"


def _assert_code(r, status: int, code: str) -> None:
    assert r.status_code == status, r.text
    assert r.json()["code"] == code, r.text


async def _login(client: AsyncClient, username: str, password: str = _PW):
    return await client.post(
        "/api/v1/auth/login", json={"username": username, "password": password}
    )


# ── Login ────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("typed", ["LEAD", "Lead", " lead ", "\tlead\n"])
async def test_login_any_case_and_trimmed(client: AsyncClient, lead, typed):
    r = await _login(client, typed)
    assert r.status_code == 200, r.text
    assert r.json()["user"]["id"] == lead.id
    assert r.json()["user"]["username"] == "lead"


@pytest.mark.parametrize("typed", ["", "   "])
async def test_empty_login_username_is_422_not_500(client: AsyncClient, lead, typed):
    r = await _login(client, typed)
    assert r.status_code == 422, r.text


async def test_unknown_user_runs_one_argon2_verify(client: AsyncClient, lead, monkeypatch):
    calls: list[str] = []
    real = auth_service.verify_password

    def counting(plain: str, hashed: str) -> bool:
        calls.append(hashed)
        return real(plain, hashed)

    monkeypatch.setattr(auth_service, "verify_password", counting)
    r = await _login(client, "nobody-here")
    _assert_code(r, 401, "invalid_credentials")
    assert len(calls) == 1
    assert calls[0] == auth_service._dummy_hash()
    assert calls[0].startswith("$argon2")

    # A wrong password for a real user also runs exactly one verify, with the same code.
    calls.clear()
    r = await _login(client, "lead", "wrong-password-1")
    _assert_code(r, 401, "invalid_credentials")
    assert len(calls) == 1


async def test_deactivated_user_code_only_after_correct_password(
    client: AsyncClient, lead_auth, member
):
    assert (await client.delete(f"/api/v1/users/{member.id}", headers=lead_auth)).status_code == 204
    _assert_code(await _login(client, "member"), 401, "account_deactivated")
    _assert_code(await _login(client, "MEMBER"), 401, "account_deactivated")
    _assert_code(await _login(client, "member", "wrong-password-1"), 401, "invalid_credentials")


# ── Create and rename ────────────────────────────────────────────────────────


@pytest.mark.parametrize("variant", ["Member", "MEMBER", " member "])
async def test_create_case_variant_is_409(client: AsyncClient, lead_auth, member, variant):
    r = await client.post(
        "/api/v1/users", json={"username": variant, "name": "Twin"}, headers=lead_auth
    )
    _assert_code(r, 409, "username_taken")


@pytest.mark.parametrize("reserved", ["me", "Me", "ME", " me "])
async def test_create_reserved_me_is_409(client: AsyncClient, lead_auth, reserved):
    # WR-04: MCP reads `me` as the caller, so an account named `me` could never be targeted.
    r = await client.post(
        "/api/v1/users", json={"username": reserved, "name": "Me"}, headers=lead_auth
    )
    _assert_code(r, 409, "username_taken")
    assert "reserved" in r.json()["detail"]


async def test_rename_to_reserved_me_is_409(client: AsyncClient, member, member_auth):
    r = await client.patch(
        f"/api/v1/users/{member.id}", json={"username": "mE"}, headers=member_auth
    )
    _assert_code(r, 409, "username_taken")


async def test_names_containing_me_are_fine(client: AsyncClient, lead_auth):
    r = await client.post(
        "/api/v1/users", json={"username": "meow", "name": "M"}, headers=lead_auth
    )
    assert r.status_code == 201, r.text


@pytest.mark.parametrize("blank", ["", "   ", "\t"])
async def test_create_blank_username_is_400(client: AsyncClient, lead_auth, blank):
    r = await client.post(
        "/api/v1/users", json={"username": blank, "name": "Blank"}, headers=lead_auth
    )
    _assert_code(r, 400, "username_invalid")


@pytest.mark.parametrize("blank", ["", "   "])
async def test_rename_blank_username_is_400(client: AsyncClient, member, member_auth, blank):
    r = await client.patch(
        f"/api/v1/users/{member.id}", json={"username": blank}, headers=member_auth
    )
    _assert_code(r, 400, "username_invalid")


async def test_rename_to_case_variant_of_another_user_is_409(
    client: AsyncClient, member, member_auth, alice
):
    r = await client.patch(
        f"/api/v1/users/{member.id}", json={"username": "ALICE"}, headers=member_auth
    )
    _assert_code(r, 409, "username_taken")


async def test_rename_to_case_variant_of_own_name_succeeds(
    client: AsyncClient, member, member_auth
):
    r = await client.patch(
        f"/api/v1/users/{member.id}", json={"username": "Member"}, headers=member_auth
    )
    assert r.status_code == 200, r.text
    assert r.json()["username"] == "Member"
    # And they can still sign in as "member".
    assert (await _login(client, "member")).status_code == 200


# ── WR-03: one folding rule (SQLite lower(), ASCII only) on both sides ─────────


async def test_legacy_non_ascii_username_is_reachable(client: AsyncClient, mk_user):
    # D-19 keeps legacy names as typed; new names are ASCII-only and cannot be created like this.
    legacy = await mk_user("Иван", "Ivan")
    r = await _login(client, " Иван ")
    assert r.status_code == 200, r.text
    assert r.json()["user"]["id"] == legacy.id
    async with SessionLocal() as db:
        assert (await user_service.get_user_by_username_ci(db, "Иван")).id == legacy.id
        # ASCII-only folding: the Cyrillic lowercase spelling is a different name.
        assert await user_service.get_user_by_username_ci(db, "иван") is None


async def test_unicode_lowercasing_never_reaches_an_ascii_account(client: AsyncClient, mk_user):
    kate = await mk_user("kate", "Kate")
    async with SessionLocal() as db:
        # U+212A KELVIN SIGN: Python lowers it to ASCII 'k', SQLite lower() keeps it.
        assert await user_service.get_user_by_username_ci(db, "\u212aate") is None
        assert (await user_service.get_user_by_username_ci(db, "KATE")).id == kate.id
    _assert_code(await _login(client, "\u212aate"), 401, "invalid_credentials")


# ── MCP ──────────────────────────────────────────────────────────────────────


async def test_mcp_assignees_resolve_any_case(lead, member, monkeypatch):
    monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: lead.id)
    out = await m.create_ticket(title="ci lookup", area="BACKEND", assignees=["MEMBER", " Lead "])
    assert sorted(out["assignees"]) == ["lead", "member"]


async def test_mcp_unknown_assignee_lists_valid_names(lead, member, monkeypatch):
    monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: lead.id)
    with pytest.raises(m.ToolError, match="Valid usernames"):
        await m.create_ticket(title="nope", area="BACKEND", assignees=["ghost"])


async def test_mcp_does_not_resolve_deactivated_users(
    client: AsyncClient, lead, lead_auth, member, monkeypatch
):
    assert (await client.delete(f"/api/v1/users/{member.id}", headers=lead_auth)).status_code == 204
    monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: lead.id)
    with pytest.raises(m.ToolError, match="Valid usernames"):
        await m.create_ticket(title="nope", area="BACKEND", assignees=["Member"])
