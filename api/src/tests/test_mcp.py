"""MCP server: tool behaviour (called directly, identity monkeypatched) and the HTTP
auth gate (real ASGI requests against /mcp)."""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from src import mcp_server as m
from src.core.db import SessionLocal
from src.core.security import generate_api_token
from src.models import ActivityEvent, ApiToken, Notification

from .conftest import _make_sub_lead, _mk_user


@pytest.fixture
async def alice():
    return await _mk_user("alice", "Alice")


@pytest.fixture
async def bob():
    return await _mk_user("bob", "Bob")


@pytest.fixture
def as_user(monkeypatch):
    """Act as the given user for subsequent tool calls."""

    def _set(user):
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id if user else None)

    return _set


async def test_no_identity_is_refused(as_user):
    as_user(None)
    with pytest.raises(m.ToolError, match="Not authenticated"):
        await m.whoami()


async def test_whoami_lists_values_and_teammates(as_user, alice, bob):
    as_user(alice)
    r = await m.whoami()
    assert r["me"]["username"] == "alice"
    assert {u["username"] for u in r["teammates"]} == {"alice", "bob"}
    assert "FRONTEND" in r["areas"] and "IN_REVIEW" in r["statuses"]


async def test_create_ticket_attributed_and_assigned_by_username(as_user, alice, bob):
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(alice)
    as_user(alice)
    t = await m.create_ticket(
        title="Login form",
        area="FRONTEND",
        assignees=["bob", "me"],
        labels=["auth"],
        body_md="Build it",
    )
    assert t["reporter"] == "alice"
    assert sorted(t["assignees"]) == ["alice", "bob"]
    assert t["url"].endswith(f"/tickets/UL-{t['id']}")
    # Same side effects as the REST API: a CREATE event and a notification for bob.
    async with SessionLocal() as db:
        kinds = (
            (await db.execute(select(ActivityEvent.kind).where(ActivityEvent.ticket_id == t["id"])))
            .scalars()
            .all()
        )
        assert "CREATE" in kinds
        notes = (
            (await db.execute(select(Notification).where(Notification.user_id == bob.id)))
            .scalars()
            .all()
        )
        assert len(notes) >= 1


async def test_create_ticket_validation_errors_are_readable(as_user, alice):
    as_user(alice)
    with pytest.raises(m.ToolError, match="area"):
        await m.create_ticket(title="x", area="NOPE")
    # A plain member naming anyone but themselves meets the assignment rule first (IN-01).
    with pytest.raises(m.ToolError, match=r"\(code: forbidden\)$"):
        await m.create_ticket(title="x", area="BACKEND", assignees=["zed"])
    as_user(await _mk_user("boss", "Boss", role="lead"))
    with pytest.raises(m.ToolError, match=r"Unknown user 'zed'.*alice"):
        await m.create_ticket(title="x", area="BACKEND", assignees=["zed"])


async def test_update_ticket_status_and_history(as_user, alice, bob):
    as_user(alice)
    t = await m.create_ticket(title="API pagination", area="BACKEND")
    as_user(bob)
    u = await m.update_ticket(t["id"], status="IN_PROGRESS", assignees=["me"])
    assert u["status"] == "IN_PROGRESS" and u["assignees"] == ["bob"]
    done = await m.update_ticket(t["id"], status="DONE")
    assert done["closed_at"] is not None
    hist = await m.ticket_history(t["id"])
    assert hist[0]["actor"] == "bob"
    assert {"STATUS_CHANGE", "ASSIGNEE_CHANGE", "CLOSE", "CREATE"} <= {h["kind"] for h in hist}


async def test_update_ticket_requires_a_field_and_valid_status(as_user, alice):
    as_user(alice)
    t = await m.create_ticket(title="t", area="QA")
    with pytest.raises(m.ToolError, match="Nothing to change"):
        await m.update_ticket(t["id"])
    with pytest.raises(m.ToolError, match="status"):
        await m.update_ticket(t["id"], status="FINISHED")
    with pytest.raises(m.ToolError, match="not found"):
        await m.update_ticket(99999, status="DONE")


