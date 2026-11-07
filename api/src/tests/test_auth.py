"""Auth-layer tests (login, refresh, me, 401s)."""

from __future__ import annotations

from httpx import AsyncClient


async def test_health(client: AsyncClient):
    r = await client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


async def test_login_success(client: AsyncClient, alice):
    r = await client.post(
        "/api/v1/auth/login", json={"username": alice.username, "password": "pw-12345678"}
    )
    assert r.status_code == 200
    data = r.json()
    assert data["access_token"]
    assert data["user"]["username"] == alice.username


async def test_login_wrong_password(client: AsyncClient, alice):
    r = await client.post(
        "/api/v1/auth/login", json={"username": alice.username, "password": "nope"}
    )
    assert r.status_code == 401


async def test_me_without_token(client: AsyncClient):
    r = await client.get("/api/v1/auth/me")
    assert r.status_code == 401


async def test_me_with_token(client: AsyncClient, alice_auth, alice):
    r = await client.get("/api/v1/auth/me", headers=alice_auth)
    assert r.status_code == 200
    assert r.json()["username"] == alice.username


async def test_refresh_with_cookie(client: AsyncClient, alice):
    # Login sets the refresh cookie; httpx preserves it on the same client
    login = await client.post(
        "/api/v1/auth/login", json={"username": alice.username, "password": "pw-12345678"}
    )
    assert login.status_code == 200
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 200
    assert "access_token" in r.json()


async def test_avatar_color_default_null(client: AsyncClient, alice_auth):
    r = await client.get("/api/v1/auth/me", headers=alice_auth)
    assert r.status_code == 200
    assert r.json()["avatar_color"] is None


async def test_avatar_color_set_and_clear(client: AsyncClient, alice, alice_auth):
    # Set a valid hex
    r = await client.patch(
        f"/api/v1/users/{alice.id}",
        headers=alice_auth,
        json={"avatar_color": "#faad14"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["avatar_color"] == "#faad14"

    # /me reflects the new value
    r = await client.get("/api/v1/auth/me", headers=alice_auth)
    assert r.json()["avatar_color"] == "#faad14"

    # Clearing via explicit null
    r = await client.patch(
        f"/api/v1/users/{alice.id}",
        headers=alice_auth,
        json={"avatar_color": None},
    )
    assert r.status_code == 200, r.text
    assert r.json()["avatar_color"] is None


async def test_avatar_color_rejects_invalid_hex(client: AsyncClient, alice, alice_auth):
    r = await client.patch(
        f"/api/v1/users/{alice.id}",
        headers=alice_auth,
        json={"avatar_color": "not-a-color"},
    )
    assert r.status_code == 422
