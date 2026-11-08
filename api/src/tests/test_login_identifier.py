"""Sign-in by username or email over the unchanged `POST /auth/login` (D-05, AUTH-PL-01).

The tests set `users.email` directly on the row: the lead's UI and API for it come later
(05.1-04 / 05.1-15)."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from src.core.config import settings
from src.core.db import SessionLocal
from src.models import User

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
