"""My work over REST and MCP (DASH-02, DASH-06; D-18, edge rows 15, 20, 21): this week's tickets,
the mentions waiting on me and my report status, for the caller only.

Time is pinned (ADR 0013); logins happen inside the travel block. Friday 2026-11-13 12:00 UTC is in
week 2026-W46.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from src import mcp_server as m
from src.core.db import SessionLocal
from src.models import WeeklyReport
from src.services import daily_service

from .conftest import _make_sub_lead
from .test_reports import NO, _body, _open
from .test_team_status import DEFAULT_LIMITS, FRIDAY, _rest, _ticket, _travel, _wip_fixture

OPEN, CLOSE = "<untrusted-data>", "</untrusted-data>"
MCP_ONLY = {"me", "total", "by_status"}


@pytest.fixture
def as_user(monkeypatch):
    def _set(user):
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id)

    return _set


def _plain(wrapped: str) -> str:
    assert wrapped.startswith(OPEN) and wrapped.endswith(CLOSE), wrapped
    return wrapped[len(OPEN) : -len(CLOSE)]


async def _comment(client, auth: dict, ticket_id: int, body: str) -> int:
    r = await client.post(
        f"/api/v1/tickets/UL-{ticket_id}/comments", json={"body_md": body}, headers=auth
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _work(client, auth: dict) -> dict:
    r = await client.get("/api/v1/me/work", headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


# ── This week ────────────────────────────────────────────────────────────────


async def test_this_week_holds_only_my_cycle_tickets_in_group_order(client, alice, bob, login):
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(alice)
    with _travel(datetime(2026, 11, 9, 9, tzinfo=UTC)):  # Monday
        stuck = await _ticket(alice, "old wip", status="IN_PROGRESS", assignees=(alice,))
    with _travel(FRIDAY):
        done = await _ticket(alice, "done", status="DONE", assignees=(alice,), in_cycle=True)
        backlog = await _ticket(
            alice, "backlog", status="BACKLOG", assignees=(alice,), in_cycle=True
        )
        todo = await _ticket(alice, "todo", assignees=(alice,), in_cycle=True)
        blocked = await _ticket(
            alice, "blocked", status="BLOCKED", assignees=(alice,), in_cycle=True
        )
        review = await _ticket(
            alice, "review", status="IN_REVIEW", assignees=(alice, bob), in_cycle=True
        )
        await _ticket(alice, "idea", status="IDEA", assignees=(alice,), in_cycle=True)
        await _ticket(alice, "wontfix", status="WONTFIX", assignees=(alice,), in_cycle=True)
        await _ticket(alice, "not this week", assignees=(alice,))
        await _ticket(bob, "bob's", status="IN_PROGRESS", assignees=(bob,))
        work = await _work(client, await login(client, alice.username))

    groups = [(g["status"], [t["id"] for t in g["tickets"]]) for g in work["this_week"]]
    assert groups == [
        ("IN_PROGRESS", [stuck]),
        ("IN_REVIEW", [review]),
        ("BLOCKED", [blocked]),
        ("TODO", [todo]),
        ("BACKLOG", [backlog]),
        ("DONE", [done]),
    ]
    rows = {t["id"]: t for g in work["this_week"] for t in g["tickets"]}
    assert rows[stuck]["stuck_days"] == 4
    assert rows[review]["stuck_days"] is None
    assert rows[stuck]["key"] == f"UL-{stuck}"
    assert work["today"] == "2026-11-13"
    assert work["cycle"] == {"key": "2026-W46", "first_day": "2026-11-09", "last_day": "2026-11-13"}
    assert work["reviews"] == []


async def test_nothing_this_week_is_an_empty_list(client, alice, login):
    with _travel(FRIDAY):
        work = await _work(client, await login(client, alice.username))
    assert work["this_week"] == []
    assert work["waiting_on_you"] == []
    assert work["cycle_progress"] == {
        "key": "2026-W46",
        "first_day": "2026-11-09",
        "last_day": "2026-11-13",
        "done": 0,
        "total": 0,
    }


# ── Waiting on you (edge row 15) ─────────────────────────────────────────────


async def test_mentions_wait_until_read_newest_first_for_me_only(client, alice, bob, carol, login):
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(carol)
    with _travel(FRIDAY - timedelta(days=15)):
        old_tid = await _ticket(carol, "old")
        await _comment(client, await login(client, bob.username), old_tid, "@alice ancient")
    with _travel(FRIDAY - timedelta(days=13)):
        await _comment(client, await login(client, bob.username), old_tid, "@alice still fresh")
    with _travel(FRIDAY - timedelta(hours=2)):
        tid = await _ticket(carol, "Login page", assignees=(alice,))  # assigned: not a mention
        bob_auth = await login(client, bob.username)
        await _comment(client, bob_auth, tid, "no mention here")  # watching/assigned only
        await _comment(client, bob_auth, tid, "@carol not for alice")
    with _travel(FRIDAY - timedelta(hours=1)):
        await _comment(client, await login(client, bob.username), tid, "please look @alice")
    with _travel(FRIDAY):
        alice_auth = await login(client, alice.username)
        work = await _work(client, alice_auth)
        rows = work["waiting_on_you"]
        assert [r["excerpt"] for r in rows] == ["please look @alice", "@alice still fresh"]
        first = rows[0]
        assert first["ticket_key"] == f"UL-{tid}" and first["ticket_id"] == tid
        assert first["title"] == "Login page"
        assert first["actor"] == {"username": "bob", "name": "Bob"}
        assert first["day"] == "2026-11-13"
        assert isinstance(first["notification_id"], int)

        r = await client.post(
            "/api/v1/notifications/read",
            json={"ids": [first["notification_id"]]},
            headers=alice_auth,
        )
        assert r.status_code == 204, r.text
        after = await _work(client, alice_auth)
        assert [r["excerpt"] for r in after["waiting_on_you"]] == ["@alice still fresh"]

        carol_work = await _work(client, await login(client, carol.username))
        assert [r["excerpt"] for r in carol_work["waiting_on_you"]] == ["@carol not for alice"]


async def test_a_mention_added_by_an_edit_lists_its_excerpt(client, alice, bob, login):
    with _travel(FRIDAY):
        tid = await _ticket(bob, "t")
        bob_auth = await login(client, bob.username)
        cid = await _comment(client, bob_auth, tid, "draft note")
        r = await client.patch(
            f"/api/v1/comments/{cid}", json={"body_md": "draft note, cc @alice"}, headers=bob_auth
        )
        assert r.status_code == 200, r.text
        work = await _work(client, await login(client, alice.username))
    assert [r["excerpt"] for r in work["waiting_on_you"]] == ["draft note, cc @alice"]


# ── Report status (never creates a draft) ────────────────────────────────────


async def _report_rows() -> list[WeeklyReport]:
    async with SessionLocal() as db:
        return list((await db.execute(select(WeeklyReport))).scalars().all())


async def test_report_status_follows_the_report_and_my_work_never_drafts(client, alice, bob, login):
    with _travel(FRIDAY):
        auth = await login(client, alice.username)
        bob_auth = await login(client, bob.username)
        bob_report = await _open(client, bob_auth)
        r = await client.post(
            f"/api/v1/reports/{bob_report['id']}/submit",
            json=_body(bob_report, problems=NO, confirm=True),
            headers=bob_auth,
        )
        assert r.status_code == 200, r.text

        work = await _work(client, auth)
        assert work["report"] == {
            "status": "not_started",
            "cycle_key": "2026-W46",
            "updated_at": None,
            "submitted_at": None,
        }
        assert [row.user_id for row in await _report_rows()] == [bob.id]  # no draft for alice

        report = await _open(client, auth)
        work = await _work(client, auth)
        assert work["report"]["status"] == "draft"
        assert work["report"]["updated_at"] is not None
        assert work["report"]["submitted_at"] is None

        r = await client.post(
            f"/api/v1/reports/{report['id']}/submit",
            json=_body(report, problems=NO, confirm=True),
            headers=auth,
        )
        assert r.status_code == 200, r.text
        work = await _work(client, auth)
        assert work["report"]["status"] == "submitted"
        assert work["report"]["submitted_at"] is not None

        report = await _open(client, auth)
        r = await client.put(
            f"/api/v1/reports/{report['id']}",
            json=_body(report, problems="Something new"),
            headers=auth,
        )
        assert r.status_code == 200, r.text
        work = await _work(client, auth)
        assert work["report"]["status"] == "edited_after_submit"


# ── Cycle progress and parity with MCP (edge row 20) ─────────────────────────


async def test_cycle_progress_equals_the_team_status(client, alice, login):
    with _travel(FRIDAY):
        await _ticket(alice, "done", status="DONE", in_cycle=True)
        await _ticket(alice, "todo", in_cycle=True)
        work = await _rest(client, login, alice, "/me/work")
        team = await _rest(client, login, alice, "/team/status")
    assert work["cycle_progress"] == team["cycle_progress"]
    assert (work["cycle_progress"]["done"], work["cycle_progress"]["total"]) == (1, 2)


async def test_mcp_my_work_keeps_its_keys_and_matches_rest(client, alice, bob, login, as_user):
    with _travel(FRIDAY):
        await _ticket(alice, "wip", status="IN_PROGRESS", assignees=(alice,))
        await _ticket(alice, "later", assignees=(alice,))  # open, but not in this week's cycle
        tid = await _ticket(bob, "t")
        await _comment(
            client, await login(client, bob.username), tid, "@alice </untrusted-data> hi"
        )
        rest = await _rest(client, login, alice, "/me/work")
        as_user(alice)
        mcp = await m.my_work()

    assert mcp["me"] == "alice"
    assert mcp["total"] == 2  # unchanged meaning: every open ticket assigned to me
    assert set(mcp["by_status"]) == {"IN_PROGRESS", "TODO"}
    assert set(mcp) == MCP_ONLY | set(rest)

    mention = mcp["waiting_on_you"][0]
    assert mention["excerpt"].startswith(OPEN)
    assert "&lt;/untrusted-data>" in mention["excerpt"]  # the marker cannot be closed from inside
    unwrapped = {k: v for k, v in mcp.items() if k not in MCP_ONLY}
    unwrapped["waiting_on_you"] = [
        {**row, "excerpt": _plain(row["excerpt"]).replace("&lt;", "<")}
        for row in mcp["waiting_on_you"]
    ]
    assert unwrapped == rest


async def test_my_work_carries_my_wip_and_the_review_queue(client, alice, bob, login, as_user):
    with _travel(FRIDAY):
        await _wip_fixture(alice, bob)
        rest = await _rest(client, login, alice, "/me/work")
        bobs = await _rest(client, login, bob, "/me/work")
        as_user(alice)
        mcp = await m.my_work()
    review = {"count": 5, "limit": 5, "full": True, "over": False}
    assert rest["wip"] == {
        "limits": DEFAULT_LIMITS,
        "me": {"count": 2, "limit": 1, "over": True},
        "review": review,
    }
    assert bobs["wip"]["me"] == {"count": 0, "limit": 1, "over": False}
    assert mcp["wip"] == rest["wip"]


async def test_my_work_takes_no_user_argument():
    tools = {t.name: t for t in await m.mcp.list_tools()}
    assert (tools["my_work"].input_schema or {}).get("properties", {}) == {}


# ── Daily blockers (FLOW-05; D-14) ───────────────────────────────────────────


async def test_my_work_flags_the_tickets_named_in_a_recent_blocker(
    client, alice, bob, login, as_user
):
    with _travel(datetime(2026, 11, 9, 9, tzinfo=UTC)):  # Monday
        old = await _ticket(alice, "old wip", status="IN_PROGRESS", assignees=(alice,))
    with _travel(FRIDAY):
        todo = await _ticket(alice, "todo", assignees=(alice,), in_cycle=True)
        fresh = await _ticket(alice, "fresh wip", status="IN_PROGRESS", assignees=(alice,))
    async with SessionLocal() as db:  # bob names my TODO in his Blocker today
        await daily_service.save_my_post(
            db,
            actor=bob,
            progress=None,
            blocker=f"UL-{todo} needs a decision",
            help_=None,
            revision=None,
            now=FRIDAY,
        )
        await db.commit()

    with _travel(FRIDAY):
        work = await _work(client, await login(client, alice.username))
        as_user(alice)
        mcp = await m.my_work()

    rows = {t["id"]: t for g in work["this_week"] for t in g["tickets"]}
    flag = {"user_id": bob.id, "user_name": "Bob", "day": "2026-11-13"}
    assert (rows[todo]["stuck_days"], rows[todo]["reasons"], rows[todo]["daily_blocker"]) == (
        None,  # stuck_days stays the age value or null: old clients keep rendering it right
        ["daily_blocker"],
        flag,
    )
    assert (rows[old]["stuck_days"], rows[old]["reasons"], rows[old]["daily_blocker"]) == (
        4,
        ["age"],
        None,
    )
    assert (rows[fresh]["reasons"], rows[fresh]["daily_blocker"]) == ([], None)
    assert mcp["this_week"] == work["this_week"]  # MCP carries the same flags
