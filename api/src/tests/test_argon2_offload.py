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
