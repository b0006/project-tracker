"""The lead's one-time sign-in link (AUTH-PL-07, D-10, D-11, D-22, A2): a lead, or the operator
through the CLI, gets a 24-hour, single-use `lead_login` link for a teammate, shown once. The
teammate opens it and presses Sign in. It is never offered over MCP.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from src.api.v1.auth import limiter
from src.core.config import settings
from src.core.db import SessionLocal
from src.core.security import decode_token
from src.models import AuthLink, User

CONSUME = "/api/v1/auth/email-link/consume"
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
