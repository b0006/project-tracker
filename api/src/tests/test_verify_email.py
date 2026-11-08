"""Email confirmation by link (Phase 5.1, AUTH-PL-05, D-03, D-12, D-20, A3).

A self email change queues one `verify_email` mail to the new address holding
`<PUBLIC_UI_URL>/verify-email#<token>`. `POST /auth/verify-email` is public, spends the 48-hour
link once and never signs anyone in.

The mail backend in tests is `console`: requests only queue outbox rows, and the tests read the
token from those rows before any worker tick. Nothing is sent.
"""

from __future__ import annotations

import re

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from src.api.v1.auth import limiter
from src.core.config import settings
from src.core.db import SessionLocal
from src.models import AuthLink, OutboundEmail, User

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
