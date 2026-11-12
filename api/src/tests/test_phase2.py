"""Phase 2 backend surface: tickets, comments, attachments, notifications, search, API tokens."""

from __future__ import annotations

import io

from httpx import AsyncClient

from .conftest import _make_sub_lead

# --------------------------------------------------------------------
# Tickets — CRUD, filters, bulk
# --------------------------------------------------------------------


async def test_create_ticket_minimal(client: AsyncClient, alice_auth):
    r = await client.post(
        "/api/v1/tickets",
        json={"title": "First ticket", "area": "FRONTEND"},
        headers=alice_auth,
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["title"] == "First ticket"
    assert body["status"] == "TODO"
    assert body["priority"] == "MEDIUM"
    assert body["type"] == "TASK"
    assert body["reporter_id"] > 0


async def test_create_ticket_invalid_area(client: AsyncClient, alice_auth):
    r = await client.post(
        "/api/v1/tickets",
        json={"title": "nope", "area": "NOT_A_REAL_AREA"},
        headers=alice_auth,
    )
    assert r.status_code == 422


async def test_list_tickets_filters(client: AsyncClient, alice_auth):
    await client.post(
        "/api/v1/tickets",
        json={"title": "a", "area": "FRONTEND", "status": "TODO"},
        headers=alice_auth,
    )
    await client.post(
        "/api/v1/tickets",
        json={"title": "b", "area": "BACKEND", "status": "DONE"},
        headers=alice_auth,
    )
    await client.post(
        "/api/v1/tickets",
        json={"title": "c", "area": "FRONTEND", "status": "BACKLOG"},
        headers=alice_auth,
    )

    r = await client.get("/api/v1/tickets?area=FRONTEND", headers=alice_auth)
    assert r.status_code == 200
    assert r.json()["total"] == 2

    r = await client.get("/api/v1/tickets?view=archive", headers=alice_auth)
    assert r.json()["total"] == 1

    r = await client.get("/api/v1/tickets?view=backlog", headers=alice_auth)
    # c (BACKLOG) is in backlog
    assert r.json()["total"] == 1

    r = await client.get("/api/v1/tickets?view=active", headers=alice_auth)
    # a (TODO) is the only one in active
    assert r.json()["total"] == 1


async def test_patch_ticket_writes_events(client: AsyncClient, alice_auth):
    create = await client.post(
        "/api/v1/tickets", json={"title": "t", "area": "FRONTEND"}, headers=alice_auth
    )
    tid = create.json()["id"]

    patch = await client.patch(
        f"/api/v1/tickets/{tid}",
        json={"status": "IN_PROGRESS", "priority": "HIGH"},
        headers=alice_auth,
    )
    assert patch.status_code == 200
    assert patch.json()["status"] == "IN_PROGRESS"
    assert patch.json()["priority"] == "HIGH"


async def test_delete_ticket(client: AsyncClient, alice_auth):
    create = await client.post(
        "/api/v1/tickets", json={"title": "to-delete", "area": "FRONTEND"}, headers=alice_auth
    )
    tid = create.json()["id"]
    d = await client.delete(f"/api/v1/tickets/{tid}", headers=alice_auth)
    assert d.status_code == 204
    g = await client.get(f"/api/v1/tickets/{tid}", headers=alice_auth)
    assert g.status_code == 404


async def test_bulk_patch(client: AsyncClient, alice_auth):
    ids = []
    for i in range(3):
        c = await client.post(
            "/api/v1/tickets", json={"title": f"bulk-{i}", "area": "FRONTEND"}, headers=alice_auth
        )
        ids.append(c.json()["id"])
    r = await client.patch(
        "/api/v1/tickets/bulk",
        json={"items": [{"id": tid, "status": "DONE"} for tid in ids]},
        headers=alice_auth,
    )
    assert r.status_code == 200
    assert r.json()["updated"] == 3

    for tid in ids:
        g = await client.get(f"/api/v1/tickets/{tid}", headers=alice_auth)
        assert g.json()["status"] == "DONE"
        assert g.json()["closed_at"] is not None


async def test_list_label_filter(client: AsyncClient, alice_auth):
    await client.post(
        "/api/v1/tickets",
        json={"title": "a", "area": "FRONTEND", "labels": ["backend", "urgent"]},
        headers=alice_auth,
    )
    await client.post(
        "/api/v1/tickets",
        json={"title": "b", "area": "FRONTEND", "labels": ["frontend"]},
        headers=alice_auth,
    )
    r = await client.get("/api/v1/tickets?label=backend", headers=alice_auth)
    assert r.json()["total"] == 1


async def test_labels_endpoint(client: AsyncClient, alice_auth):
    await client.post(
        "/api/v1/tickets",
        json={"title": "a", "area": "FRONTEND", "labels": ["alpha", "beta"]},
        headers=alice_auth,
    )
    await client.post(
        "/api/v1/tickets",
        json={"title": "b", "area": "FRONTEND", "labels": ["beta", "gamma"]},
        headers=alice_auth,
    )
    r = await client.get("/api/v1/labels", headers=alice_auth)
    labels = r.json()
    assert set(labels) == {"alpha", "beta", "gamma"}


# --------------------------------------------------------------------
# Comments
# --------------------------------------------------------------------


async def test_comment_crud_on_ticket(client: AsyncClient, alice_auth):
    t = await client.post(
        "/api/v1/tickets", json={"title": "t", "area": "FRONTEND"}, headers=alice_auth
    )
    tid = t.json()["id"]
    c = await client.post(
        f"/api/v1/tickets/{tid}/comments",
        json={"body_md": "first comment"},
        headers=alice_auth,
    )
    assert c.status_code == 201
    cid = c.json()["id"]

    lst = await client.get(f"/api/v1/tickets/{tid}/comments", headers=alice_auth)
    assert len(lst.json()) == 1

    e = await client.patch(
        f"/api/v1/comments/{cid}",
        json={"body_md": "edited"},
        headers=alice_auth,
    )
    assert e.status_code == 200
    assert e.json()["body_md"] == "edited"

    d = await client.delete(f"/api/v1/comments/{cid}", headers=alice_auth)
    assert d.status_code == 204


# --------------------------------------------------------------------
# Watchers + notification fan-out
# --------------------------------------------------------------------


async def test_notification_fanout_to_assignee_not_actor(
    client: AsyncClient,
    alice,
    alice_auth,
    bob,
    bob_auth,
):
    # Alice creates a ticket assigned to Bob. Bob should get a notification. Alice (actor) should not.
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(alice)
    r = await client.post(
        "/api/v1/tickets",
        json={"title": "t", "area": "FRONTEND", "assignees": [bob.id]},
        headers=alice_auth,
    )
    assert r.status_code == 201

    # Bob's inbox should have an unread notification for the CREATE event
    bob_inbox = await client.get("/api/v1/notifications", headers=bob_auth)
    assert bob_inbox.status_code == 200
    assert len(bob_inbox.json()) >= 1
    assert bob_inbox.json()[0]["event"]["kind"] == "CREATE"

    bob_count = await client.get("/api/v1/notifications/unread-count", headers=bob_auth)
    assert bob_count.json()["count"] == 1

    alice_count = await client.get("/api/v1/notifications/unread-count", headers=alice_auth)
    assert alice_count.json()["count"] == 0


async def test_watcher_gets_change_notifications(
    client: AsyncClient,
    alice_auth,
    alice,
    bob,
    bob_auth,
    carol,
    carol_auth,
):
    # Alice creates a ticket assigned to Bob. Carol watches.
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(alice)
    t = await client.post(
        "/api/v1/tickets",
        json={"title": "t", "area": "FRONTEND", "assignees": [bob.id]},
        headers=alice_auth,
    )
    tid = t.json()["id"]
    w = await client.post(f"/api/v1/tickets/{tid}/watch", headers=carol_auth)
    assert w.status_code == 204

    # Alice changes status. Bob + Carol should both be notified (not Alice).
    def before_count(auth):
        return client.get("/api/v1/notifications/unread-count", headers=auth)

    bob_pre = (await before_count(bob_auth)).json()["count"]
    carol_pre = (await before_count(carol_auth)).json()["count"]
    alice_pre = (await before_count(alice_auth)).json()["count"]

    p = await client.patch(
        f"/api/v1/tickets/{tid}",
        json={"status": "IN_PROGRESS"},
        headers=alice_auth,
    )
    assert p.status_code == 200

    bob_post = (await before_count(bob_auth)).json()["count"]
    carol_post = (await before_count(carol_auth)).json()["count"]
    alice_post = (await before_count(alice_auth)).json()["count"]

    assert bob_post > bob_pre
    assert carol_post > carol_pre
    assert alice_post == alice_pre  # actor never notifies self


async def test_mark_read_clears_unread(client: AsyncClient, alice, alice_auth, bob, bob_auth):
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(alice)
    await client.post(
        "/api/v1/tickets",
        json={"title": "t", "area": "FRONTEND", "assignees": [bob.id]},
        headers=alice_auth,
    )
    inbox = await client.get("/api/v1/notifications?unread=true", headers=bob_auth)
    ids = [n["id"] for n in inbox.json()]
    r = await client.post(
        "/api/v1/notifications/read",
        json={"ids": ids},
        headers=bob_auth,
    )
    assert r.status_code == 204
    count = await client.get("/api/v1/notifications/unread-count", headers=bob_auth)
    assert count.json()["count"] == 0


# --------------------------------------------------------------------
# Attachments
# --------------------------------------------------------------------


async def test_attachment_upload_and_download(client: AsyncClient, alice_auth):
    t = await client.post(
        "/api/v1/tickets", json={"title": "t", "area": "FRONTEND"}, headers=alice_auth
    )
    tid = t.json()["id"]

    payload = b"hello sku-tickr"
    files = {"file": ("hello.txt", io.BytesIO(payload), "text/plain")}
    r = await client.post(
        "/api/v1/attachments",
        data={"ticket_id": str(tid)},
        files=files,
        headers=alice_auth,
    )
    assert r.status_code == 201, r.text
    aid = r.json()["id"]
    assert r.json()["size_bytes"] == len(payload)
    assert r.json()["filename"] == "hello.txt"

    dl = await client.get(f"/api/v1/attachments/{aid}", headers=alice_auth)
    assert dl.status_code == 200
    assert dl.content == payload


async def test_attachment_requires_auth(client: AsyncClient, alice_auth):
    t = await client.post(
        "/api/v1/tickets", json={"title": "t", "area": "FRONTEND"}, headers=alice_auth
    )
    tid = t.json()["id"]
    files = {"file": ("h.txt", io.BytesIO(b"hi"), "text/plain")}
    r = await client.post(
        "/api/v1/attachments",
        data={"ticket_id": str(tid)},
        files=files,
    )  # no auth
    assert r.status_code == 401


# --------------------------------------------------------------------
# FTS5 search
# --------------------------------------------------------------------


async def test_search_finds_title_and_body(client: AsyncClient, alice_auth):
    await client.post(
        "/api/v1/tickets",
        json={"title": "Kanban board", "body_md": "about drag and drop", "area": "FRONTEND"},
        headers=alice_auth,
    )
    await client.post(
        "/api/v1/tickets",
        json={"title": "Unrelated ticket", "body_md": "nothing to see", "area": "FRONTEND"},
        headers=alice_auth,
    )

    r = await client.get("/api/v1/search?q=kanban", headers=alice_auth)
    assert r.status_code == 200
    items = r.json()["items"]
    assert any(it["kind"] == "ticket" and "Kanban" in it["title"] for it in items)


async def test_search_finds_in_comments(client: AsyncClient, alice_auth):
    t = await client.post(
        "/api/v1/tickets",
        json={"title": "generic ticket", "body_md": "", "area": "FRONTEND"},
        headers=alice_auth,
    )
    tid = t.json()["id"]
    await client.post(
        f"/api/v1/tickets/{tid}/comments",
        json={"body_md": "this mentions serendipity inside"},
        headers=alice_auth,
    )
    r = await client.get("/api/v1/search?q=serendipity", headers=alice_auth)
    items = r.json()["items"]
    assert any(it["kind"] == "comment" for it in items)


# --------------------------------------------------------------------
# API tokens
# --------------------------------------------------------------------


async def test_api_token_issue_and_use(client: AsyncClient, alice_auth):
    # Issue a long-lived token
    r = await client.post("/api/v1/auth/api-tokens", json={"name": "claude"}, headers=alice_auth)
    assert r.status_code == 201
    raw = r.json()["token"]
    assert raw.startswith("skut_")
    tid = r.json()["id"]

    # Use it to call /me
    me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {raw}"})
    assert me.status_code == 200
    assert me.json()["username"] == "alice"

    # List my tokens — should show the one I just issued (raw not exposed)
    lst = await client.get("/api/v1/auth/api-tokens", headers=alice_auth)
    assert lst.status_code == 200
    assert len(lst.json()) == 1
    assert lst.json()[0]["id"] == tid
    assert "token" not in lst.json()[0]

    # Revoke it
    rev = await client.delete(f"/api/v1/auth/api-tokens/{tid}", headers=alice_auth)
    assert rev.status_code == 204

    # After revoke, the raw token is rejected
    me2 = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {raw}"})
    assert me2.status_code == 401


# --------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------


async def test_dashboard_lists_my_open(client: AsyncClient, alice, alice_auth, bob, bob_auth):
    # Alice creates a ticket assigned to herself; Bob creates one assigned to Alice.
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(bob)
    await client.post(
        "/api/v1/tickets",
        json={
            "title": "mine",
            "area": "FRONTEND",
            "status": "IN_PROGRESS",
            "assignees": [alice.id],
        },
        headers=alice_auth,
    )
    await client.post(
        "/api/v1/tickets",
        json={"title": "also-mine", "area": "FRONTEND", "status": "TODO", "assignees": [alice.id]},
        headers=bob_auth,
    )
    r = await client.get("/api/v1/dashboard", headers=alice_auth)
    assert r.status_code == 200
    assert len(r.json()["my_open_tickets"]) == 2


# --------------------------------------------------------------------
# Users
# --------------------------------------------------------------------


async def test_users_list_and_create(client: AsyncClient, lead_auth):
    r = await client.post(
        "/api/v1/users",
        json={"username": "newbie", "name": "New"},
        headers=lead_auth,
    )
    assert r.status_code == 201
    body = r.json()
    assert len(body["temporary_password"]) == 16
    assert body["user"]["must_change_password"] is True

    lst = await client.get("/api/v1/users", headers=lead_auth)
    assert lst.status_code == 200
    usernames = [u["username"] for u in lst.json()]
    assert "newbie" in usernames
