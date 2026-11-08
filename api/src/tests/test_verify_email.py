"""Email confirmation by link (Phase 5.1, AUTH-PL-05, D-03, D-12, D-20, A3).

A self email change queues one `verify_email` mail to the new address holding
`<PUBLIC_UI_URL>/verify-email#<token>`. `POST /auth/verify-email` is public, spends the 48-hour
link once and never signs anyone in.

The mail backend in tests is `console`: requests only queue outbox rows, and the tests read the
token from those rows before any worker tick. Nothing is sent.
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime, timedelta

import pytest
import time_machine
from httpx import AsyncClient
from sqlalchemy import select, update

from src.api.v1.auth import limiter
from src.core.config import settings
from src.core.db import SessionLocal
from src.models import AuthLink, OutboundEmail, User
from src.services import auth_link_service

VERIFY = "/api/v1/auth/verify-email"
RESEND = "/api/v1/auth/verify-email/resend"
_PW = "pw-12345678"
_TOKEN_RE = re.compile(r"/verify-email#([A-Za-z0-9_-]+)")


@pytest.fixture(autouse=True)
def _fresh_limits(monkeypatch: pytest.MonkeyPatch):
    # slowapi keeps its counters in process memory: start and end clean, and lift the limits so
    # only the tests that lower them on purpose ever see a 429.
    for name in (
        "VERIFY_EMAIL_RATE_LIMIT",
        "LINK_SPEND_RATE_LIMIT",
        "LINK_SPEND_GLOBAL_RATE_LIMIT",
    ):
        monkeypatch.setattr(settings, name, "100000/minute")
    limiter.reset()
    yield
    limiter.reset()


async def _outbox(kind: str = "verify_email") -> list[OutboundEmail]:
    async with SessionLocal() as db:
        return list(
            (
                await db.execute(
                    select(OutboundEmail)
                    .where(OutboundEmail.kind == kind)
                    .order_by(OutboundEmail.id)
                )
            )
            .scalars()
            .all()
        )


def _token(row: OutboundEmail) -> str:
    assert row.body_text is not None
    found = _TOKEN_RE.search(row.body_text)
    assert found, row.body_text
    return found.group(1)


async def _db_user(user_id: int) -> User:
    async with SessionLocal() as db:
        return await db.get(User, user_id)


async def _set(user_id: int, **values) -> None:
    async with SessionLocal() as db:
        await db.execute(update(User).where(User.id == user_id).values(**values))
        await db.commit()


async def _issue(user_id: int) -> str:
    """Issue a confirmation for the user's current address and return the mailed token."""
    async with SessionLocal() as db:
        user = await db.get(User, user_id)
        await auth_link_service.issue_verify_link(db, user=user, now=datetime.now(UTC))
        await db.commit()
    return _token((await _outbox())[-1])


def _assert_invalid_link(r) -> None:
    assert r.status_code == 400, r.text
    assert r.json()["code"] == "invalid_link", r.text


async def _change_own_email(client: AsyncClient, auth: dict, user_id: int, email: str):
    return await client.patch(
        f"/api/v1/users/{user_id}",
        json={"email": email, "current_password": _PW},
        headers=auth,
    )