async def test_my_work_board_and_list_filters(as_user, alice, bob):
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(alice)
    as_user(alice)
    a = await m.create_ticket(title="mine", area="FRONTEND", assignees=["me"], status="IN_PROGRESS")
    await m.create_ticket(title="bobs", area="BACKEND", assignees=["bob"], status="TODO")
    await m.create_ticket(title="closed", area="FRONTEND", assignees=["me"], status="DONE")

    mw = await m.my_work()
    assert mw["total"] == 1 and mw["by_status"]["IN_PROGRESS"][0]["id"] == a["id"]

    b = await m.board()
    assert b["counts"] == {"TODO": 1, "IN_PROGRESS": 1, "IN_REVIEW": 0, "BLOCKED": 0}
    assert (await m.board(assignee="bob"))["counts"]["TODO"] == 1

    assert (await m.list_tickets(view="archive"))["total"] == 1
    assert (await m.list_tickets(assignee="me"))["total"] == 2
    assert (await m.list_tickets(area="BACKEND"))["items"][0]["title"] == "bobs"
    with pytest.raises(m.ToolError, match="Unknown view"):
        await m.list_tickets(view="sprint")


async def test_comment_get_ticket_and_search(as_user, alice):
    as_user(alice)
    t = await m.create_ticket(title="Kanban drag and drop", area="FRONTEND", body_md="use dnd-kit")
    await m.add_comment(t["id"], "Remember keyboard accessibility")
    full = await m.get_ticket(t["id"])
    assert full["comments"][0]["author"] == "alice"
    assert [h["id"] for h in await m.search("kanban")] == [t["id"]]
    assert [h["id"] for h in await m.search("accessibility")] == [t["id"]]  # via comment
    assert await m.search("nonexistentword") == []
    with pytest.raises(m.ToolError, match="empty"):
        await m.add_comment(t["id"], "   ")


async def test_add_comment_has_the_rest_length_cap(as_user, alice):
    """T-03-16: the MCP comment path enforces the same 100 000-character cap as REST, so a
    mention-bearing body cannot be unbounded over MCP."""
    as_user(alice)
    t = await m.create_ticket(title="Cap", area="FRONTEND")
    with pytest.raises(m.ToolError, match="too long"):
        await m.add_comment(t["id"], "x" * 100_001)
    assert (await m.add_comment(t["id"], "x" * 100_000))["comment_id"]


# ── Ticket keys (KEY-01, D-05, D-24) ─────────────────────────────────────────


async def test_tools_accept_ticket_keys(as_user, alice):
    as_user(alice)
    t = await m.create_ticket(title="Починить логин", area="BACKEND")
    tid = t["id"]
    assert next(iter(t)) == "key" and t["key"] == f"UL-{tid}" and t["id"] == tid
    assert t["branch_name"] == f"feat/UL-{tid}-pochinit-login"
    a = await m.get_ticket(f"UL-{tid}")
    b = await m.get_ticket(tid)
    c = await m.get_ticket(f"ul-{tid}")
    assert a == b == c
    assert a["url"].endswith(f"/tickets/UL-{tid}")
    u = await m.update_ticket(f"UL-{tid}", priority="HIGH")
    assert u["priority"] == "HIGH" and u["key"] == f"UL-{tid}"
    added = await m.add_comment(f"#{tid}", "via key")
    assert added["key"] == f"UL-{tid}" and added["ticket_id"] == tid
    assert added["url"].endswith(f"/tickets/UL-{tid}")
    hist = await m.ticket_history(f"UL-{tid}")
    assert {"CREATE", "PRIORITY_CHANGE", "COMMENT_ADD"} <= {h["kind"] for h in hist}


async def test_bad_and_missing_keys_report_codes(as_user, alice):
    as_user(alice)
    for call in (
        lambda r: m.get_ticket(r),
        lambda r: m.update_ticket(r, status="DONE"),
        lambda r: m.add_comment(r, "x"),
        lambda r: m.ticket_history(r),
    ):
        with pytest.raises(m.ToolError, match=r"\(code: invalid_ticket_key\)"):
            await call("abc")
        with pytest.raises(m.ToolError, match=r"\(code: invalid_ticket_key\)"):
            await call(True)
        with pytest.raises(m.ToolError, match=r"not found.*\(code: not_found\)"):
            await call("UL-99999")


async def test_brief_rows_are_key_first(as_user, alice):
    as_user(alice)
    t = await m.create_ticket(title="Brief", area="QA", assignees=["me"])
    rows = (await m.list_tickets())["items"]
    assert list(rows[0])[:2] == ["key", "id"]
    assert rows[0]["key"] == f"UL-{t['id']}"
    assert rows[0]["url"].endswith(f"/tickets/UL-{t['id']}")
    assert (await m.my_work())["by_status"]["TODO"][0]["key"] == f"UL-{t['id']}"
    assert (await m.board())["columns"]["TODO"][0]["key"] == f"UL-{t['id']}"


