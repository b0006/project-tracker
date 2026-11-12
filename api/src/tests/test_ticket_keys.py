"""Ticket keys `UL-n` (KEY-01, D-01..D-05) and server-computed branch names (KEY-02, D-06)."""

from __future__ import annotations

import re

import pytest
from httpx import AsyncClient

from src.core.errors import UnprocessableError
from src.core.ticket_keys import (
    TICKET_KEY_PREFIX,
    branch_name,
    format_ticket_key,
    parse_ticket_ref,
)

from .conftest import _make_sub_lead


def _assert_code(r, status: int, code: str) -> None:
    assert r.status_code == status, r.text
    assert r.json()["code"] == code, r.text


async def _mk(client: AsyncClient, auth: dict, title: str = "Key ticket", **extra) -> dict:
    body = {"title": title, "area": "BACKEND", **extra}
    r = await client.post("/api/v1/tickets", json=body, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


# ── Parser ───────────────────────────────────────────────────────────────────


def test_prefix_and_format():
    assert TICKET_KEY_PREFIX == "UL"
    assert format_ticket_key(42) == "UL-42"


@pytest.mark.parametrize("value", ["UL-42", "ul-42", " UL-42 ", "42", "#42", 42, "Ul-42", "\t42\n"])
def test_parse_accepts(value):
    assert parse_ticket_ref(value) == 42


@pytest.mark.parametrize(
    "value",
    [
        "",
        "   ",
        "UL-",
        "UL-0",
        "0",
        "UL-" + chr(0x2212) + "1",  # U+2212 minus sign
        "UL--1",
        "-1",
        "UL-4.2",
        "UL-42x",
        "XX-42",
        "UL 42",
        "UL-99999999999999999999",
        "1234567890",
        "abc",
        "٤٢",  # Arabic-Indic 42
        "UL-٤٢",
        "#",
        0,
        -1,
        1_000_000_000,
        True,
        False,
    ],
)
def test_parse_rejects(value):
    with pytest.raises(UnprocessableError) as exc:
        parse_ticket_ref(value)
    assert exc.value.code == "invalid_ticket_key"
    assert exc.value.status_code == 422


# ── Branch names ─────────────────────────────────────────────────────────────

_BRANCH_RE = re.compile(r"^(feat|fix)/UL-[0-9]+(-[a-z0-9]+)*$")


def test_branch_cyrillic():
    assert branch_name(42, "Починить логин", "TASK") == "feat/UL-42-pochinit-login"


def test_branch_uppercase_cyrillic_and_special_letters():
    assert branch_name(7, "ЩЁЛКНУТЬ Юлу, ЖЁСТКО!", "FEATURE") == "feat/UL-7-shchelknut-yulu-zhestko"


def test_branch_mixed_case_punctuation():
    assert (
        branch_name(42, "Fix: Login (OAuth) -- crashes on Safari!!", "TASK")
        == "feat/UL-42-fix-login-oauth-crashes-on-safari"
    )


def test_branch_bug_prefix():
    assert branch_name(5, "Crash on save", "BUG") == "fix/UL-5-crash-on-save"


def test_branch_long_title_cut_on_dash():
    title = "Implement the weekly cycle carry over logic with history and badges everywhere"
    b = branch_name(42, title, "TASK")
    slug = b.removeprefix("feat/UL-42-")
    assert len(slug) <= 40
    assert not slug.startswith("-") and not slug.endswith("-")
    # Cut on a word boundary: every piece is a whole word of the title.
    assert all(w in title.lower().split() for w in slug.split("-"))
    assert _BRANCH_RE.match(b)


def test_branch_long_single_word_hard_cut():
    b = branch_name(1, "a" * 100, "TASK")
    assert b == "feat/UL-1-" + "a" * 40


def test_branch_all_emoji_is_bare_key():
    assert branch_name(42, "🚀🔥✨", "TASK") == "feat/UL-42"


def test_branch_punctuation_only_bug():
    assert branch_name(42, "!!! ??? ...", "BUG") == "fix/UL-42"


@pytest.mark.parametrize(
    "title",
    [
        "Починить логин",
        "Fix: Login (OAuth)",
        "🚀",
        "$(rm -rf /); `echo pwned` && ls | cat > x",
        "Café résumé naïve",
        "日本語のタイトル",
        "a" * 500,
        "---",
        "UL-42 depends on UL-41",
        "Tab\tand\nnewline",
        "quote ' and \" double",
    ],
)
@pytest.mark.parametrize("type_", ["BUG", "FEATURE", "TASK", "IDEA"])
def test_branch_is_shell_safe(title, type_):
    b = branch_name(42, title, type_)
    assert _BRANCH_RE.match(b), b
    assert b.startswith("fix/" if type_ == "BUG" else "feat/")


# ── REST ─────────────────────────────────────────────────────────────────────


async def test_get_by_key_variants_return_same_body(client: AsyncClient, alice_auth):
    t = await _mk(client, alice_auth, "Починить логин")
    tid = t["id"]
    assert t["key"] == f"UL-{tid}"
    assert t["branch_name"] == f"feat/UL-{tid}-pochinit-login"
    bodies = []
    for ref in (f"UL-{tid}", f"ul-{tid}", str(tid)):
        r = await client.get(f"/api/v1/tickets/{ref}", headers=alice_auth)
        assert r.status_code == 200, r.text
        bodies.append(r.json())
    assert bodies[0] == bodies[1] == bodies[2]
    assert bodies[0]["key"] == f"UL-{tid}"
    assert bodies[0]["branch_name"] == f"feat/UL-{tid}-pochinit-login"


async def test_patch_by_key(client: AsyncClient, alice_auth):
    t = await _mk(client, alice_auth)
    r = await client.patch(
        f"/api/v1/tickets/UL-{t['id']}", json={"type": "BUG"}, headers=alice_auth
    )
    assert r.status_code == 200, r.text
    assert r.json()["type"] == "BUG"
    assert r.json()["branch_name"].startswith(f"fix/UL-{t['id']}")


async def test_events_watch_by_key(client: AsyncClient, alice_auth, bob_auth):
    t = await _mk(client, alice_auth)
    r = await client.get(f"/api/v1/tickets/UL-{t['id']}/events", headers=alice_auth)
    assert r.status_code == 200, r.text
    assert r.json()[0]["kind"] == "CREATE"
    assert (
        await client.post(f"/api/v1/tickets/UL-{t['id']}/watch", headers=bob_auth)
    ).status_code == 204
    r = await client.get(f"/api/v1/tickets/UL-{t['id']}/watchers", headers=alice_auth)
    assert len(r.json()) == 2
    assert (
        await client.delete(f"/api/v1/tickets/ul-{t['id']}/watch", headers=bob_auth)
    ).status_code == 204
    r = await client.get(f"/api/v1/tickets/{t['id']}/watchers", headers=alice_auth)
    assert len(r.json()) == 1
    r = await client.get(f"/api/v1/tickets/UL-{t['id']}/attachments", headers=alice_auth)
    assert r.status_code == 200 and r.json() == []


async def test_delete_by_key(client: AsyncClient, alice_auth):
    t = await _mk(client, alice_auth)
    r = await client.delete(f"/api/v1/tickets/UL-{t['id']}", headers=alice_auth)
    assert r.status_code == 204
    _assert_code(
        await client.get(f"/api/v1/tickets/UL-{t['id']}", headers=alice_auth), 404, "not_found"
    )


# Every ticket-ref route, for both the malformed-key (422) and the missing-ticket (404) contract.
REF_ROUTES = (
    ("GET", ""),
    ("PATCH", ""),
    ("DELETE", ""),
    ("GET", "/events"),
    ("GET", "/watchers"),
    ("GET", "/attachments"),
    ("POST", "/watch"),
    ("DELETE", "/watch"),
    ("GET", "/comments"),
    ("POST", "/take"),
)


@pytest.mark.parametrize(
    "ref", ["abc", "UL-0", "UL-99999999999999999999", "XX-1", "%D9%A4%D9%A2", "UL-4.2"]
)
async def test_malformed_ref_is_422(client: AsyncClient, alice_auth, ref):
    for method, suffix in REF_ROUTES:
        kwargs = {"json": {"title": "x"}} if method == "PATCH" else {}
        r = await client.request(
            method, f"/api/v1/tickets/{ref}{suffix}", headers=alice_auth, **kwargs
        )
        _assert_code(r, 422, "invalid_ticket_key")


async def test_too_long_ref_is_422_not_500(client: AsyncClient, alice_auth):
    r = await client.get("/api/v1/tickets/" + "9" * 40, headers=alice_auth)
    _assert_code(r, 422, "invalid_ticket_key")  # WR-API-01: the parser's code, not a bare 422


async def test_missing_ticket_is_404_not_found(client: AsyncClient, alice_auth):
    # WR-API-04: /watchers, /attachments and DELETE /watch used to answer 200 [] / 204 here.
    for method, suffix in REF_ROUTES:
        kwargs = {"json": {"title": "x"}} if method == "PATCH" else {}
        r = await client.request(
            method, f"/api/v1/tickets/UL-99999{suffix}", headers=alice_auth, **kwargs
        )
        assert (method, suffix, r.status_code) == (method, suffix, 404), r.text
        _assert_code(r, 404, "not_found")
        assert "UL-99999" in r.json()["detail"]


async def test_existing_ticket_ref_routes_still_answer(client: AsyncClient, alice_auth):
    t = await _mk(client, alice_auth)
    base = f"/api/v1/tickets/{t['key']}"
    assert (await client.get(f"{base}/watchers", headers=alice_auth)).status_code == 200
    assert (await client.get(f"{base}/attachments", headers=alice_auth)).json() == []
    assert (await client.delete(f"{base}/watch", headers=alice_auth)).status_code == 204
    assert (await client.get(f"{base}/watchers", headers=alice_auth)).json() == []


async def test_bulk_route_still_wins(client: AsyncClient, alice_auth):
    t = await _mk(client, alice_auth)
    r = await client.patch(
        "/api/v1/tickets/bulk",
        json={"items": [{"id": t["id"], "priority": "HIGH"}]},
        headers=alice_auth,
    )
    assert r.status_code == 200, r.text
    assert r.json()["updated"] == 1


async def test_list_and_dashboard_carry_key(client: AsyncClient, alice, alice_auth):
    t = await _mk(client, alice_auth, "Dash", assignees=[alice.id])
    r = await client.get("/api/v1/tickets", headers=alice_auth)
    item = r.json()["items"][0]
    assert item["key"] == f"UL-{t['id']}"
    assert item["branch_name"] == f"feat/UL-{t['id']}-dash"
    r = await client.get("/api/v1/dashboard", headers=alice_auth)
    mine = r.json()["my_open_tickets"]
    assert [x["key"] for x in mine] == [f"UL-{t['id']}"]
    assert mine[0]["branch_name"] == f"feat/UL-{t['id']}-dash"


# ── Comments, events, notifications, search (D-03, D-04, D-05) ───────────────


async def test_comments_by_key(client: AsyncClient, alice_auth):
    t = await _mk(client, alice_auth)
    r = await client.post(
        f"/api/v1/tickets/UL-{t['id']}/comments", json={"body_md": "hello"}, headers=alice_auth
    )
    assert r.status_code == 201, r.text
    for ref in (f"UL-{t['id']}", f"ul-{t['id']}", str(t["id"])):
        r = await client.get(f"/api/v1/tickets/{ref}/comments", headers=alice_auth)
        assert r.status_code == 200, r.text
        assert [c["body_md"] for c in r.json()] == ["hello"]
    _assert_code(
        await client.get("/api/v1/tickets/UL-99999/comments", headers=alice_auth), 404, "not_found"
    )
    _assert_code(
        await client.post(
            "/api/v1/tickets/UL-99999/comments", json={"body_md": "x"}, headers=alice_auth
        ),
        404,
        "not_found",
    )
    _assert_code(
        await client.get("/api/v1/tickets/abc/comments", headers=alice_auth),
        422,
        "invalid_ticket_key",
    )


async def test_missing_comment_is_404_with_code(client: AsyncClient, alice_auth):
    _assert_code(
        await client.patch("/api/v1/comments/99999", json={"body_md": "x"}, headers=alice_auth),
        404,
        "not_found",
    )
    _assert_code(
        await client.delete("/api/v1/comments/99999", headers=alice_auth), 404, "not_found"
    )


async def test_events_and_notifications_carry_ticket_key(
    client: AsyncClient, alice, alice_auth, bob, bob_auth
):
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(alice)
    t = await _mk(client, alice_auth, assignees=[bob.id])
    r = await client.get(f"/api/v1/tickets/UL-{t['id']}/events", headers=alice_auth)
    assert [e["ticket_key"] for e in r.json()] == [f"UL-{t['id']}"]
    r = await client.get("/api/v1/notifications", headers=bob_auth)
    assert r.status_code == 200, r.text
    assert r.json() and all(n["event"]["ticket_key"] == f"UL-{t['id']}" for n in r.json())


async def _search(client: AsyncClient, auth: dict, q: str) -> list[dict]:
    r = await client.get("/api/v1/search", params={"q": q}, headers=auth)
    assert r.status_code == 200, r.text
    return r.json()["items"]


async def test_search_exact_key_hit_first(client: AsyncClient, alice_auth):
    # Ticket A mentions ticket B's number, so the FTS also matches A for the bare number.
    b = await _mk(client, alice_auth, "Target ticket", body_md="the target")
    a = await _mk(client, alice_auth, f"Depends on {b['id']}", body_md=f"see {b['id']} and UL")
    await client.post(
        f"/api/v1/tickets/{b['id']}/comments",
        json={"body_md": f"comment on {b['id']}"},
        headers=alice_auth,
    )
    for q in (f"UL-{b['id']}", str(b["id"]), f"ul-{b['id']}", f"#{b['id']}"):
        items = await _search(client, alice_auth, q)
        assert items[0]["ticket_id"] == b["id"], (q, items)
        assert items[0]["exact"] is True
        assert items[0]["kind"] == "ticket"
        assert items[0]["ticket_key"] == f"UL-{b['id']}"
        assert items[0]["snippet"] == "Target ticket"
        ticket_hits_b = [h for h in items if h["kind"] == "ticket" and h["ticket_id"] == b["id"]]
        assert len(ticket_hits_b) == 1
        assert all(h["exact"] is False for h in items[1:])
        assert all(h["ticket_key"] == f"UL-{h['ticket_id']}" for h in items)
    # The bare number also finds A and B's comment through the FTS, after the exact hit.
    items = await _search(client, alice_auth, str(b["id"]))
    assert {h["ticket_id"] for h in items[1:] if h["kind"] == "ticket"} == {a["id"]}
    assert any(h["kind"] == "comment" and h["ticket_id"] == b["id"] for h in items)


async def test_search_ref_for_missing_ticket_adds_nothing(client: AsyncClient, alice_auth):
    await _mk(client, alice_auth, "Something")
    assert await _search(client, alice_auth, "UL-99999") == []


async def test_search_plain_text_has_no_exact_hit(client: AsyncClient, alice_auth):
    t = await _mk(client, alice_auth, "Kanban board")
    items = await _search(client, alice_auth, "kanban")
    assert [h["ticket_key"] for h in items] == [f"UL-{t['id']}"]
    assert items[0]["exact"] is False


async def test_search_exact_hit_respects_limit(client: AsyncClient, alice_auth):
    t = await _mk(client, alice_auth, "Alpha")
    r = await client.get(
        "/api/v1/search", params={"q": f"UL-{t['id']}", "limit": 1}, headers=alice_auth
    )
    assert [h["ticket_id"] for h in r.json()["items"]] == [t["id"]]