async def test_tracer_self_email_change_mails_a_link_that_confirms_without_a_session(
    client: AsyncClient, member: User, member_auth
):
    r = await _change_own_email(client, member_auth, member.id, "New@Example.com")
    assert r.status_code == 200, r.text
    assert r.json()["email_verified"] is False

    rows = await _outbox()
    assert len(rows) == 1
    (row,) = rows
    assert row.to_email == "New@Example.com"
    assert row.body_text.startswith(
        "Confirm this address for your Ulbi Tracker account:\n" + settings.PUBLIC_UI_URL
    )
    assert "/verify-email#" in row.body_text
    token = _token(row)

    async with SessionLocal() as db:
        (link,) = (
            (await db.execute(select(AuthLink).where(AuthLink.purpose == "verify_email")))
            .scalars()
            .all()
        )
    assert link.user_id == member.id
    assert link.email == "New@Example.com"
    assert link.token_hash != token and link.code_hash is None
    assert (link.expires_at - link.created_at).total_seconds() == 48 * 3600
    assert row.expires_at == link.expires_at

    # Another device, no session at all.
    client.cookies.clear()
    r = await client.post(VERIFY, json={"token": token})
    assert r.status_code == 200, r.text
    assert r.json() == {"email_verified": True}
    assert "set-cookie" not in r.headers
    assert "access_token" not in r.text

    assert (await _db_user(member.id)).email_verified_at is not None
    r = await client.get("/api/v1/auth/me", headers=member_auth)
    assert r.status_code == 200, r.text
    assert r.json()["email"] == "New@Example.com"
    assert r.json()["email_verified"] is True


# ── spending a confirmation link ───────────────────────────────────────────────

T0 = datetime(2026, 11, 11, 9, 0, tzinfo=UTC)
ADDRESS = "member@example.com"


@pytest.fixture
async def emailed(member: User) -> User:
    await _set(member.id, email=ADDRESS)
    return member


async def test_a_link_works_until_forty_eight_hours(client: AsyncClient, emailed: User):
    with time_machine.travel(T0, tick=False) as traveller:
        token = await _issue(emailed.id)
        traveller.move_to(T0 + timedelta(hours=47, minutes=59))
        r = await client.post(VERIFY, json={"token": token})
        assert r.status_code == 200, r.text
    assert (await _db_user(emailed.id)).email_verified_at is not None


async def test_a_link_is_dead_after_forty_eight_hours(client: AsyncClient, emailed: User):
    with time_machine.travel(T0, tick=False) as traveller:
        token = await _issue(emailed.id)
        traveller.move_to(T0 + timedelta(hours=48, minutes=1))
        _assert_invalid_link(await client.post(VERIFY, json={"token": token}))
    assert (await _db_user(emailed.id)).email_verified_at is None


async def test_a_link_works_once(client: AsyncClient, emailed: User):
    token = await _issue(emailed.id)
    assert (await client.post(VERIFY, json={"token": token})).status_code == 200
    _assert_invalid_link(await client.post(VERIFY, json={"token": token}))


async def test_a_second_self_change_supersedes_the_first_link(
    client: AsyncClient, member: User, member_auth
):
    assert (await _change_own_email(client, member_auth, member.id, "a@example.com")).is_success
    first = _token((await _outbox())[-1])
    assert (await _change_own_email(client, member_auth, member.id, "b@example.com")).is_success
    second = _token((await _outbox())[-1])
    rows = await _outbox()
    assert [row.to_email for row in rows] == ["a@example.com", "b@example.com"]
    _assert_invalid_link(await client.post(VERIFY, json={"token": first}))
    assert (await client.post(VERIFY, json={"token": second})).status_code == 200
    assert (await _db_user(member.id)).email == "b@example.com"


async def test_a_newer_link_for_the_same_address_supersedes_the_older(
    client: AsyncClient, emailed: User
):
    first = await _issue(emailed.id)
    second = await _issue(emailed.id)
    _assert_invalid_link(await client.post(VERIFY, json={"token": first}))
    assert (await client.post(VERIFY, json={"token": second})).status_code == 200


async def test_a_link_for_an_address_the_user_no_longer_has_is_invalid(
    client: AsyncClient, emailed: User
):
    token = await _issue(emailed.id)
    # Changed behind the service's back, so the link is not cancelled (A3): the stored address
    # is the second guard.
    await _set(emailed.id, email="other@example.com")
    _assert_invalid_link(await client.post(VERIFY, json={"token": token}))
    assert (await _db_user(emailed.id)).email_verified_at is None


