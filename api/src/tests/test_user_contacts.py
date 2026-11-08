"""Email and Telegram on accounts (Phase 5.1, AUTH-PL-07, AUTH-PL-05 field rules): the lead sets
them (unverified, no mail, D-02), the field rules and their codes (D-01), the password proof of a
self email change (D-03), link cancellation on an email change (A3) and who sees the email
(D-04)."""

from __future__ import annotations

from httpx import AsyncClient
from sqlalchemy import func, select

from src.core.db import SessionLocal
from src.models import OutboundEmail, User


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