async def test_search_tool_exact_key_first(as_user, alice):
    as_user(alice)
    target = await m.create_ticket(title="Target", area="QA")
    other = await m.create_ticket(title=f"Mentions {target['id']}", area="QA")
    for q in (f"UL-{target['id']}", str(target["id"])):
        hits = await m.search(q)
        assert hits[0]["key"] == f"UL-{target['id']}"
        assert [h["id"] for h in hits].count(target["id"]) == 1
    assert other["id"] in [h["id"] for h in await m.search(str(target["id"]))]
    assert await m.search("UL-99999") == []


async def test_whoami_names_key_format(as_user, alice):
    as_user(alice)
    assert "UL-42" in (await m.whoami())["ticket_key_format"]


# ── HTTP gate ────────────────────────────────────────────────────────────────

_INIT = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "pytest", "version": "0"},
    },
}
_HDRS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


async def _issue_token(user_id: int) -> str:
    raw, digest = generate_api_token()
    async with SessionLocal() as db:
        db.add(ApiToken(user_id=user_id, name="mcp", token_hash=digest))
        await db.commit()
    return raw


async def test_http_requires_token(client: AsyncClient):
    r = await client.post("/mcp/", json=_INIT, headers=_HDRS)
    assert r.status_code == 401
    r = await client.post(
        "/mcp/", json=_INIT, headers={**_HDRS, "Authorization": "Bearer skut_bogus"}
    )
    assert r.status_code == 401
    r = await client.post("/mcp/t/skut_bogus/", json=_INIT, headers=_HDRS)
    assert r.status_code == 401


async def test_http_valid_token_passes_auth(client: AsyncClient, alice):
    raw = await _issue_token(alice.id)
    # Without the lifespan-managed session manager the handler itself errors, but
    # anything other than 401/403 proves both auth forms were accepted.
    for path, hdrs in (
        ("/mcp/", {**_HDRS, "Authorization": f"Bearer {raw}"}),
        (f"/mcp/t/{raw}/", _HDRS),
    ):
        try:
            r = await client.post(path, json=_INIT, headers=hdrs)
            assert r.status_code not in (401, 403)
        except RuntimeError as e:  # "Task group is not initialized" = past the auth gate
            assert "initialized" in str(e).lower() or "task group" in str(e).lower()


# D-24: the final, flat, verb-named surface of phase 2.
TICKET_TOOLS = {
    "whoami",
    "my_work",
    "list_tickets",
    "get_ticket",
    "search",
    "board",
    "create_ticket",
    "update_ticket",
    "add_comment",
    "ticket_history",
}
CYCLE_TOOLS = {
    "cycle_status",
    "list_cycles",
    "cycle_history",
    "close_cycle",
    "take_ticket",
    "plan_cycle",
}
USER_TOOLS = {"set_user_role", "set_user_active"}
# Phase 3 (D-23 as amended by the research gate): the member's Friday report loop, and the lead's
# read-only team report. Phase 6 (D-22): the lead's confirmed post to the team Telegram chat.
REPORT_TOOLS = {"draft_weekly_report", "submit_weekly_report", "team_report", "post_team_report"}
# Phase 3 (D-13, D-19): the team read model; my_work is extended, not added.
TEAM_TOOLS = {"team_status", "spec_progress"}
# Phase 4 (D-25, D-29): a ticket's development status and the confirmed manual PR link.
GITHUB_TOOLS = {"ticket_dev_status", "link_pr"}
# Phase 5 (D-11, D-12): the docs tools, under the cap of 30 set by ADR 0019.
DOC_TOOLS = {"list_docs", "get_doc", "get_conventions", "save_doc"}
# Phase 5.2 (D-13, D-14): the read-only roadmap tools; phases are written in the web app only.
ROADMAP_TOOLS = {"roadmap", "list_phases", "get_phase"}
# Phase 5.3 (D-09, ADR 0022's 5.3 slot): the read-only ТЗ coverage; links ride on the ticket tools.
TZ_TOOLS = {"tz_coverage"}
# Phase 5.4 (D-17): the async daily, posted with a preview first and read for the team's day.
DAILY_TOOLS = {"post_daily", "team_daily"}
# Phase 7 (D-29, D-30): the read-only meeting calendar, the slot ADR 0025 adds (cap 37).
MEETING_TOOLS = {"upcoming_meetings"}
# ADR 0032: what can I take next, two read-only tools (cap 39).
NEXT_TOOLS = {"available_tickets", "suggest_next_tickets"}
ALL_TOOLS = (
    TICKET_TOOLS
    | CYCLE_TOOLS
    | USER_TOOLS
    | REPORT_TOOLS
    | TEAM_TOOLS
    | GITHUB_TOOLS
    | DOC_TOOLS
    | ROADMAP_TOOLS
    | TZ_TOOLS
    | DAILY_TOOLS
    | MEETING_TOOLS
    | NEXT_TOOLS
)
TOOLS_TAKING_A_TICKET = {
    "get_ticket",
    "update_ticket",
    "add_comment",
    "ticket_history",
    "take_ticket",
    "ticket_dev_status",
    "link_pr",
}


