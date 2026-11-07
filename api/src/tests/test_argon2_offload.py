"""WR-09: Argon2 never runs on the event loop, login hashes outside the write-lock transaction,
and login has an all-clients limit next to the per-address one."""

from __future__ import annotations

import threading

import pytest
from httpx import ASGITransport, AsyncClient

from src.api.v1.auth import limiter
from src.core.config import settings
from src.core.db import SessionLocal, get_db
from src.main import app
from src.services import auth_service, user_service

_PW = "pw-12345678"


@pytest.fixture(autouse=True)
def _fresh_limits():
    limiter.reset()
    yield
    limiter.reset()


@pytest.fixture
def captured_session():
    """Override get_db and expose the request's session, so a test can look at its state."""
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


def _recording(real, calls: list, box: dict | None = None):
    def wrapper(*args):
        db = box.get("db") if box is not None else None
        calls.append(
            {
                "on_loop": threading.current_thread() is threading.main_thread(),
                "in_txn": db.in_transaction() if db is not None else None,
            }
        )
        return real(*args)

    return wrapper


@pytest.mark.parametrize(
    ("username", "password"), [("alice", _PW), ("alice", "wrong-pw-1"), ("ghost", _PW)]
)
async def test_login_verifies_off_the_loop_with_no_transaction_open(
    client: AsyncClient, alice, captured_session, monkeypatch, username, password
):
    calls: list = []
    monkeypatch.setattr(
        auth_service,
        "verify_password",
        _recording(auth_service.verify_password, calls, captured_session),
    )
    await client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert calls == [{"on_loop": False, "in_txn": False}]


async def test_change_password_hashes_off_the_loop(
    client: AsyncClient, alice, alice_auth, monkeypatch
):
    calls: list = []
    monkeypatch.setattr(
        user_service, "verify_password", _recording(user_service.verify_password, calls)
    )
    monkeypatch.setattr(
        user_service, "hash_password", _recording(user_service.hash_password, calls)
    )
    r = await client.post(
        "/api/v1/auth/change-password",
        json={"current_password": _PW, "new_password": "a-brand-new-pass-1"},
        headers=alice_auth,
    )
    assert r.status_code == 200, r.text
    assert len(calls) == 3  # verify current, verify "not reused", hash new
    assert all(not c["on_loop"] for c in calls)


async def test_reset_and_create_hash_off_the_loop(
    client: AsyncClient, lead_auth, member, monkeypatch
):
    calls: list = []
    monkeypatch.setattr(
        user_service, "hash_password", _recording(user_service.hash_password, calls)
    )
    r = await client.post(f"/api/v1/users/{member.id}/reset-password", headers=lead_auth)
    assert r.status_code == 200, r.text
    r = await client.post(
        "/api/v1/users", json={"username": "newbie2", "name": "N"}, headers=lead_auth
    )
    assert r.status_code == 201, r.text
    assert len(calls) == 2 and all(not c["on_loop"] for c in calls)


async def test_login_has_an_all_clients_limit(alice, monkeypatch):
    monkeypatch.setattr(settings, "LOGIN_GLOBAL_RATE_LIMIT", "3/minute")
    body = {"username": "alice", "password": _PW}
    for n in range(3):
        transport = ASGITransport(app=app, client=(f"198.51.100.{n + 1}", 1234))
        async with AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.post("/api/v1/auth/login", json=body)
            assert r.status_code == 200, r.text
    transport = ASGITransport(app=app, client=("198.51.100.99", 1234))
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        r = await c.post("/api/v1/auth/login", json=body)
    assert r.status_code == 429


# ── WR-32: change-password holds no write lock across Argon2 ────────────────────


async def test_change_password_runs_argon2_with_no_transaction_open(
    client: AsyncClient, alice, alice_auth, captured_session, monkeypatch
):
    calls: list = []
    for name in ("verify_password", "hash_password"):
        monkeypatch.setattr(
            user_service,
            name,
            _recording(getattr(user_service, name), calls, captured_session),
        )
    r = await client.post(
        "/api/v1/auth/change-password",
        json={"current_password": _PW, "new_password": "a-brand-new-pass-1"},
        headers=alice_auth,
    )
    assert r.status_code == 200, r.text
    assert len(calls) == 3
    assert all(c == {"on_loop": False, "in_txn": False} for c in calls), calls


def _during_hash(monkeypatch, change):
    """Run `change` (another session's write) while change-password hashes the new password."""
    real = user_service._hash
    fired = False

    async def _hash(plain: str) -> str:
        nonlocal fired
        if not fired:  # once: the change itself may hash (a reset does)
            fired = True
            await change()
        return await real(plain)

    monkeypatch.setattr(user_service, "_hash", _hash)


async def test_a_reset_landing_mid_change_is_not_undone(
    client: AsyncClient, lead, alice, alice_auth, monkeypatch
):
    # The WR-01 race, now closed by the compare-and-set instead of a held lock.
    from src.models import User

    box: dict = {}

    async def lead_resets_alice():
        async with SessionLocal() as other:
            target, _temp = await user_service.reset_password(other, actor=lead, user_id=alice.id)
            box["hash"], box["tv"] = target.password_hash, target.token_version
            await other.commit()

    _during_hash(monkeypatch, lead_resets_alice)
    r = await client.post(
        "/api/v1/auth/change-password",
        json={"current_password": _PW, "new_password": "a-brand-new-pass-1"},
        headers=alice_auth,
    )
    assert r.status_code == 401, r.text
    assert r.json()["code"] == "session_revoked"
    async with SessionLocal() as db:
        row = await db.get(User, alice.id)
    assert row.password_hash == box["hash"]
    assert row.must_change_password is True
    assert row.token_version == box["tv"]


async def test_a_deactivation_landing_mid_change_is_not_undone(
    client: AsyncClient, alice, alice_auth, monkeypatch
):
    from src.models import User

    async def deactivate():
        async with SessionLocal() as other:
            u = await other.get(User, alice.id)
            u.is_active = False
            u.token_version = (u.token_version or 0) + 1
            await other.commit()

    _during_hash(monkeypatch, deactivate)
    r = await client.post(
        "/api/v1/auth/change-password",
        json={"current_password": _PW, "new_password": "a-brand-new-pass-1"},
        headers=alice_auth,
    )
    assert r.status_code == 401, r.text
    assert r.json()["code"] == "account_deactivated"
    async with SessionLocal() as db:
        row = await db.get(User, alice.id)
    assert row.is_active is False and row.token_version == 1


async def test_other_writers_are_not_blocked_while_change_password_hashes(
    client: AsyncClient, alice, alice_auth, member, monkeypatch
):
    # An unrelated write from another session completes while the hash is in flight. Under the
    # old held BEGIN IMMEDIATE lock it would wait for the whole change (or time out).
    from sqlalchemy import text

    from src.models import User

    async def unrelated_write():
        async with SessionLocal() as other:
            await other.execute(text("PRAGMA busy_timeout = 200"))
            u = await other.get(User, member.id)
            u.name = "Renamed meanwhile"
            await other.commit()

    _during_hash(monkeypatch, unrelated_write)
    r = await client.post(
        "/api/v1/auth/change-password",
        json={"current_password": _PW, "new_password": "a-brand-new-pass-1"},
        headers=alice_auth,
    )
    assert r.status_code == 200, r.text
    async with SessionLocal() as db:
        assert (await db.get(User, member.id)).name == "Renamed meanwhile"
        assert (await db.get(User, alice.id)).token_version == 1