async def test_a_deactivated_users_link_is_invalid(client: AsyncClient, emailed: User):
    token = await _issue(emailed.id)
    await _set(emailed.id, is_active=False)
    _assert_invalid_link(await client.post(VERIFY, json={"token": token}))


@pytest.mark.parametrize("purpose", ["login", "lead_login"])
async def test_a_sign_in_token_never_confirms(
    client: AsyncClient, emailed: User, lead: User, purpose: str
):
    async with SessionLocal() as db:
        user = await db.get(User, emailed.id)
        issued = await auth_link_service.create_link(
            db,
            user=user,
            purpose=purpose,
            ttl=timedelta(minutes=15),
            email=ADDRESS if purpose == "login" else None,
            created_by_id=lead.id if purpose == "lead_login" else None,
            with_code=False,
            now=datetime.now(UTC),
        )
        await db.commit()
    _assert_invalid_link(await client.post(VERIFY, json={"token": issued.token}))
    assert (await _db_user(emailed.id)).email_verified_at is None


async def test_a_confirmation_token_never_signs_in(client: AsyncClient, emailed: User):
    token = await _issue(emailed.id)
    client.cookies.clear()
    r = await client.post("/api/v1/auth/email-link/consume", json={"token": token})
    _assert_invalid_link(r)
    assert "set-cookie" not in r.headers


async def test_an_unknown_token_is_invalid_link(client: AsyncClient):
    _assert_invalid_link(await client.post(VERIFY, json={"token": "not-a-real-token"}))


async def test_verify_is_rate_limited_per_client(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "VERIFY_EMAIL_RATE_LIMIT", "2/15minutes")
    limiter.reset()
    for _ in range(2):
        _assert_invalid_link(await client.post(VERIFY, json={"token": "nope"}))
    r = await client.post(VERIFY, json={"token": "nope"})
    assert r.status_code == 429, r.text
    assert r.json()["code"] == "rate_limited"


# ── who gets a confirmation mail ───────────────────────────────────────────────


async def test_a_lead_editing_a_members_email_queues_nothing(
    client: AsyncClient, member: User, lead_auth
):
    r = await client.patch(
        f"/api/v1/users/{member.id}", json={"email": "set@example.com"}, headers=lead_auth
    )
    assert r.status_code == 200, r.text
    assert await _outbox() == []


async def test_a_lead_changing_their_own_email_gets_a_confirmation(
    client: AsyncClient, lead: User, lead_auth
):
    r = await _change_own_email(client, lead_auth, lead.id, "lead@example.com")
    assert r.status_code == 200, r.text
    rows = await _outbox()
    assert [row.to_email for row in rows] == ["lead@example.com"]


async def test_a_case_only_or_cleared_self_change_queues_nothing(
    client: AsyncClient, emailed: User, member_auth
):
    r = await _change_own_email(client, member_auth, emailed.id, ADDRESS.upper())
    assert r.status_code == 200, r.text
    r = await _change_own_email(client, member_auth, emailed.id, "")
    assert r.status_code == 200, r.text
    assert await _outbox() == []


# ── asking for another confirmation ────────────────────────────────────────────


async def test_resend_needs_a_session(client: AsyncClient):
    r = await client.post(RESEND)
    assert r.status_code == 401, r.text


async def test_resend_is_gated_for_a_pending_user(client: AsyncClient, pending_auth):
    r = await client.post(RESEND, headers=pending_auth)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "password_change_required"


async def test_resend_queues_a_new_confirmation_for_an_unconfirmed_email(
    client: AsyncClient, emailed: User, member_auth
):
    r = await client.post(RESEND, headers=member_auth)
    assert r.status_code == 202, r.text
    assert r.json() == {"message": "We sent a new confirmation link. It works for 48 hours."}
    rows = await _outbox()
    assert [row.to_email for row in rows] == [ADDRESS]
    assert (await client.post(VERIFY, json={"token": _token(rows[0])})).status_code == 200