async def test_tool_names_are_exactly_the_locked_set_and_never_handle_passwords():
    """D-15: no MCP tool creates users or resets passwords (a temporary password must never pass
    through an AI provider). D-24 capped the flat tools at 25 (reached by Phase 4, D-29); ADR 0019
    (docs/adr/0019-mcp-tool-budget-30.md, D-12) raised the cap to 30 for the docs tools and leaves
    one slot for Phase 6. ADR 0022 (docs/adr/0022-mcp-tool-budget-36.md, 5.2 D-14) raised the cap
    to 36 and allocated the slots per phase; Phase 6 took its slot for post_team_report (D-22),
    5.3 (D-09) took one for `tz_coverage`, and ADR 0024 (docs/adr/0024-soft-wip-limits-async-daily.md)
    fills Phase 5.4's two slots, which reached the cap of 36. ADR 0025
    (docs/adr/0025-meeting-calendar.md, Phase 7 D-30) raised the cap to 37 for one read-only
    tool, `upcoming_meetings`: 37 of 37. ADR 0032 (docs/adr/0032-what-can-i-take-next.md) raised it
    to 39 for two read-only tools, `available_tickets` and `suggest_next_tickets`: 39 of 39, the cap.
    There is no MCP write tool for meetings or RSVPs. A new tool means updating this set and that
    budget on purpose (a new ADR)."""
    names = {t.name for t in await m.mcp.list_tools()}
    assert names == ALL_TOOLS
    assert len(names) == 39
    assert len(names) <= 39
    assert not any("create_user" in n or "reset_password" in n for n in names)


async def test_team_status_names_team_time_not_a_hardcoded_zone():
    """API-IN-07: `TEAM_TZ` is a deploy setting, so the description must not name a city."""
    tool = next(t for t in await m.mcp.list_tools() if t.name == "team_status")
    assert "TEAM_TZ" in (tool.description or "")
    assert "Moscow" not in (tool.description or "")


async def test_every_ticket_argument_takes_a_key_or_a_number():
    for tool in await m.mcp.list_tools():
        props = (tool.input_schema or {}).get("properties", {})
        assert "ticket_id" not in props, tool.name
        assert "action" not in props, tool.name
        if tool.name in TOOLS_TAKING_A_TICKET:
            assert "ticket" in props, tool.name
        if "ticket" in props:
            assert tool.name in TOOLS_TAKING_A_TICKET, tool.name
            types = {s.get("type") for s in props["ticket"].get("anyOf", [])}
            assert types == {"string", "integer"}, (tool.name, props["ticket"])


async def test_every_ticket_shaped_result_names_the_ticket_by_key(as_user, alice, monkeypatch):
    from datetime import UTC, datetime

    import time_machine

    from src.core.db import SessionLocal as Session
    from src.models import User

    async with Session() as db:  # plan_cycle is lead-only
        lead = await db.get(User, alice.id)
        lead.role = "lead"
        await db.commit()
    as_user(alice)
    with time_machine.travel(datetime(2026, 11, 12, 12, tzinfo=UTC), tick=False):
        created = await m.create_ticket(title="Keyed kanban", area="QA")
        free = await m.create_ticket(title="Free", area="QA")
        planned = await m.plan_cycle("current", add=[created["key"], free["key"]], apply=True)
        updated = await m.update_ticket(created["key"], status="IN_PROGRESS", assignees=["me"])
        taken = await m.take_ticket(free["key"])
        status = await m.cycle_status()
        history = await m.cycle_history("current")
        results = {
            "list_tickets": (await m.list_tickets())["items"],
            "my_work": [r for rows in (await m.my_work())["by_status"].values() for r in rows],
            "board": [r for rows in (await m.board())["columns"].values() for r in rows],
            # Doc rows (scope="all") are named by path; the key rule is for ticket rows.
            "search": [r for r in await m.search("kanban") if r["kind"] == "ticket"],
            "get_ticket": [await m.get_ticket(created["key"])],
            "create_ticket": [created, free],
            "update_ticket": [updated],
            "take_ticket": [taken],
            "cycle_status": status["tickets"] + status["unassigned"],
            "cycle_history": [r for g in ("planned", "added_mid_cycle") for r in history[g]],
            "plan_cycle": planned["items"],
        }
    for tool, rows in results.items():
        assert rows, tool
        for row in rows:
            assert row["key"].startswith("UL-"), (tool, row)
