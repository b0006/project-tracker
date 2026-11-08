"""A teammate's GitHub handle over REST (GH-02, D-19; T-04-38, T-04-39).

The lead sets, changes or clears it on create (`POST /users`) or edit (`PATCH /users/{id}`).
A leading `@` and surrounding spaces are stripped; GitHub's username rule is enforced (422
`github_login_invalid`); a handle another user holds, in any case, is 409 `github_login_taken`.
Changing or clearing the handle clears the bound numeric id. A member can never set one, not
even on their own account. A handle that matches an undismissed unmapped account binds that
account's numeric id at once and removes the row.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from src.core.db import SessionLocal
from src.core.github_keys import GITHUB_LOGIN_RE, normalize_github_login
from src.models import GithubUnmappedAccount, User
from src.services import user_service


async def _db_user(user_id: int) -> User:
    async with SessionLocal() as db:
        return await db.get(User, user_id)


async def _set(user_id: int, **fields) -> None:
    async with SessionLocal() as db:
        u = await db.get(User, user_id)
        for k, v in fields.items():
            setattr(u, k, v)
        await db.commit()


async def _unmapped(github_user_id: int, login: str, *, dismissed: bool = False) -> None:
    async with SessionLocal() as db:
        db.add(
            GithubUnmappedAccount(
                github_user_id=github_user_id,
                login=login,
                sample_ref="feat/UL-1-x",
                dismissed_at=datetime.now(UTC) if dismissed else None,
            )
        )
        await db.commit()


async def _unmapped_ids() -> set[int]:
    async with SessionLocal() as db:
        rows = (await db.execute(select(GithubUnmappedAccount.github_user_id))).scalars().all()
        return set(rows)


def _patch(client: AsyncClient, user_id: int, body: dict, headers: dict):
    return client.patch(f"/api/v1/users/{user_id}", json=body, headers=headers)


# ── The rule (pure) ─────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("@Ivan-Dev ", "Ivan-Dev"),
        ("  ivan-dev", "ivan-dev"),
        ("a", "a"),
        ("a-b-c9", "a-b-c9"),
        ("x" * 39, "x" * 39),
        ("", None),
        ("   ", None),
        ("@", None),
        (None, None),
    ],
)
def test_normalize_github_login_strips_and_accepts(raw, clean):
    assert normalize_github_login(raw) == clean


@pytest.mark.parametrize(
    "raw", ["-a", "a-", "a--b", "a_b", "x" * 40, "@@a", "a b", "ivan.dev", "ы", "a\n"]
)
def test_normalize_github_login_refuses_what_github_refuses(raw):
    with pytest.raises(ValueError):
        normalize_github_login(raw)


def test_the_rule_matches_the_ui_regex():
    assert GITHUB_LOGIN_RE.pattern == r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$"


# ── Set, change, clear (lead) ───────────────────────────────────────────────────────────────


async def test_tracer_lead_sets_a_handle_and_the_list_shows_it(
    client: AsyncClient, lead_auth, alice
):
    r = await _patch(client, alice.id, {"github_login": "@Ivan-Dev "}, lead_auth)
    assert r.status_code == 200, r.text
    assert r.json()["github_login"] == "Ivan-Dev"
    assert r.json()["github_linked"] is False
    assert (await _db_user(alice.id)).github_login == "Ivan-Dev"
    listed = await client.get("/api/v1/users", headers=lead_auth)
    row = next(u for u in listed.json() if u["id"] == alice.id)
    assert row["github_login"] == "Ivan-Dev"
    assert row["github_linked"] is False


@pytest.mark.parametrize("bad", ["-a", "a--b", "x" * 40, "a_b"])
async def test_an_invalid_handle_is_422_and_nothing_changes(
    client: AsyncClient, lead_auth, alice, bad
):
    await _set(alice.id, github_login="alice-gh", github_user_id=11)
    r = await _patch(client, alice.id, {"github_login": bad, "name": "Renamed"}, lead_auth)
    assert r.status_code == 422
    assert r.json()["code"] == "github_login_invalid"
    after = await _db_user(alice.id)
    assert (after.github_login, after.github_user_id, after.name) == ("alice-gh", 11, "Alice")


async def test_a_handle_another_user_holds_in_any_case_is_409(
    client: AsyncClient, lead_auth, alice, bob
):
    await _set(bob.id, github_login="Bob-Dev")
    r = await _patch(client, alice.id, {"github_login": "bob-dev"}, lead_auth)
    assert r.status_code == 409
    assert r.json()["code"] == "github_login_taken"
    assert (await _db_user(alice.id)).github_login is None


async def test_changing_the_handle_clears_the_bound_id(client: AsyncClient, lead_auth, alice):
    await _set(alice.id, github_login="alice-old", github_user_id=101)
    r = await _patch(client, alice.id, {"github_login": "alice-new"}, lead_auth)
    assert r.status_code == 200, r.text
    assert r.json()["github_linked"] is False
    after = await _db_user(alice.id)
    assert (after.github_login, after.github_user_id) == ("alice-new", None)


async def test_a_case_only_change_keeps_the_bound_id(client: AsyncClient, lead_auth, alice):
    """GitHub logins are case-insensitive: `Alice-Gh` is the same account as `alice-gh`."""
    await _set(alice.id, github_login="alice-gh", github_user_id=101)
    r = await _patch(client, alice.id, {"github_login": "Alice-Gh"}, lead_auth)
    assert r.status_code == 200, r.text
    after = await _db_user(alice.id)
    assert (after.github_login, after.github_user_id) == ("Alice-Gh", 101)


async def test_saving_the_same_handle_keeps_the_bound_id(client: AsyncClient, lead_auth, alice):
    await _set(alice.id, github_login="alice-gh", github_user_id=101)
    r = await _patch(client, alice.id, {"github_login": "alice-gh"}, lead_auth)
    assert r.status_code == 200, r.text
    assert r.json()["github_linked"] is True
    assert (await _db_user(alice.id)).github_user_id == 101


@pytest.mark.parametrize("cleared", [None, "", "  ", "@"])
async def test_clearing_the_handle_sets_both_to_null(
    client: AsyncClient, lead_auth, alice, cleared
):
    await _set(alice.id, github_login="alice-gh", github_user_id=101)
    r = await _patch(client, alice.id, {"github_login": cleared}, lead_auth)
    assert r.status_code == 200, r.text
    assert r.json()["github_login"] is None
    assert r.json()["github_linked"] is False
    after = await _db_user(alice.id)
    assert (after.github_login, after.github_user_id) == (None, None)


async def test_a_patch_without_the_field_leaves_the_handle_alone(
    client: AsyncClient, lead_auth, alice
):
    await _set(alice.id, github_login="alice-gh", github_user_id=101)
    r = await _patch(client, alice.id, {"name": "Alicia"}, lead_auth)
    assert r.status_code == 200, r.text
    after = await _db_user(alice.id)
    assert (after.github_login, after.github_user_id, after.name) == ("alice-gh", 101, "Alicia")


async def test_a_lead_sets_their_own_handle(client: AsyncClient, lead, lead_auth):
    r = await _patch(client, lead.id, {"github_login": "lead-gh"}, lead_auth)
    assert r.status_code == 200, r.text
    assert (await _db_user(lead.id)).github_login == "lead-gh"


# ── Members never claim a GitHub identity (T-04-38) ─────────────────────────────────────────


async def test_a_member_cannot_set_their_own_handle(client: AsyncClient, member, member_auth):
    r = await _patch(client, member.id, {"github_login": "member-gh"}, member_auth)
    assert r.status_code == 403
    assert r.json()["code"] == "forbidden"
    assert (await _db_user(member.id)).github_login is None


async def test_a_member_cannot_clear_their_own_handle(client: AsyncClient, member, member_auth):
    await _set(member.id, github_login="member-gh", github_user_id=7)
    r = await _patch(client, member.id, {"github_login": None, "name": "X"}, member_auth)
    assert r.status_code == 403
    after = await _db_user(member.id)
    assert (after.github_login, after.github_user_id, after.name) == ("member-gh", 7, "Member")


async def test_a_member_still_renames_themselves(client: AsyncClient, member, member_auth):
    r = await _patch(client, member.id, {"name": "Renamed"}, member_auth)
    assert r.status_code == 200, r.text
    assert (await _db_user(member.id)).name == "Renamed"


async def test_a_member_setting_a_handle_on_a_missing_user_is_403(
    client: AsyncClient, member_auth
):
    r = await _patch(client, 999_999, {"github_login": "x"}, member_auth)
    assert r.status_code == 403


# ── The built-in GitHub account ─────────────────────────────────────────────────────────────


async def test_the_system_user_is_409(lead):
    async with SessionLocal() as db:
        system = await user_service.github_system_user(db)
        await db.commit()
        actor = await db.get(User, lead.id)
        with pytest.raises(Exception) as exc:
            await user_service.set_github_login(db, actor=actor, target=system, raw="ghost")
    assert getattr(exc.value, "code", None) == "system_user"


async def test_the_system_user_is_409_over_rest(client: AsyncClient, lead_auth):
    async with SessionLocal() as db:
        system = await user_service.github_system_user(db)
        await db.commit()
        system_id = system.id
    r = await _patch(client, system_id, {"github_login": "ghost"}, lead_auth)
    assert r.status_code == 409
    assert r.json()["code"] == "system_user"


# ── Binding a matching unmapped account ─────────────────────────────────────────────────────


async def test_a_matching_unmapped_account_is_bound_and_removed(
    client: AsyncClient, lead_auth, alice
):
    await _unmapped(303, "ivan-dev")
    await _unmapped(404, "someone-else")
    r = await _patch(client, alice.id, {"github_login": "Ivan-Dev"}, lead_auth)
    assert r.status_code == 200, r.text
    assert r.json()["github_linked"] is True
    after = await _db_user(alice.id)
    assert (after.github_login, after.github_user_id) == ("Ivan-Dev", 303)
    assert await _unmapped_ids() == {404}


async def test_a_dismissed_unmapped_account_is_not_bound(client: AsyncClient, lead_auth, alice):
    await _unmapped(303, "ivan-dev", dismissed=True)
    r = await _patch(client, alice.id, {"github_login": "ivan-dev"}, lead_auth)
    assert r.status_code == 200, r.text
    assert (await _db_user(alice.id)).github_user_id is None
    assert await _unmapped_ids() == {303}


async def test_an_unmapped_account_bound_to_another_user_is_left_alone(
    client: AsyncClient, lead_auth, alice, bob
):
    await _set(bob.id, github_login="bob-dev", github_user_id=303)
    await _unmapped(303, "ivan-dev")
    r = await _patch(client, alice.id, {"github_login": "ivan-dev"}, lead_auth)
    assert r.status_code == 200, r.text
    assert (await _db_user(alice.id)).github_user_id is None
    assert (await _db_user(bob.id)).github_user_id == 303
    assert await _unmapped_ids() == {303}


# ── Create ──────────────────────────────────────────────────────────────────────────────────


async def test_create_with_a_handle_stores_it(client: AsyncClient, lead_auth):
    r = await client.post(
        "/api/v1/users",
        json={"username": "ivan", "name": "Ivan", "github_login": " @Ivan-Dev"},
        headers=lead_auth,
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["user"]["github_login"] == "Ivan-Dev"
    assert body["user"]["github_linked"] is False
    assert len(body["temporary_password"]) == 16
    listed = await client.get("/api/v1/users", headers=lead_auth)
    row = next(u for u in listed.json() if u["username"] == "ivan")
    assert (row["github_login"], row["github_linked"]) == ("Ivan-Dev", False)


async def test_create_with_a_matching_unmapped_account_binds_it(client: AsyncClient, lead_auth):
    await _unmapped(303, "ivan-dev")
    r = await client.post(
        "/api/v1/users",
        json={"username": "ivan", "name": "Ivan", "github_login": "ivan-dev"},
        headers=lead_auth,
    )
    assert r.status_code == 201, r.text
    assert r.json()["user"]["github_linked"] is True
    assert await _unmapped_ids() == set()


async def test_create_with_an_invalid_handle_creates_nothing(client: AsyncClient, lead_auth):
    r = await client.post(
        "/api/v1/users",
        json={"username": "ivan", "name": "Ivan", "github_login": "a--b"},
        headers=lead_auth,
    )
    assert r.status_code == 422
    assert r.json()["code"] == "github_login_invalid"
    async with SessionLocal() as db:
        assert (
            await db.execute(select(User).where(User.username == "ivan"))
        ).scalar_one_or_none() is None


async def test_create_with_a_taken_handle_is_409_and_creates_nothing(
    client: AsyncClient, lead_auth, bob
):
    await _set(bob.id, github_login="bob-dev")
    r = await client.post(
        "/api/v1/users",
        json={"username": "ivan", "name": "Ivan", "github_login": "BOB-DEV"},
        headers=lead_auth,
    )
    assert r.status_code == 409
    assert r.json()["code"] == "github_login_taken"
    async with SessionLocal() as db:
        assert (
            await db.execute(select(User).where(User.username == "ivan"))
        ).scalar_one_or_none() is None


async def test_create_without_a_handle_still_works(client: AsyncClient, lead_auth):
    r = await client.post(
        "/api/v1/users", json={"username": "ivan", "name": "Ivan"}, headers=lead_auth
    )
    assert r.status_code == 201, r.text
    assert r.json()["user"]["github_login"] is None
