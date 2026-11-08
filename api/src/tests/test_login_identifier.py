"""Sign-in by username or email over the unchanged `POST /auth/login` (D-05, AUTH-PL-01).

The tests set `users.email` directly on the row: the lead's UI and API for it come later
(05.1-04 / 05.1-15)."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from src.api.v1.auth import limiter
from src.core.config import settings
from src.core.db import SessionLocal
from src.core.security import hash_password
from src.main import app
from src.models import User
from src.services import auth_service, user_service

_PW = "pw-12345678"


async def _set_email(user_id: int, email: str | None) -> None:
    async with SessionLocal() as db:
        row = await db.get(User, user_id)
        row.email = email
        await db.commit()


async def _sign_in(client: AsyncClient, identifier: str, password: str = _PW):
    return await client.post(
        "/api/v1/auth/login", json={"username": identifier, "password": password}
    )


@pytest.mark.parametrize("identifier", ["ivan@example.com", "IVAN@EXAMPLE.COM", "Ivan@Example.com"])
async def test_email_signs_in_in_any_letter_case(client: AsyncClient, mk_user, identifier):
    ivan = await mk_user("ivan", "Ivan")
    await _set_email(ivan.id, "Ivan@Example.com")

    r = await _sign_in(client, identifier)

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["access_token"]
    assert body["user"]["username"] == "ivan"
    assert settings.REFRESH_TOKEN_COOKIE_NAME in r.cookies


async def test_username_still_signs_in_when_an_email_is_on_file(client: AsyncClient, mk_user):
    ivan = await mk_user("ivan", "Ivan")
    await _set_email(ivan.id, "ivan@example.com")

    by_name = await _sign_in(client, "ivan")
    by_email = await _sign_in(client, "ivan@example.com")

    assert by_name.status_code == 200, by_name.text
    assert by_email.status_code == 200, by_email.text
    assert by_name.json()["user"] == by_email.json()["user"]
    assert settings.REFRESH_TOKEN_COOKIE_NAME in by_name.cookies


# ── Task 2: nothing an unknown username would not reveal (T-05.1-01) ─────────────


@pytest.fixture
def verify_calls(monkeypatch) -> list[int]:
    """Count every Argon2 verify the login path runs (the real one or the dummy)."""
    calls: list[int] = []
    real = auth_service.verify_password

    def counting(*args):
        calls.append(1)
        return real(*args)

    monkeypatch.setattr(auth_service, "verify_password", counting)
    return calls


async def test_unknown_email_fails_exactly_like_an_unknown_username(
    client: AsyncClient, alice, verify_calls
):
    by_email = await _sign_in(client, "nobody@example.com")
    assert len(verify_calls) == 1
    by_name = await _sign_in(client, "nobody")
    assert len(verify_calls) == 2

    assert by_email.status_code == by_name.status_code == 401
    assert by_email.json() == by_name.json()
    assert by_email.json()["code"] == "invalid_credentials"
    assert settings.REFRESH_TOKEN_COOKIE_NAME not in by_email.cookies


async def test_known_email_with_a_wrong_password_runs_one_verify(
    client: AsyncClient, mk_user, verify_calls
):
    ivan = await mk_user("ivan", "Ivan")
    await _set_email(ivan.id, "ivan@example.com")

    r = await _sign_in(client, "ivan@example.com", "wrong-pass-1")

    assert r.status_code == 401
    assert r.json()["code"] == "invalid_credentials"
    assert len(verify_calls) == 1


async def test_legacy_username_with_an_at_sign_still_signs_in(client: AsyncClient, mk_user):
    await mk_user("old@legacy", "Old")  # inserted directly: new usernames cannot contain @

    r = await _sign_in(client, "old@legacy")

    assert r.status_code == 200, r.text
    assert r.json()["user"]["username"] == "old@legacy"


async def test_email_owner_wins_over_a_username_that_looks_like_the_email(
    client: AsyncClient, mk_user
):
    owner = await mk_user("owner", "Owner", "owner-pass-1")
    await _set_email(owner.id, "a@x.io")
    await mk_user("a@x.io", "Legacy", "legacy-pass-1")

    as_owner = await _sign_in(client, "a@x.io", "owner-pass-1")
    as_legacy = await _sign_in(client, "a@x.io", "legacy-pass-1")

    assert as_owner.status_code == 200, as_owner.text
    assert as_owner.json()["user"]["username"] == "owner"
    # Email first: the legacy account is not tried once an email matched.
    assert as_legacy.status_code == 401
    assert as_legacy.json()["code"] == "invalid_credentials"


async def test_the_system_users_email_never_signs_in(client: AsyncClient, verify_calls):
    async with SessionLocal() as db:
        system = await user_service.github_system_user(db)
        # Even with a known password and an email on the row, the lookup never finds it.
        system.password_hash = hash_password(_PW)
        system.email = "github@example.com"
        await db.commit()

    r = await _sign_in(client, "github@example.com")

    assert r.status_code == 401
    assert r.json()["code"] == "invalid_credentials"
    assert len(verify_calls) == 1


async def test_deactivated_account_by_email(client: AsyncClient, mk_user):
    ivan = await mk_user("ivan", "Ivan")
    await _set_email(ivan.id, "ivan@example.com")
    async with SessionLocal() as db:
        row = await db.get(User, ivan.id)
        row.is_active = False
        await db.commit()

    right = await _sign_in(client, "ivan@example.com")
    wrong = await _sign_in(client, "ivan@example.com", "wrong-pass-1")

    assert right.status_code == 401
    assert right.json()["code"] == "account_deactivated"
    assert wrong.status_code == 401
    assert wrong.json()["code"] == "invalid_credentials"


async def test_the_login_rate_limit_covers_email_identifiers(mk_user, monkeypatch):
    ivan = await mk_user("ivan", "Ivan")
    await _set_email(ivan.id, "ivan@example.com")
    monkeypatch.setattr(settings, "LOGIN_GLOBAL_RATE_LIMIT", "2/minute")
    limiter.reset()
    try:
        transport = ASGITransport(app=app, client=("198.51.100.7", 1234))
        async with AsyncClient(transport=transport, base_url="http://test") as c:
            codes = [(await _sign_in(c, "ivan@example.com")).status_code for _ in range(3)]
    finally:
        limiter.reset()
    assert codes == [200, 200, 429]
