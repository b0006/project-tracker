"""Email-link sign-in (AUTH-PL-02, D-06..D-10, D-12, D-14, A2): one email with a link and a
6-digit code, spent by a POST, single use, 15 minutes, rate-limited, and the same answer whether
or not an account uses the address.

The mail backend in tests is `console` (the default outside production): requests only queue
outbox rows, and the tests read the link and the code from those rows. Nothing is sent.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update

from src.api.v1.auth import limiter
from src.core.config import settings
from src.core.db import SessionLocal
from src.core.security import decode_token
from src.models import AuthLink, OutboundEmail, User

REQUEST = "/api/v1/auth/email-link"
CONSUME = "/api/v1/auth/email-link/consume"
CODE = "/api/v1/auth/email-link/code"
ACCEPTED = {
    "message": "If an account uses this address, we sent a sign-in link. It works for 15 minutes."
}
ADDRESS = "member@example.com"
_COOKIE = settings.REFRESH_TOKEN_COOKIE_NAME
_TOKEN_RE = re.compile(r"/signin/link#([A-Za-z0-9_-]+)")
_CODE_RE = re.compile(r"code: ([0-9]{6})")


@pytest.fixture(autouse=True)
def _fresh_limits(monkeypatch: pytest.MonkeyPatch):
    # slowapi keeps its counters in process memory: start and end clean, and lift the limits so
    # only the tests that lower them on purpose ever see a 429.
    for name in (
        "EMAIL_LINK_RATE_LIMIT",
        "EMAIL_LINK_GLOBAL_RATE_LIMIT",
        "LINK_SPEND_RATE_LIMIT",
        "LINK_SPEND_GLOBAL_RATE_LIMIT",
    ):
        monkeypatch.setattr(settings, name, "100000/minute")
    limiter.reset()
    yield
    limiter.reset()


async def _set_email(user_id: int, email: str | None) -> None:
    async with SessionLocal() as db:
        await db.execute(update(User).where(User.id == user_id).values(email=email))
        await db.commit()


async def _outbox() -> list[OutboundEmail]:
    async with SessionLocal() as db:
        return list(
            (await db.execute(select(OutboundEmail).order_by(OutboundEmail.id))).scalars().all()
        )


def _secrets(row: OutboundEmail) -> tuple[str, str]:
    """The link token and the code from a queued sign-in mail (read before any worker tick)."""
    assert row.body_text is not None
    token = _TOKEN_RE.search(row.body_text)
    code = _CODE_RE.search(row.body_text)
    assert token and code, row.body_text
    return token.group(1), code.group(1)


@pytest.fixture
async def emailed(member: User) -> User:
    await _set_email(member.id, ADDRESS)
    return member


async def test_tracer_request_link_then_consume_signs_in_with_a_link_session(
    client: AsyncClient, emailed: User
):
    r = await client.post(REQUEST, json={"email": ADDRESS})
    assert r.status_code == 202, r.text
    assert r.json() == ACCEPTED

    rows = await _outbox()
    assert len(rows) == 1
    assert rows[0].kind == "login_link"
    assert rows[0].to_email == ADDRESS
    assert "/signin/link#" in (rows[0].body_text or "")
    assert rows[0].body_text.startswith("Sign in to Ulbi Tracker:\n" + settings.PUBLIC_UI_URL)
    token, code = _secrets(rows[0])
    assert len(code) == 6

    async with SessionLocal() as db:
        (link,) = (await db.execute(select(AuthLink))).scalars().all()
    assert link.purpose == "login" and link.user_id == emailed.id
    assert link.token_hash != token and link.code_hash not in (None, code)
    assert (link.expires_at - link.created_at).total_seconds() == 15 * 60

    client.cookies.clear()
    r = await client.post(CONSUME, json={"token": token})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["user"]["id"] == emailed.id
    assert body["user"]["email"] == ADDRESS
    refresh_cookie = r.cookies[_COOKIE]
    access = decode_token(body["access_token"])
    assert access.amr == "link"
    assert access.auth_time is not None
    assert abs((datetime.now(UTC) - access.auth_time).total_seconds()) <= 1.5

    # Neither the refresh JWT nor an access JWT minted from it carries the link claims (D-10).
    refresh = decode_token(refresh_cookie)
    assert refresh.amr is None and refresh.auth_time is None
    client.cookies.clear()
    client.cookies.set(_COOKIE, refresh_cookie)
    r = await client.post("/api/v1/auth/refresh")
    client.cookies.clear()
    assert r.status_code == 200, r.text
    refreshed = decode_token(r.json()["access_token"])
    assert refreshed.amr is None and refreshed.auth_time is None
