"""Account lifecycle (ACCT-01, ACCT-02, SEC-01): lead-only create with a one-time temporary
password, the forced change, self password change and its policy codes."""

from __future__ import annotations

import logging

import pytest
from httpx import AsyncClient
from sqlalchemy import func, inspect, select, update

from src import mcp_server as m
from src.core.config import settings
from src.core.db import SessionLocal
from src.core.security import TEMP_PASSWORD_ALPHABET, verify_password
from src.models import ActivityEvent, User
from src.services import user_service

from .conftest import PENDING_PW

NEW_PW = "my-own-password-42"


def _bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _db_user(username: str) -> User:
    async with SessionLocal() as db:
        return (await db.execute(select(User).where(User.username == username))).scalar_one()


async def _create(client: AsyncClient, headers: dict, username: str = "teammate", **extra):
    return await client.post(
        "/api/v1/users", json={"username": username, "name": "Team Mate", **extra}, headers=headers
    )


# ── Tracer: lead creates → forced change (REST + MCP) → normal work ──────────


async def test_tracer_create_forced_change_then_work(
    client: AsyncClient, lead_auth, monkeypatch, caplog
):
    caplog.set_level(logging.DEBUG)

    # 1. The lead creates the account and sees the temporary password once.
    r = await _create(client, lead_auth)
    assert r.status_code == 201, r.text
    body = r.json()
    temp = body["temporary_password"]
    assert len(temp) == 16
    assert set(temp) <= set(TEMP_PASSWORD_ALPHABET)
    assert not set(temp) & set("0O1lI")
    assert body["user"]["username"] == "teammate"
    assert body["user"]["role"] == "member"
    assert body["user"]["must_change_password"] is True

    stored = await _db_user("teammate")
    assert stored.password_hash != temp
    assert stored.password_hash.startswith("$argon2")
    assert verify_password(temp, stored.password_hash)

    # 2. The teammate signs in with it; the flag is visible to the client.
    r = await client.post("/api/v1/auth/login", json={"username": "teammate", "password": temp})
    assert r.status_code == 200, r.text
    assert r.json()["user"]["must_change_password"] is True
    pending = _bearer(r.json()["access_token"])

    # 3. Nothing else works over REST.
    r = await client.get("/api/v1/tickets", headers=pending)
    assert r.status_code == 403
    assert r.json()["code"] == "password_change_required"

    # 4. Nothing works over MCP either.
    monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: stored.id)
    with pytest.raises(m.ToolError, match="Password change required"):
        await m.whoami()

    # 5. The teammate sets their own password and gets a fresh session.
    r = await client.post(
        "/api/v1/auth/change-password",
        json={"current_password": temp, "new_password": NEW_PW},
        headers=pending,
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["access_token"]
    assert data["user"]["must_change_password"] is False
    assert settings.REFRESH_TOKEN_COOKIE_NAME in r.cookies  # rotated refresh cookie
    fresh = _bearer(data["access_token"])

    # 6. Normal work.
    r = await client.get("/api/v1/tickets", headers=fresh)
    assert r.status_code == 200, r.text
    r = await m.whoami()
    assert r["me"]["username"] == "teammate"

    # 7. /me shows the flag cleared; the token version moved on.
    r = await client.get("/api/v1/auth/me", headers=fresh)
    assert r.status_code == 200
    assert r.json()["must_change_password"] is False
    after = await _db_user("teammate")
    assert after.token_version == stored.token_version + 1
    assert verify_password(NEW_PW, after.password_hash)

    # The temporary password never reaches a log line or an activity event.
    assert temp not in caplog.text
    async with SessionLocal() as db:
        payloads = (await db.execute(select(ActivityEvent.payload_json))).scalars().all()
    assert all(temp not in str(p) for p in payloads)


async def test_member_cannot_create_accounts(client: AsyncClient, member_auth):
    r = await _create(client, member_auth)
    assert r.status_code == 403
    assert r.json() == {"detail": "Only a lead can do that.", "code": "forbidden"}
    async with SessionLocal() as db:
        found = await user_service.get_user_by_username_ci(db, "teammate")
    assert found is None


async def test_create_as_lead_role(client: AsyncClient, lead_auth):
    r = await _create(client, lead_auth, username="second.lead", role="lead")
    assert r.status_code == 201, r.text
    assert r.json()["user"]["role"] == "lead"


async def test_create_rejects_bad_role_and_username(client: AsyncClient, lead_auth):
    r = await _create(client, lead_auth, role="admin")
    assert r.status_code == 422
    for bad in ("a", "has space", "x" * 33, "кириллица"):
        r = await _create(client, lead_auth, username=bad)
        assert r.status_code == 400, bad
        assert r.json()["code"] == "username_invalid"


async def test_duplicate_username_any_case_is_409_and_keeps_first(client: AsyncClient, lead_auth):
    r = await _create(client, lead_auth)
    assert r.status_code == 201
    before = (await _db_user("teammate")).password_hash

    r = await _create(client, lead_auth, username="Teammate")
    assert r.status_code == 409
    assert r.json()["code"] == "username_taken"
    assert (await _db_user("teammate")).password_hash == before


async def test_create_race_integrity_error_is_409(client: AsyncClient, lead_auth, monkeypatch):
    r = await _create(client, lead_auth)
    assert r.status_code == 201
    before = (await _db_user("teammate")).password_hash

    async def _miss(*_a, **_kw):
        return None  # the pre-check lost the race; the unique index must catch it

    monkeypatch.setattr(user_service, "get_user_by_username_ci", _miss)
    r = await _create(client, lead_auth, username="TEAMMATE")
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "username_taken"
    assert (await _db_user("teammate")).password_hash == before


# ── WR-13: a lost race undoes only the service's own write ───────────────────


async def _race_lookup_miss(monkeypatch):
    async def _miss(*_a, **_kw):
        return None

    monkeypatch.setattr(user_service, "get_user_by_username_ci", _miss)


async def test_create_race_keeps_the_callers_transaction(lead, alice, monkeypatch):
    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        other = await db.get(User, alice.id)
        other.name = "Alice (edited in the same transaction)"
        await db.flush()
        await _race_lookup_miss(monkeypatch)

        with pytest.raises(user_service.ConflictError):
            await user_service.create_user(db, actor=actor, username="ALICE", name="Twin")

        assert db.in_transaction()  # the adapter's transaction was not ended
        assert "name" in inspect(actor).dict  # not expired: no lazy-load IO later
        assert actor.role == "lead"
        await db.commit()

    assert (await _db_user("alice")).name == "Alice (edited in the same transaction)"
    async with SessionLocal() as db:
        assert (await db.execute(select(func.count()).select_from(User))).scalar_one() == 2


async def test_rename_race_keeps_the_callers_transaction(lead, alice, bob, monkeypatch):
    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        other = await db.get(User, bob.id)
        other.avatar_color = "#faad14"
        await db.flush()
        await _race_lookup_miss(monkeypatch)

        with pytest.raises(user_service.ConflictError):
            await user_service.update_profile(
                db, actor=actor, user_id=bob.id, changes={"username": "ALICE"}
            )

        assert db.in_transaction()
        assert "name" in inspect(actor).dict
        await db.commit()

    assert (await _db_user("bob")).avatar_color == "#faad14"
    assert (await _db_user("bob")).username == "bob"


# ── Self password change ─────────────────────────────────────────────────────


async def _change(client: AsyncClient, headers: dict, current: str, new: str):
    return await client.post(
        "/api/v1/auth/change-password",
        json={"current_password": current, "new_password": new},
        headers=headers,
    )


async def test_wrong_current_password_is_400_not_401(client: AsyncClient, pending_auth):
    r = await _change(client, pending_auth, "not-the-password", NEW_PW)
    assert r.status_code == 400
    assert r.json() == {"detail": "That password is incorrect.", "code": "invalid_current_password"}
    assert (await _db_user("newbie")).must_change_password is True


@pytest.mark.parametrize(
    ("new_password", "code"),
    [
        ("short-pw", "password_too_short"),
        (PENDING_PW, "password_reused"),
    ],
)
async def test_policy_codes(client: AsyncClient, pending_auth, new_password, code):
    r = await _change(client, pending_auth, PENDING_PW, new_password)
    assert r.status_code == 400
    assert r.json()["code"] == code
    assert (await _db_user("newbie")).must_change_password is True


async def test_password_matching_username_any_case(client: AsyncClient, mk_user, login):
    await mk_user("longusername", "Long", "pw-12345678")
    headers = await login(client, "longusername")
    r = await _change(client, headers, "pw-12345678", "LongUserName")
    assert r.status_code == 400
    assert r.json()["code"] == "password_matches_username"


async def test_member_can_change_own_password(client: AsyncClient, member, member_auth):
    r = await _change(client, member_auth, "pw-12345678", NEW_PW)
    assert r.status_code == 200, r.text
    r = await client.post("/api/v1/auth/login", json={"username": "member", "password": NEW_PW})
    assert r.status_code == 200


async def test_error_envelope_on_401(client: AsyncClient):
    r = await client.get("/api/v1/auth/me")
    assert r.status_code == 401
    assert r.json()["code"] == "not_authenticated"
    assert r.headers["www-authenticate"] == "Bearer"
    r = await client.get("/api/v1/auth/me", headers=_bearer("garbage"))
    assert r.json()["code"] == "invalid_token"
    r = await client.post("/api/v1/auth/login", json={"username": "ghost", "password": "x"})
    assert r.status_code == 401
    assert r.json()["code"] == "invalid_credentials"


# ── Profile edits: self or lead, never a password (SEC-01, T-01-10) ──────────


async def test_member_cannot_patch_another_user(client: AsyncClient, member_auth, alice):
    r = await client.patch(f"/api/v1/users/{alice.id}", json={"name": "Owned"}, headers=member_auth)
    assert r.status_code == 403
    assert r.json()["code"] == "forbidden"
    assert (await _db_user("alice")).name == "Alice"


async def test_lead_can_patch_another_user(client: AsyncClient, lead_auth, alice):
    r = await client.patch(f"/api/v1/users/{alice.id}", json={"name": "Alicia"}, headers=lead_auth)
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "Alicia"


@pytest.mark.parametrize(
    "body",
    [{"password": "x"}, {"password": "a-long-enough-pw"}, {"is_active": False}, {"role": "lead"}],
)
async def test_patch_rejects_non_profile_fields(client: AsyncClient, member, member_auth, body):
    before = await _db_user("member")
    r = await client.patch(f"/api/v1/users/{member.id}", json=body, headers=member_auth)
    assert r.status_code == 422
    after = await _db_user("member")
    assert after.password_hash == before.password_hash
    assert after.is_active is True and after.role == "member"


async def test_self_rename_to_case_variant(client: AsyncClient, member, member_auth):
    r = await client.patch(
        f"/api/v1/users/{member.id}", json={"username": "Member"}, headers=member_auth
    )
    assert r.status_code == 200, r.text
    assert r.json()["username"] == "Member"


async def test_rename_to_other_users_name_any_case_is_409(
    client: AsyncClient, member, member_auth, alice
):
    r = await client.patch(
        f"/api/v1/users/{member.id}", json={"username": "ALICE"}, headers=member_auth
    )
    assert r.status_code == 409
    assert r.json()["code"] == "username_taken"


async def test_rename_validates_new_username(client: AsyncClient, member, member_auth):
    r = await client.patch(
        f"/api/v1/users/{member.id}", json={"username": "has space"}, headers=member_auth
    )
    assert r.status_code == 400
    assert r.json()["code"] == "username_invalid"


async def test_legacy_username_can_still_edit_display_name(client: AsyncClient, mk_user, login):
    user = await mk_user("legacy", "Legacy")
    headers = await login(client, "legacy")
    async with SessionLocal() as db:
        await db.execute(update(User).where(User.id == user.id).values(username="john doe"))
        await db.commit()
    # The old JWT still names the same user id; the legacy username is sent back unchanged.
    r = await client.patch(
        f"/api/v1/users/{user.id}",
        json={"username": "john doe", "name": "John Doe"},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    assert r.json()["username"] == "john doe"
    assert r.json()["name"] == "John Doe"


async def test_patch_missing_user_is_404(client: AsyncClient, lead_auth):
    r = await client.patch("/api/v1/users/99999", json={"name": "X"}, headers=lead_auth)
    assert r.status_code == 404
    assert r.json()["code"] == "not_found"


async def test_list_order_active_then_name_then_id(client: AsyncClient, mk_user, member_auth):
    first = await mk_user("twin.a", "Twin")
    second = await mk_user("twin.b", "Twin")
    gone = await mk_user("aaron", "Aaron")
    async with SessionLocal() as db:
        await db.execute(update(User).where(User.id == gone.id).values(is_active=False))
        await db.commit()
    r = await client.get("/api/v1/users", headers=member_auth)
    assert r.status_code == 200
    ids = [u["id"] for u in r.json()]
    assert ids[-1] == gone.id  # inactive last even though "Aaron" sorts first
    assert ids.index(first.id) < ids.index(second.id)
    names = [u["name"] for u in r.json() if u["is_active"]]
    assert names == sorted(names)
