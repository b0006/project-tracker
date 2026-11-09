"""Email and Telegram on accounts (Phase 5.1, AUTH-PL-07, AUTH-PL-05 field rules): the lead sets
them (unverified, no mail, D-02), the field rules and their codes (D-01), the password proof of a
self email change (D-03), link cancellation on an email change (A3), who sees the email (D-04)
and the Telegram `linked` flag (Phase 6, D-24 gate amendment, D-25): a boolean for everyone, the
chat id never."""

from __future__ import annotations

import threading
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, update

from src.core.db import SessionLocal, get_db
from src.main import app
from src.models import AuthLink, OutboundEmail, User
from src.schemas import UserResponse
from src.services import auth_link_service, user_service


async def _db_user(user_id: int) -> User:
    async with SessionLocal() as db:
        return await db.get(User, user_id)


# ── Tracer: the lead adds contacts; only the lead and the owner see the email ──


async def test_tracer_lead_sets_contacts_and_only_owner_and_leads_see_the_email(
    client: AsyncClient, lead_auth, member, member_auth, mk_user, login
):
    r = await client.patch(
        f"/api/v1/users/{member.id}",
        json={"email": " Ivan@Example.com ", "telegram_handle": "@ivan_petrov"},
        headers=lead_auth,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["email"] == "Ivan@Example.com"
    assert body["email_verified"] is False
    assert body["telegram_handle"] == "ivan_petrov"

    stored = await _db_user(member.id)
    assert stored.email == "Ivan@Example.com"
    assert stored.email_verified_at is None
    assert stored.telegram_handle == "ivan_petrov"
    async with SessionLocal() as db:
        outbox = (await db.execute(select(func.count()).select_from(OutboundEmail))).scalar_one()
    assert outbox == 0  # D-02: a lead-set email sends nothing

    # Another member reads the roster: the Telegram handle, but no email.
    other = await mk_user("other", "Other")
    other_auth = await login(client, other.username)
    r = await client.get("/api/v1/users", headers=other_auth)
    assert r.status_code == 200, r.text
    row = next(u for u in r.json() if u["id"] == member.id)
    assert row["email"] is None
    assert row["email_verified"] is None
    assert row["telegram_handle"] == "ivan_petrov"
    r = await client.get(f"/api/v1/users/{member.id}", headers=other_auth)
    assert r.json()["email"] is None
    assert r.json()["telegram_handle"] == "ivan_petrov"

    # The lead sees it on the roster; the member sees their own on /auth/me and the roster.
    r = await client.get("/api/v1/users", headers=lead_auth)
    row = next(u for u in r.json() if u["id"] == member.id)
    assert row["email"] == "Ivan@Example.com" and row["email_verified"] is False
    r = await client.get("/api/v1/auth/me", headers=member_auth)
    assert r.status_code == 200, r.text
    assert r.json()["email"] == "Ivan@Example.com"
    assert r.json()["email_verified"] is False
    r = await client.get(f"/api/v1/users/{member.id}", headers=member_auth)
    assert r.json()["email"] == "Ivan@Example.com"


# ── Field rules (D-01, D-02) ───────────────────────────────────────────────────

_PW = "pw-12345678"


async def _patch(client: AsyncClient, headers: dict, user_id: int, **body):
    return await client.patch(f"/api/v1/users/{user_id}", json=body, headers=headers)


@pytest.mark.parametrize(
    "bad",
    ["not-an-email", "ivan@", "иван@пример.рф", "a" * 309 + "@example.com"],  # last: 321 chars
)
async def test_a_bad_email_is_email_invalid_on_patch_and_create(
    client: AsyncClient, lead_auth, member, bad
):
    r = await _patch(client, lead_auth, member.id, email=bad)
    assert r.status_code == 400, r.text
    assert r.json()["code"] == "email_invalid"
    r = await client.post(
        "/api/v1/users", json={"username": "newbie2", "name": "N", "email": bad}, headers=lead_auth
    )
    assert r.status_code == 400, r.text
    assert r.json()["code"] == "email_invalid"
    assert (await _db_user(member.id)).email is None


def test_the_321_character_case_really_is_321_characters():
    assert len("a" * 309 + "@example.com") == 321


@pytest.mark.parametrize("bad", ["abc", "bad-handle", "a" * 33, "@ab"])
async def test_a_bad_telegram_handle_is_telegram_invalid(
    client: AsyncClient, lead_auth, member, bad
):
    r = await _patch(client, lead_auth, member.id, telegram_handle=bad)
    assert r.status_code == 400, r.text
    assert r.json()["code"] == "telegram_invalid"
    r = await client.post(
        "/api/v1/users",
        json={"username": "newbie2", "name": "N", "telegram_handle": bad},
        headers=lead_auth,
    )
    assert r.status_code == 400, r.text
    assert r.json()["code"] == "telegram_invalid"


async def test_create_stores_contacts_unverified_and_sends_nothing(client: AsyncClient, lead_auth):
    r = await client.post(
        "/api/v1/users",
        json={
            "username": "newbie2",
            "name": "N",
            "email": " New@Example.com",
            "telegram_handle": " @new_user ",
        },
        headers=lead_auth,
    )
    assert r.status_code == 201, r.text
    user = r.json()["user"]
    assert user["email"] == "New@Example.com"
    assert user["email_verified"] is False
    assert user["telegram_handle"] == "new_user"
    assert user["self_registered_at"] is None
    async with SessionLocal() as db:
        assert (await db.execute(select(func.count()).select_from(OutboundEmail))).scalar_one() == 0


async def test_duplicates_are_taken_in_any_case_on_create_and_patch(
    client: AsyncClient, lead_auth, member, mk_user
):
    r = await _patch(
        client, lead_auth, member.id, email="ivan@example.com", telegram_handle="ivan_petrov"
    )
    assert r.status_code == 200, r.text
    other = await mk_user("other", "Other")

    r = await _patch(client, lead_auth, other.id, email="IVAN@example.com")
    assert (r.status_code, r.json()["code"]) == (409, "email_taken")
    r = await _patch(client, lead_auth, other.id, telegram_handle="IVAN_PETROV")
    assert (r.status_code, r.json()["code"]) == (409, "telegram_taken")
    r = await client.post(
        "/api/v1/users",
        json={"username": "newbie2", "name": "N", "email": "Ivan@Example.COM"},
        headers=lead_auth,
    )
    assert (r.status_code, r.json()["code"]) == (409, "email_taken")
    r = await client.post(
        "/api/v1/users",
        json={"username": "newbie2", "name": "N", "telegram_handle": "@Ivan_Petrov"},
        headers=lead_auth,
    )
    assert (r.status_code, r.json()["code"]) == (409, "telegram_taken")

    # The owner re-saving their own values (any case) is not a conflict.
    r = await _patch(
        client, lead_auth, member.id, email="Ivan@Example.com", telegram_handle="Ivan_Petrov"
    )
    assert r.status_code == 200, r.text


async def test_an_email_equal_to_a_legacy_username_is_taken(
    client: AsyncClient, lead_auth, member, member_auth, mk_user, login
):
    # WR-07: login looks an identifier with `@` up by email first, so this email would shadow
    # the legacy user's password sign-in.
    legacy = await mk_user("ivan@old.example", "Ivan")
    r = await _patch(client, lead_auth, member.id, email="IVAN@old.example")
    assert (r.status_code, r.json()["code"]) == (409, "email_taken")
    r = await _patch(client, member_auth, member.id, email="ivan@OLD.example", current_password=_PW)
    assert (r.status_code, r.json()["code"]) == (409, "email_taken")
    r = await client.post(
        "/api/v1/users",
        json={"username": "newbie3", "name": "N", "email": "Ivan@Old.Example"},
        headers=lead_auth,
    )
    assert (r.status_code, r.json()["code"]) == (409, "email_taken")
    assert (await _db_user(member.id)).email is None
    # The legacy user may still take their own username as their email.
    r = await _patch(client, lead_auth, legacy.id, email="ivan@old.example")
    assert r.status_code == 200, r.text
    await login(client, "ivan@old.example")


async def test_the_system_users_contacts_count_as_taken(client: AsyncClient, lead_auth, member):
    async with SessionLocal() as db:
        system = await user_service.github_system_user(db)
        system.email = "bot@example.com"
        system.telegram_handle = "github_bot"
        await db.commit()
    r = await _patch(client, lead_auth, member.id, email="BOT@example.com")
    assert (r.status_code, r.json()["code"]) == (409, "email_taken")
    r = await _patch(client, lead_auth, member.id, telegram_handle="GitHub_Bot")
    assert (r.status_code, r.json()["code"]) == (409, "telegram_taken")


@pytest.mark.parametrize("empty", ["", None, "   "])
async def test_empty_or_null_clears_both_fields(client: AsyncClient, lead_auth, member, empty):
    r = await _patch(
        client, lead_auth, member.id, email="ivan@example.com", telegram_handle="ivan_petrov"
    )
    assert r.status_code == 200, r.text
    await _mark_verified(member.id)
    r = await _patch(client, lead_auth, member.id, email=empty, telegram_handle=empty)
    assert r.status_code == 200, r.text
    assert r.json()["email"] is None
    assert r.json()["telegram_handle"] is None
    stored = await _db_user(member.id)
    assert (stored.email, stored.email_verified_at, stored.telegram_handle) == (None, None, None)


async def test_a_unique_race_maps_to_the_contact_codes():
    from sqlalchemy.exc import IntegrityError

    def exc(msg: str) -> IntegrityError:
        return IntegrityError("stmt", {}, Exception(msg))

    email = user_service._conflict_from(
        exc("UNIQUE constraint failed: index 'uq_users_email_lower'")
    )
    telegram = user_service._conflict_from(
        exc("UNIQUE constraint failed: index 'uq_users_telegram_lower'")
    )
    assert (email.code, telegram.code) == ("email_taken", "telegram_taken")


# ── Who may edit (existing rule, T-05.1-15) ────────────────────────────────────


@pytest.mark.parametrize("field", ["email", "telegram_handle"])
async def test_a_member_cannot_edit_anothers_contacts(
    client: AsyncClient, member, member_auth, mk_user, field
):
    other = await mk_user("other", "Other")
    value = "x@example.com" if field == "email" else "some_handle"
    for target in (other.id, 999_999):  # forbidden before any lookup
        r = await _patch(client, member_auth, target, **{field: value})
        assert (r.status_code, r.json()["code"]) == (403, "forbidden")
    assert getattr(await _db_user(other.id), field) is None


async def test_a_member_changes_their_own_telegram_without_a_password(
    client: AsyncClient, member, member_auth
):
    r = await _patch(client, member_auth, member.id, telegram_handle="@my_handle")
    assert r.status_code == 200, r.text
    assert r.json()["telegram_handle"] == "my_handle"


# ── A self email change needs the current password (D-03, T-05.1-13) ──────────


async def test_the_service_itself_refuses_a_self_email_change_without_a_proof(member):
    """WR-06: the D-03 proof is the service's rule, so a future MCP tool, CLI command or second
    route that calls `update_profile` cannot skip it."""
    async with SessionLocal() as db:
        actor = await db.get(User, member.id)
        with pytest.raises(user_service.BadRequestError) as exc:
            await user_service.update_profile(
                db, actor=actor, user_id=member.id, changes={"email": "me@example.com"}
            )
        assert exc.value.code == "invalid_current_password"

        proof = await user_service.check_email_change_proof(
            actor=actor,
            user_id=member.id,
            changes={"email": "me@example.com", "current_password": _PW},
            link_window_open=False,
        )
        assert proof is not None
        # A proof for one address does not cover another.
        with pytest.raises(user_service.BadRequestError):
            await user_service.update_profile(
                db,
                actor=actor,
                user_id=member.id,
                changes={"email": "other@example.com"},
                email_proof=proof,
            )
        await db.rollback()
    assert (await _db_user(member.id)).email is None

    with pytest.raises(TypeError):
        user_service.EmailChangeProof(user_id=member.id, email="x@example.com", token_version=0)

    async with SessionLocal() as db:
        actor = await db.get(User, member.id)
        await user_service.update_profile(
            db,
            actor=actor,
            user_id=member.id,
            changes={"email": "Me@Example.com"},
            email_proof=proof,
        )
        await db.commit()
    assert (await _db_user(member.id)).email == "Me@Example.com"


@pytest.mark.parametrize("proof", [{}, {"current_password": "wrong-password-1"}])
async def test_a_self_email_change_without_the_right_password_is_refused(
    client: AsyncClient, member, member_auth, proof
):
    r = await _patch(client, member_auth, member.id, email="me@example.com", **proof)
    assert r.status_code == 400, r.text
    assert r.json()["code"] == "invalid_current_password"
    assert (await _db_user(member.id)).email is None


async def test_a_self_email_change_with_the_password_is_stored_unverified_off_the_lock(
    client: AsyncClient, member, member_auth, captured_session, monkeypatch
):
    calls: list = []
    real = user_service.verify_password

    def recording(*args):
        db = captured_session.get("db")
        calls.append(
            {
                "on_loop": threading.current_thread() is threading.main_thread(),
                "in_txn": db.in_transaction() if db is not None else None,
            }
        )
        return real(*args)

    monkeypatch.setattr(user_service, "verify_password", recording)
    r = await _patch(client, member_auth, member.id, email="Me@Example.com", current_password=_PW)
    assert r.status_code == 200, r.text
    assert r.json()["email"] == "Me@Example.com"
    assert r.json()["email_verified"] is False
    assert calls == [{"on_loop": False, "in_txn": False}]  # WR-32
    stored = await _db_user(member.id)
    assert (stored.email, stored.email_verified_at) == ("Me@Example.com", None)


@pytest.mark.parametrize(
    ("change", "code"),
    [({"token_version": 99}, "session_revoked"), ({"is_active": False}, "account_deactivated")],
)
async def test_a_reset_or_deactivation_during_the_proof_writes_nothing(
    client: AsyncClient, member, member_auth, monkeypatch, change, code
):
    # IN-03: the proof runs outside any transaction; a lead's reset or deactivation that lands
    # meanwhile ends the session, and the stale identity-map row must not carry the change in.
    real = user_service.check_email_change_proof

    async def proof_then_lockdown(**kwargs):
        proof = await real(**kwargs)
        async with SessionLocal() as db:
            await db.execute(update(User).where(User.id == member.id).values(**change))
            await db.commit()
        return proof

    monkeypatch.setattr(user_service, "check_email_change_proof", proof_then_lockdown)
    r = await _patch(client, member_auth, member.id, email="me@example.com", current_password=_PW)
    assert r.status_code == 401, r.text
    assert r.json()["code"] == code
    assert (await _db_user(member.id)).email is None


async def test_self_email_changes_share_the_hourly_confirmation_cap(
    client: AsyncClient, member, member_auth
):
    # WR-01: every real self change mails the new address; switching back and forth must not
    # mail third-party inboxes without end or drain the daily send budget.
    for i in range(3):
        r = await _patch(
            client, member_auth, member.id, email=f"me{i}@example.com", current_password=_PW
        )
        assert r.status_code == 200, r.text
    async with SessionLocal() as db:
        queued = (await db.execute(select(func.count()).select_from(OutboundEmail))).scalar_one()
    assert queued == 3

    r = await _patch(client, member_auth, member.id, email="me9@example.com", current_password=_PW)
    assert r.status_code == 429, r.text
    assert r.json()["code"] == "rate_limited"
    assert (await _db_user(member.id)).email == "me2@example.com"  # nothing saved
    async with SessionLocal() as db:
        assert (await db.execute(select(func.count()).select_from(OutboundEmail))).scalar_one() == 3
    # A case-only change sends no mail, so it is never capped; neither is a lead's change.
    r = await _patch(client, member_auth, member.id, email="ME2@example.com")
    assert r.status_code == 200, r.text


async def test_self_email_changes_share_the_daily_confirmation_cap(
    client: AsyncClient, lead_auth, member, member_auth
):
    # WR-01 (round 2): the hourly cap alone allows 72 confirmation mails a day. Six links issued
    # 2-20 hours ago (resends or earlier changes) use up VERIFY_EMAIL_DAILY_CAP, so the next
    # self change is 429 even though the last hour is clear.
    assert (await _patch(client, lead_auth, member.id, email="me@example.com")).status_code == 200
    now = datetime.now(UTC)
    async with SessionLocal() as db:
        user = await db.get(User, member.id)
        for hours in (20, 16, 12, 8, 4, 2):
            await auth_link_service.issue_verify_link(
                db, user=user, now=now - timedelta(hours=hours)
            )
        await db.commit()
    r = await _patch(client, member_auth, member.id, email="new@example.com", current_password=_PW)
    assert r.status_code == 429, r.text
    assert r.json()["code"] == "rate_limited"
    assert (await _db_user(member.id)).email == "me@example.com"  # nothing saved
    async with SessionLocal() as db:
        assert (await db.execute(select(func.count()).select_from(OutboundEmail))).scalar_one() == 6

    # Once the oldest link is more than a day old, one change goes through again.
    async with SessionLocal() as db:
        await db.execute(
            update(AuthLink)
            .where(AuthLink.user_id == member.id, AuthLink.purpose == "verify_email")
            .where(AuthLink.created_at < now - timedelta(hours=19))
            .values(created_at=now - timedelta(hours=25))
        )
        await db.commit()
    r = await _patch(client, member_auth, member.id, email="new@example.com", current_password=_PW)
    assert r.status_code == 200, r.text


async def test_patch_users_has_a_per_client_limit(
    client: AsyncClient, member, member_auth, monkeypatch
):
    from src.api.v1.auth import limiter
    from src.core.config import settings

    monkeypatch.setattr(settings, "PROFILE_PATCH_RATE_LIMIT", "2/minute")
    limiter.reset()
    try:
        for _ in range(2):
            assert (await _patch(client, member_auth, member.id, name="M")).status_code == 200
        r = await _patch(client, member_auth, member.id, name="M")
        assert r.status_code == 429, r.text
        assert r.json()["code"] == "rate_limited"
    finally:
        limiter.reset()


async def test_a_self_case_only_email_change_needs_no_password(
    client: AsyncClient, lead_auth, member, member_auth
):
    assert (await _patch(client, lead_auth, member.id, email="me@example.com")).status_code == 200
    r = await _patch(client, member_auth, member.id, email="ME@example.com")
    assert r.status_code == 200, r.text
    assert r.json()["email"] == "ME@example.com"


async def test_a_lead_needs_the_password_for_their_own_email_but_not_for_anothers(
    client: AsyncClient, lead, lead_auth, member
):
    r = await _patch(client, lead_auth, lead.id, email="lead@example.com")
    assert r.status_code == 400, r.text
    assert r.json()["code"] == "invalid_current_password"
    r = await _patch(client, lead_auth, lead.id, email="lead@example.com", current_password=_PW)
    assert r.status_code == 200, r.text
    assert r.json()["email"] == "lead@example.com"
    r = await _patch(client, lead_auth, member.id, email="member@example.com")
    assert r.status_code == 200, r.text


# ── Verification state and link cancellation (A3) ─────────────────────────────


async def test_a_case_only_change_keeps_verified_and_a_real_change_clears_it(
    client: AsyncClient, lead_auth, member
):
    assert (await _patch(client, lead_auth, member.id, email="Ivan@Example.com")).status_code == 200
    await _mark_verified(member.id)
    r = await _patch(client, lead_auth, member.id, email="ivan@example.com")
    assert r.status_code == 200, r.text
    assert (r.json()["email"], r.json()["email_verified"]) == ("ivan@example.com", True)
    assert (await _db_user(member.id)).email_verified_at is not None
    r = await _patch(client, lead_auth, member.id, email="ivan.petrov@example.com")
    assert r.json()["email_verified"] is False
    assert (await _db_user(member.id)).email_verified_at is None


async def test_a_real_email_change_cancels_unused_login_and_verify_links_only(
    client: AsyncClient, lead_auth, member
):
    assert (await _patch(client, lead_auth, member.id, email="old@example.com")).status_code == 200
    now = datetime.now(UTC)
    async with SessionLocal() as db:
        for purpose in ("login", "verify_email", "lead_login"):
            db.add(
                AuthLink(
                    user_id=member.id,
                    purpose=purpose,
                    token_hash=purpose.ljust(64, "0"),
                    email="old@example.com",
                    expires_at=now + timedelta(hours=1),
                )
            )
        # Already spent: stays as it was.
        db.add(
            AuthLink(
                user_id=member.id,
                purpose="login",
                token_hash="used".ljust(64, "0"),
                expires_at=now + timedelta(hours=1),
                used_at=now,
            )
        )
        await db.commit()

    # A case-only change cancels nothing.
    assert (await _patch(client, lead_auth, member.id, email="OLD@example.com")).status_code == 200
    assert await _superseded(member.id) == {}

    assert (await _patch(client, lead_auth, member.id, email="new@example.com")).status_code == 200
    assert await _superseded(member.id) == {"login": 1, "verify_email": 1}


async def test_cancel_links_returns_the_count(member):
    now = datetime.now(UTC)
    async with SessionLocal() as db:
        for n in range(2):
            db.add(
                AuthLink(
                    user_id=member.id,
                    purpose="login",
                    token_hash=f"t{n}".ljust(64, "0"),
                    expires_at=now + timedelta(hours=1),
                )
            )
        await db.flush()
        count = await auth_link_service.cancel_links(
            db, user_id=member.id, purposes=("login",), now=now
        )
        again = await auth_link_service.cancel_links(
            db, user_id=member.id, purposes=("login",), now=now
        )
        await db.commit()
    assert (count, again) == (2, 0)


# ── Telegram linked (Phase 6, D-24 gate amendment, D-25) ───────────────────────

CHAT_ID = 918273645


async def _link_telegram(user_id: int, chat_id: int = CHAT_ID) -> None:
    async with SessionLocal() as db:
        user = await db.get(User, user_id)
        user.telegram_chat_id = chat_id
        user.telegram_username = "tg_linked_name"
        user.telegram_linked_at = datetime.now(UTC)
        await db.commit()


def _assert_no_chat_id(text: str) -> None:
    assert "telegram_chat_id" not in text
    assert str(CHAT_ID) not in text


async def test_users_and_me_carry_telegram_linked_and_never_the_chat_id(
    client: AsyncClient, lead, lead_auth, member, member_auth, mk_user, login
):
    await _link_telegram(member.id)
    other = await mk_user("other_tg", "Other")
    other_auth = await login(client, other.username)

    for auth in (lead_auth, member_auth, other_auth):
        r = await client.get("/api/v1/users", headers=auth)
        assert r.status_code == 200, r.text
        rows = {u["id"]: u for u in r.json()}
        assert rows[member.id]["telegram_linked"] is True
        assert rows[lead.id]["telegram_linked"] is False
        assert rows[other.id]["telegram_linked"] is False
        _assert_no_chat_id(r.text)

        r = await client.get(f"/api/v1/users/{member.id}", headers=auth)
        assert r.status_code == 200, r.text
        assert r.json()["telegram_linked"] is True
        _assert_no_chat_id(r.text)

    r = await client.get("/api/v1/auth/me", headers=member_auth)
    assert r.status_code == 200, r.text
    assert r.json()["telegram_linked"] is True
    _assert_no_chat_id(r.text)
    r = await client.get("/api/v1/auth/me", headers=other_auth)
    assert r.json()["telegram_linked"] is False


async def test_a_patched_user_keeps_telegram_linked_without_the_chat_id(
    client: AsyncClient, lead_auth, member
):
    # PATCH builds its response from an already-shown UserResponse (the dict path).
    await _link_telegram(member.id)
    r = await _patch(client, lead_auth, member.id, name="Renamed")
    assert r.status_code == 200, r.text
    assert r.json()["telegram_linked"] is True
    _assert_no_chat_id(r.text)


async def test_the_orm_path_never_copies_the_chat_id(member):
    await _link_telegram(member.id)
    stored = await _db_user(member.id)
    out = UserResponse.model_validate(stored)
    assert out.telegram_linked is True
    assert "telegram_chat_id" not in out.model_dump()
    assert CHAT_ID not in out.model_dump().values()


def test_the_dict_path_derives_telegram_linked_and_drops_the_chat_id():
    base = {
        "id": 7,
        "username": "dict_user",
        "name": "Dict",
        "is_active": True,
        "role": "member",
        "must_change_password": False,
    }
    linked = UserResponse.model_validate({**base, "telegram_chat_id": CHAT_ID})
    assert linked.telegram_linked is True
    assert "telegram_chat_id" not in linked.model_dump()
    unlinked = UserResponse.model_validate({**base, "telegram_chat_id": None})
    assert unlinked.telegram_linked is False
    # An already-shown response (no raw id keys) passes through as it is.
    shown = UserResponse.model_validate({**base, "telegram_linked": True})
    assert shown.telegram_linked is True
    # Both raw ids together still derive both flags.
    both = UserResponse.model_validate({**base, "github_user_id": 5, "telegram_chat_id": CHAT_ID})
    assert (both.github_linked, both.telegram_linked) == (True, True)


def test_the_contract_has_no_chat_id():
    from pathlib import Path

    spec = Path(__file__).resolve().parents[2] / "openapi.json"
    text = spec.read_text()
    assert "telegram_chat_id" not in text
    assert '"telegram_linked"' in text


# ── MCP stays unchanged (D-04) ─────────────────────────────────────────────────


def test_mcp_serializers_expose_no_contact_fields():
    from pathlib import Path

    from src.mcp_server import serializers

    text = Path(serializers.__file__).read_text()
    assert "email" not in text and "telegram" not in text


# ── helpers ────────────────────────────────────────────────────────────────────


async def _mark_verified(user_id: int) -> None:
    async with SessionLocal() as db:
        user = await db.get(User, user_id)
        user.email_verified_at = datetime.now(UTC)
        await db.commit()


async def _superseded(user_id: int) -> dict[str, int]:
    async with SessionLocal() as db:
        rows = (
            await db.execute(
                select(AuthLink.purpose, func.count())
                .where(AuthLink.user_id == user_id, AuthLink.superseded_at.is_not(None))
                .group_by(AuthLink.purpose)
            )
        ).all()
    return dict(rows)


@pytest.fixture
def captured_session():
    """Override get_db and expose the request's session (the test_argon2_offload pattern)."""
    box: dict = {}

    async def _get_db():
        async with SessionLocal() as db:
            box["db"] = db
            yield db

    app.dependency_overrides[get_db] = _get_db
    try:
        yield box
    finally:
        app.dependency_overrides.pop(get_db, None)
