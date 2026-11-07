"""Lead account controls (ACCT-03, ROLE-03, D-03, D-17, D-18): deactivate and reactivate, the
last-lead guard, history preservation, and the API-token `last_used_at` throttle."""

from __future__ import annotations

import io
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from src import mcp_server as m
from src.core import deps
from src.core.db import SessionLocal
from src.core.errors import ConflictError
from src.models import (
    ActivityEvent,
    ApiToken,
    Attachment,
    Comment,
    Ticket,
    TicketAssignee,
    User,
    Watcher,
)
from src.services import user_service
from src.services.authz import SYSTEM

_PW = "pw-12345678"


def _bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _assert_code(r, status: int, code: str) -> None:
    assert r.status_code == status, r.text
    assert r.json()["code"] == code, r.text


async def _issue_api_token(client: AsyncClient, headers: dict) -> str:
    r = await client.post("/api/v1/auth/api-tokens", json={"name": "laptop"}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["token"]


async def _token_row(raw: str) -> ApiToken:
    from src.core.security import hash_api_token

    async with SessionLocal() as db:
        return (
            await db.execute(select(ApiToken).where(ApiToken.token_hash == hash_api_token(raw)))
        ).scalar_one()


# ── Deactivate / reactivate ──────────────────────────────────────────────────


async def test_deactivate_blocks_jwt_and_api_token_then_reactivate_restores(
    client: AsyncClient, lead_auth, member, member_auth
):
    api_token = await _issue_api_token(client, member_auth)

    r = await client.delete(f"/api/v1/users/{member.id}", headers=lead_auth)
    assert r.status_code == 204, r.text

    _assert_code(
        await client.get("/api/v1/auth/me", headers=member_auth), 401, "account_deactivated"
    )
    _assert_code(
        await client.get("/api/v1/tickets", headers=_bearer(api_token)), 401, "account_deactivated"
    )
    assert await m.ApiTokenVerifier().verify_token(api_token) is None
    r = await client.post("/api/v1/auth/login", json={"username": "member", "password": _PW})
    assert r.status_code == 401, r.text  # the code is covered in test_usernames.py

    r = await client.post(f"/api/v1/users/{member.id}/reactivate", headers=lead_auth)
    assert r.status_code == 200, r.text
    assert r.json()["id"] == member.id
    assert r.json()["is_active"] is True

    # API tokens work again (deactivation blocks through is_active only, D-17).
    assert (await client.get("/api/v1/tickets", headers=_bearer(api_token))).status_code == 200
    assert await m.ApiTokenVerifier().verify_token(api_token) is not None
    # The pre-deactivation JWT stays dead (token_version was bumped); a new login works.
    _assert_code(await client.get("/api/v1/auth/me", headers=member_auth), 401, "session_revoked")
    r = await client.post("/api/v1/auth/login", json={"username": "member", "password": _PW})
    assert r.status_code == 200, r.text


async def test_cannot_deactivate_self(client: AsyncClient, lead_auth, lead):
    r = await client.delete(f"/api/v1/users/{lead.id}", headers=lead_auth)
    _assert_code(r, 400, "cannot_deactivate_self")


async def test_member_cannot_deactivate_or_reactivate(client: AsyncClient, member_auth, alice):
    _assert_code(
        await client.delete(f"/api/v1/users/{alice.id}", headers=member_auth), 403, "forbidden"
    )
    _assert_code(
        await client.post(f"/api/v1/users/{alice.id}/reactivate", headers=member_auth),
        403,
        "forbidden",
    )


async def test_unknown_user_is_404(client: AsyncClient, lead_auth):
    _assert_code(await client.delete("/api/v1/users/99999", headers=lead_auth), 404, "not_found")
    _assert_code(
        await client.post("/api/v1/users/99999/reactivate", headers=lead_auth), 404, "not_found"
    )


# ── Last-lead guard (D-03) ───────────────────────────────────────────────────


async def test_single_lead_cannot_be_deactivated_by_another_route(lead):
    """The only lead can't deactivate themselves over REST (400), and the CLI operator (SYSTEM)
    can't remove them either."""
    async with SessionLocal() as db:
        with pytest.raises(ConflictError) as exc:
            await user_service.deactivate_user(db, actor=SYSTEM, user_id=lead.id)
        assert exc.value.code == "last_lead"
        await db.rollback()
    async with SessionLocal() as db:
        assert (await db.get(User, lead.id)).is_active is True


async def test_two_leads_deactivate_one_then_the_second_is_409(
    client: AsyncClient, lead_auth, lead, mk_user
):
    """Two leads: a lead deactivates the other (204). The remaining lead is now the last one.
    Over REST they can only hit cannot_deactivate_self (an actor that is an active lead plus a
    different active-lead target always means two leads), so the guard is proven on the
    operator route, which maps to HTTP 409."""
    lead2 = await mk_user("lead2", "Lead Two", role="lead")
    assert (await client.delete(f"/api/v1/users/{lead2.id}", headers=lead_auth)).status_code == 204

    _assert_code(
        await client.delete(f"/api/v1/users/{lead.id}", headers=lead_auth),
        400,
        "cannot_deactivate_self",
    )
    async with SessionLocal() as db:
        with pytest.raises(ConflictError) as exc:
            await user_service.deactivate_user(db, actor=SYSTEM, user_id=lead.id)
        assert exc.value.code == "last_lead"
        assert exc.value.status_code == 409
        await db.rollback()
    async with SessionLocal() as db:
        assert (await db.get(User, lead.id)).is_active is True


async def test_inactive_lead_is_not_counted(client: AsyncClient, lead_auth, lead, mk_user):
    """An inactive lead does not keep the team staffed: after lead2 is deactivated and
    reactivated, both count again and either may be removed by the other."""
    lead2 = await mk_user("lead2", "Lead Two", role="lead")
    assert (await client.delete(f"/api/v1/users/{lead2.id}", headers=lead_auth)).status_code == 204
    async with SessionLocal() as db:
        with pytest.raises(ConflictError):
            await user_service.deactivate_user(db, actor=SYSTEM, user_id=lead.id)
        await db.rollback()
    r = await client.post(f"/api/v1/users/{lead2.id}/reactivate", headers=lead_auth)
    assert r.status_code == 200
    async with SessionLocal() as db:
        await user_service.deactivate_user(db, actor=SYSTEM, user_id=lead.id)
        await db.rollback()


async def test_deactivating_a_member_never_counts_leads(client: AsyncClient, lead_auth, member):
    assert (await client.delete(f"/api/v1/users/{member.id}", headers=lead_auth)).status_code == 204


# ── Prohibition: deactivation keeps every row (ACCT-03) ──────────────────────


async def _snapshot() -> dict[str, list[tuple]]:
    out: dict[str, list[tuple]] = {}
    async with SessionLocal() as db:
        for model in (Ticket, TicketAssignee, Comment, Watcher, ActivityEvent, Attachment):
            cols = [c.name for c in model.__table__.columns]
            rows = (await db.execute(select(model))).scalars().all()
            out[model.__tablename__] = sorted(tuple(str(getattr(r, c)) for c in cols) for r in rows)
    return out


async def test_deactivation_keeps_tickets_comments_watches_attachments_history(
    client: AsyncClient, lead_auth, lead, member, member_auth
):
    t = await client.post(
        "/api/v1/tickets",
        json={"title": "member ticket", "area": "FRONTEND", "assignees": [member.id]},
        headers=member_auth,
    )
    assert t.status_code == 201, t.text
    tid = t.json()["id"]
    other = await client.post(
        "/api/v1/tickets", json={"title": "lead ticket", "area": "BACKEND"}, headers=lead_auth
    )
    assert (
        await client.post(f"/api/v1/tickets/{other.json()['id']}/watch", headers=member_auth)
    ).status_code == 204
    c = await client.post(
        f"/api/v1/tickets/{tid}/comments", json={"body_md": "by member"}, headers=member_auth
    )
    assert c.status_code == 201, c.text
    a = await client.post(
        "/api/v1/attachments",
        data={"ticket_id": str(tid)},
        files={"file": ("n.txt", io.BytesIO(b"note"), "text/plain")},
        headers=member_auth,
    )
    assert a.status_code == 201, a.text

    before = await _snapshot()
    assert before["tickets"] and before["comments"] and before["watchers"]
    assert before["activity_events"] and before["attachments"] and before["ticket_assignees"]

    assert (await client.delete(f"/api/v1/users/{member.id}", headers=lead_auth)).status_code == 204
    assert await _snapshot() == before

    # Still readable by the team, still attributed to the deactivated user.
    r = await client.get(f"/api/v1/tickets/{tid}", headers=lead_auth)
    assert r.status_code == 200
    assert r.json()["reporter_id"] == member.id


# ── last_used_at throttle (D-18) ─────────────────────────────────────────────


async def test_rest_touch_is_throttled_and_persisted_on_get(
    client: AsyncClient, member_auth, monkeypatch
):
    api_token = await _issue_api_token(client, member_auth)
    t0 = datetime(2026, 11, 6, 9, 0, tzinfo=UTC)
    monkeypatch.setattr(deps, "utcnow", lambda: t0)

    assert (await client.get("/api/v1/tickets", headers=_bearer(api_token))).status_code == 200
    assert (await _token_row(api_token)).last_used_at == t0

    monkeypatch.setattr(deps, "utcnow", lambda: t0 + timedelta(minutes=4))
    assert (await client.get("/api/v1/tickets", headers=_bearer(api_token))).status_code == 200
    assert (await _token_row(api_token)).last_used_at == t0

    later = t0 + timedelta(minutes=6)
    monkeypatch.setattr(deps, "utcnow", lambda: later)
    assert (await client.get("/api/v1/auth/me", headers=_bearer(api_token))).status_code == 200
    # Read back in a fresh session: the GET committed the touch.
    assert (await _token_row(api_token)).last_used_at == later


async def test_mcp_touch_is_throttled(client: AsyncClient, member_auth, monkeypatch):
    api_token = await _issue_api_token(client, member_auth)
    t0 = datetime(2026, 11, 6, 9, 0, tzinfo=UTC)
    monkeypatch.setattr("src.mcp_server.auth.utcnow", lambda: t0)
    assert await m.ApiTokenVerifier().verify_token(api_token) is not None
    assert (await _token_row(api_token)).last_used_at == t0

    monkeypatch.setattr("src.mcp_server.auth.utcnow", lambda: t0 + timedelta(minutes=1))
    assert await m.ApiTokenVerifier().verify_token(api_token) is not None
    assert (await _token_row(api_token)).last_used_at == t0

    monkeypatch.setattr("src.mcp_server.auth.utcnow", lambda: t0 + timedelta(minutes=5))
    assert await m.ApiTokenVerifier().verify_token(api_token) is not None
    assert (await _token_row(api_token)).last_used_at == t0 + timedelta(minutes=5)


# ── WR-01: the touch commit must not leave the handler on stale rows ─────────


@pytest.fixture
def interleave_after_touch():
    """Override `get_db` so a change from another session lands right after the request's first
    commit (the API-token touch) and before the handler runs. Yields a setter for that change."""
    from src.core.db import get_db
    from src.main import app

    box: dict = {}

    async def _get_db():
        async with SessionLocal() as db:
            original = db.commit
            fired = False

            async def commit():
                nonlocal fired
                await original()
                if not fired and "change" in box:
                    fired = True
                    await box["change"]()

            db.commit = commit
            yield db

    app.dependency_overrides[get_db] = _get_db
    try:
        yield lambda change: box.__setitem__("change", change)
    finally:
        app.dependency_overrides.pop(get_db, None)


async def _update_user(user_id: int, **values) -> None:
    async with SessionLocal() as other:
        u = await other.get(User, user_id)
        for k, v in values.items():
            setattr(u, k, v)
        await other.commit()


async def test_demotion_after_touch_commit_blocks_the_lead_action(
    client: AsyncClient, lead, lead_auth, member, interleave_after_touch
):
    api_token = await _issue_api_token(client, lead_auth)
    interleave_after_touch(lambda: _update_user(lead.id, role="member"))
    r = await client.post(f"/api/v1/users/{member.id}/reset-password", headers=_bearer(api_token))
    _assert_code(r, 403, "forbidden")
    async with SessionLocal() as db:
        assert (await db.get(User, member.id)).must_change_password is False


async def test_deactivation_after_touch_commit_is_seen(
    client: AsyncClient, lead, lead_auth, member, interleave_after_touch
):
    api_token = await _issue_api_token(client, lead_auth)
    interleave_after_touch(lambda: _update_user(lead.id, is_active=False))
    r = await client.post(f"/api/v1/users/{member.id}/reset-password", headers=_bearer(api_token))
    _assert_code(r, 401, "account_deactivated")


async def test_revocation_after_touch_commit_is_seen(
    client: AsyncClient, lead, lead_auth, member, interleave_after_touch
):
    api_token = await _issue_api_token(client, lead_auth)

    async def revoke():
        async with SessionLocal() as other:
            row = await other.get(ApiToken, (await _token_row(api_token)).id)
            row.revoked_at = datetime.now(UTC)
            await other.commit()

    interleave_after_touch(revoke)
    r = await client.get("/api/v1/auth/me", headers=_bearer(api_token))
    _assert_code(r, 401, "invalid_token")


async def test_forced_change_after_touch_commit_is_seen(
    client: AsyncClient, member, member_auth, interleave_after_touch
):
    api_token = await _issue_api_token(client, member_auth)
    interleave_after_touch(lambda: _update_user(member.id, must_change_password=True))
    r = await client.get("/api/v1/tickets", headers=_bearer(api_token))
    _assert_code(r, 403, "password_change_required")


def test_touch_api_token_unit():
    row = ApiToken(user_id=1, name="x", token_hash="h")
    now = datetime(2026, 11, 6, 9, 0, tzinfo=UTC)
    assert deps.touch_api_token(row, now) is True
    assert (
        deps.touch_api_token(row, now + deps.TOKEN_TOUCH_INTERVAL - timedelta(seconds=1)) is False
    )
    assert deps.touch_api_token(row, now + deps.TOKEN_TOUCH_INTERVAL) is True
    assert row.last_used_at == now + deps.TOKEN_TOUCH_INTERVAL