async def test_resend_for_a_confirmed_email_is_a_conflict(
    client: AsyncClient, emailed: User, member_auth
):
    await _set(emailed.id, email_verified_at=datetime.now(UTC))
    r = await client.post(RESEND, headers=member_auth)
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "email_already_verified"
    assert await _outbox() == []


async def test_resend_without_an_email_is_a_conflict(
    client: AsyncClient, member: User, member_auth
):
    r = await client.post(RESEND, headers=member_auth)
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "email_missing"
    assert await _outbox() == []


async def test_resend_is_capped_per_user_per_hour(client: AsyncClient, emailed: User, login):
    with time_machine.travel(T0, tick=False) as traveller:
        auth = await login(client, emailed.username)
        for _ in range(3):
            r = await client.post(RESEND, headers=auth)
            assert r.status_code == 202, r.text
        r = await client.post(RESEND, headers=auth)
        assert r.status_code == 429, r.text
        assert r.json()["code"] == "rate_limited"
        assert len(await _outbox()) == 3

        traveller.move_to(T0 + timedelta(hours=1, minutes=1))
        auth = await login(client, emailed.username)
        r = await client.post(RESEND, headers=auth)
        assert r.status_code == 202, r.text
        assert len(await _outbox()) == 4


async def test_resend_is_capped_per_user_per_day(client: AsyncClient, emailed: User, login):
    # WR-01 (round 2): the hourly cap alone allows 72 mails a day per user. VERIFY_EMAIL_DAILY_CAP
    # (6 per rolling 24 h) stops that well short of the worker's daily send budget.
    assert settings.VERIFY_EMAIL_DAILY_CAP == 6
    with time_machine.travel(T0, tick=False) as traveller:
        for hour in (0, 2):
            traveller.move_to(T0 + timedelta(hours=hour))
            auth = await login(client, emailed.username)
            for _ in range(3):
                r = await client.post(RESEND, headers=auth)
                assert r.status_code == 202, r.text
        assert len(await _outbox()) == 6

        traveller.move_to(T0 + timedelta(hours=4))  # the hourly window is clear again
        auth = await login(client, emailed.username)
        r = await client.post(RESEND, headers=auth)
        assert r.status_code == 429, r.text
        assert r.json()["code"] == "rate_limited"
        assert len(await _outbox()) == 6

        traveller.move_to(T0 + timedelta(hours=24, minutes=1))  # the first three left the day
        auth = await login(client, emailed.username)
        r = await client.post(RESEND, headers=auth)
        assert r.status_code == 202, r.text
        assert len(await _outbox()) == 7


async def test_resend_is_rate_limited_per_client(
    client: AsyncClient, emailed: User, member_auth, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "VERIFY_EMAIL_RATE_LIMIT", "2/15minutes")
    monkeypatch.setattr(settings, "VERIFY_RESEND_PER_USER_HOUR", 100)
    limiter.reset()
    for _ in range(2):
        assert (await client.post(RESEND, headers=member_auth)).status_code == 202
    r = await client.post(RESEND, headers=member_auth)
    assert r.status_code == 429, r.text
    assert r.json()["code"] == "rate_limited"


# ── logs ───────────────────────────────────────────────────────────────────────


async def test_a_full_cycle_logs_no_token_or_address(
    client: AsyncClient, member: User, member_auth, caplog
):
    address = "Secret.Box@Example.com"
    with caplog.at_level(logging.INFO):
        assert (await _change_own_email(client, member_auth, member.id, address)).is_success
        first = _token((await _outbox())[-1])
        assert (await client.post(RESEND, headers=member_auth)).status_code == 202
        second = _token((await _outbox())[-1])
        _assert_invalid_link(await client.post(VERIFY, json={"token": first}))
        assert (await client.post(VERIFY, json={"token": second})).status_code == 200
    text = "\n".join(rec.getMessage() for rec in caplog.records)
    assert "verify link issued" in text and "email verified" in text
    for secret in (first, second, address, address.lower(), "Secret.Box"):
        assert secret not in text
