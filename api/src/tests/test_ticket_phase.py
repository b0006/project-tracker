"""Tickets in roadmap phases (Phase 5.2, 05.2-03: D-04, D-05, D-06, D-08, RMAP-02).

Any active member who may edit a ticket puts it in a phase or takes it out. Every real move writes
one `PHASE_CHANGE` event `{from, to}` with the phase numbers of the time, the ticket names its
phase on every row, and the phase lists the ticket and counts it in its progress.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

import pytest
import time_machine
from httpx import AsyncClient
from sqlalchemy import func, select

from src import mcp_server as m
from src.core.db import SessionLocal
from src.models import ActivityEvent, Cycle, Notification, Ticket, User
from src.services import roadmap_service, ticket_service

from .conftest import _make_sub_lead

BASE = "/api/v1"

PHASE_52 = {"num": "5.2", "title": "Roadmap — phases, tickets", "area": "TRACKER"}


async def _phase(client: AsyncClient, auth: dict, **body) -> dict:
    r = await client.post(f"{BASE}/phases", json=body, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


async def _ticket(client: AsyncClient, auth: dict, **body) -> dict:
    payload = {"title": "Phase probe", "area": "BACKEND", **body}
    r = await client.post(f"{BASE}/tickets", json=payload, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


async def _events(client: AsyncClient, auth: dict, key: str, kind: str = "PHASE_CHANGE") -> list:
    r = await client.get(f"{BASE}/tickets/{key}/events", headers=auth)
    assert r.status_code == 200, r.text
    return [e for e in r.json() if e["kind"] == kind]


# ── Task 1: the tracer ───────────────────────────────────────────────────────


async def test_tracer_member_puts_a_ticket_in_a_phase_and_the_phase_shows_it(
    client: AsyncClient, lead_auth, member_auth
):
    phase = await _phase(client, lead_auth, **PHASE_52)
    t = await _ticket(client, member_auth)
    assert t["phase"] is None

    r = await client.patch(
        f"{BASE}/tickets/{t['key']}", json={"phase_id": phase["id"]}, headers=member_auth
    )
    assert r.status_code == 200, r.text
    assert r.json()["phase"] == {"id": phase["id"], "num": "5.2", "title": PHASE_52["title"]}

    r = await client.get(f"{BASE}/tickets/{t['key']}/events", headers=member_auth)
    assert r.status_code == 200, r.text
    last = r.json()[-1]
    assert last["kind"] == "PHASE_CHANGE"
    assert last["payload_json"] == {"from": None, "to": "5.2"}
    assert len(await _events(client, member_auth, t["key"])) == 1

    r = await client.get(f"{BASE}/phases/5.2", headers=member_auth)
    assert r.status_code == 200, r.text
    detail = r.json()
    assert [x["key"] for x in detail["tickets"]] == [t["key"]]
    assert detail["tickets"][0]["phase"]["num"] == "5.2"
    assert detail["progress"]["total"] == 1


# ── Task 2: clearing, filtering, bulk edits and renumbers ───────────────────


async def _put(client: AsyncClient, auth: dict, key: str, phase_id: int | None):
    return await client.patch(f"{BASE}/tickets/{key}", json={"phase_id": phase_id}, headers=auth)


async def test_null_clears_the_phase_and_the_same_phase_twice_writes_one_event(
    client: AsyncClient, lead_auth, member_auth
):
    phase = await _phase(client, lead_auth, **PHASE_52)
    t = await _ticket(client, member_auth)
    for _ in range(2):
        r = await _put(client, member_auth, t["key"], phase["id"])
        assert r.status_code == 200, r.text
    assert len(await _events(client, member_auth, t["key"])) == 1

    r = await _put(client, member_auth, t["key"], None)
    assert r.status_code == 200, r.text
    assert r.json()["phase"] is None
    events = await _events(client, member_auth, t["key"])
    assert [e["payload_json"] for e in events] == [
        {"from": None, "to": "5.2"},
        {"from": "5.2", "to": None},
    ]

    # Already in no phase: a null again writes nothing.
    r = await _put(client, member_auth, t["key"], None)
    assert r.status_code == 200, r.text
    assert len(await _events(client, member_auth, t["key"])) == 2


async def test_an_unknown_phase_id_is_422_and_changes_nothing(
    client: AsyncClient, lead_auth, member_auth
):
    phase = await _phase(client, lead_auth, **PHASE_52)
    t = await _ticket(client, member_auth)
    await _put(client, member_auth, t["key"], phase["id"])

    r = await client.patch(
        f"{BASE}/tickets/{t['key']}",
        json={"phase_id": 999999, "title": "Renamed too"},
        headers=member_auth,
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "unknown_phases"
    assert r.json()["ids"] == [999999]

    r = await client.get(f"{BASE}/tickets/{t['key']}", headers=member_auth)
    assert r.json()["phase"]["num"] == "5.2"
    assert r.json()["title"] == "Phase probe"
    assert len(await _events(client, member_auth, t["key"])) == 1
    assert await _events(client, member_auth, t["key"], kind="EDIT") == []


async def test_a_phase_move_notifies_the_ordinary_edit_audience(
    client: AsyncClient, lead_auth, alice, alice_auth, bob, bob_auth, carol, carol_auth
):
    phase = await _phase(client, lead_auth, **PHASE_52)
    t = await _ticket(client, alice_auth, assignees=[alice.id])
    r = await client.post(f"{BASE}/tickets/{t['key']}/watch", headers=bob_auth)
    assert r.status_code == 204, r.text

    r = await _put(client, carol_auth, t["key"], phase["id"])
    assert r.status_code == 200, r.text

    async with SessionLocal() as db:
        rows = (
            await db.execute(
                select(Notification.user_id, Notification.reason)
                .join(ActivityEvent, ActivityEvent.id == Notification.event_id)
                .where(ActivityEvent.kind == "PHASE_CHANGE")
                .order_by(Notification.user_id)
            )
        ).all()
    assert [(uid, reason) for uid, reason in rows] == [
        (alice.id, "assigned"),
        (bob.id, "watching"),
    ]
    assert carol.id not in {uid for uid, _ in rows}


async def test_creating_in_a_phase_rings_each_bell_once(
    client: AsyncClient, lead_auth, alice, carol, carol_auth
):
    # The create-time PHASE_CHANGE is history only: the CREATE already told the audience.
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(carol)
    phase = await _phase(client, lead_auth, **PHASE_52)
    await _ticket(client, carol_auth, assignees=[alice.id], phase_id=phase["id"])
    async with SessionLocal() as db:
        reasons = (
            (
                await db.execute(
                    select(ActivityEvent.kind)
                    .join(Notification, Notification.event_id == ActivityEvent.id)
                    .where(Notification.user_id == alice.id)
                )
            )
            .scalars()
            .all()
        )
    assert reasons == ["CREATE"]


async def test_create_takes_a_phase_id(client: AsyncClient, lead_auth, member_auth):
    phase = await _phase(client, lead_auth, **PHASE_52)
    t = await _ticket(client, member_auth, phase_id=phase["id"])
    assert t["phase"] == {"id": phase["id"], "num": "5.2", "title": PHASE_52["title"]}
    r = await client.get(f"{BASE}/phases/5.2", headers=member_auth)
    assert [x["key"] for x in r.json()["tickets"]] == [t["key"]]
    # WR-03: one PHASE_CHANGE {from: null, to} right after the unchanged CREATE, so the history
    # names the phase the ticket started in.
    r = await client.get(f"{BASE}/tickets/{t['key']}/events", headers=member_auth)
    assert [(e["kind"], e["payload_json"]) for e in r.json()] == [
        ("CREATE", {"title": "Phase probe", "assignees": []}),
        ("PHASE_CHANGE", {"from": None, "to": "5.2"}),
    ]
    loose = await _ticket(client, member_auth, title="No phase")
    assert await _events(client, member_auth, loose["key"]) == []

    r = await client.post(
        f"{BASE}/tickets",
        json={"title": "Nowhere", "area": "BACKEND", "phase_id": 999999},
        headers=member_auth,
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "unknown_phases"
    assert r.json()["ids"] == [999999]
    async with SessionLocal() as db:
        assert (await db.execute(select(func.count()).select_from(Ticket))).scalar_one() == 2


async def test_bulk_patch_moves_each_ticket_with_one_event_each(
    client: AsyncClient, lead_auth, member_auth
):
    phase = await _phase(client, lead_auth, **PHASE_52)
    a = await _ticket(client, member_auth, title="A")
    b = await _ticket(client, member_auth, title="B")
    r = await client.patch(
        f"{BASE}/tickets/bulk",
        json={
            "items": [
                {"id": a["id"], "phase_id": phase["id"]},
                {"id": b["id"], "phase_id": phase["id"]},
            ]
        },
        headers=member_auth,
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"updated": 2, "not_found": []}
    for t in (a, b):
        events = await _events(client, member_auth, t["key"])
        assert [e["payload_json"] for e in events] == [{"from": None, "to": "5.2"}]
    r = await client.get(f"{BASE}/phases/5.2", headers=member_auth)
    assert r.json()["progress"]["total"] == 2


async def test_the_phase_filter_on_the_ticket_list(client: AsyncClient, lead_auth, member_auth):
    p52 = await _phase(client, lead_auth, **PHASE_52)
    p6 = await _phase(client, lead_auth, num="6", title="Next — x", area="TRACKER")
    in52 = await _ticket(client, member_auth, title="In 5.2", phase_id=p52["id"])
    in6 = await _ticket(client, member_auth, title="In 6", phase_id=p6["id"])
    loose = await _ticket(client, member_auth, title="Loose")

    async def keys(query: str) -> list[str]:
        r = await client.get(f"{BASE}/tickets{query}", headers=member_auth)
        assert r.status_code == 200, r.text
        return sorted(t["key"] for t in r.json()["items"])

    everything = sorted(t["key"] for t in (in52, in6, loose))
    assert await keys("") == everything
    assert await keys("?phase=") == everything
    assert await keys("?phase=5.2") == [in52["key"]]
    assert await keys("?phase=%205.2%20") == [in52["key"]]
    assert await keys("?phase=none") == [loose["key"]]
    assert await keys("?phase=NONE") == [loose["key"]]
    assert await keys("?phase=7.7") == []
    assert await keys("?phase=5.2&q=In&status=TODO") == [in52["key"]]

    r = await client.get(f"{BASE}/tickets?phase=5.2", headers=member_auth)
    assert r.json()["total"] == 1
    assert r.json()["items"][0]["phase"] == {
        "id": p52["id"],
        "num": "5.2",
        "title": PHASE_52["title"],
    }
    r = await client.get(f"{BASE}/tickets?phase=none", headers=member_auth)
    assert r.json()["items"][0]["phase"] is None

    for bad in ("5.02", "abc", "999"):
        r = await client.get(f"{BASE}/tickets?phase={bad}", headers=member_auth)
        assert r.status_code == 422, (bad, r.text)
        assert r.json()["code"] == "invalid_phase_num"


async def test_a_renumber_shows_at_once_and_history_keeps_the_old_number(
    client: AsyncClient, lead_auth, member_auth
):
    phase = await _phase(client, lead_auth, **PHASE_52)
    t = await _ticket(client, member_auth)
    await _put(client, member_auth, t["key"], phase["id"])

    r = await client.patch(
        f"{BASE}/phases/5.2", json={"num": "5.3", "revision": 1}, headers=lead_auth
    )
    assert r.status_code == 200, r.text

    r = await client.get(f"{BASE}/tickets/{t['key']}", headers=member_auth)
    assert r.json()["phase"] == {"id": phase["id"], "num": "5.3", "title": PHASE_52["title"]}
    r = await client.get(f"{BASE}/tickets?phase=5.3", headers=member_auth)
    assert [x["key"] for x in r.json()["items"]] == [t["key"]]
    assert (await client.get(f"{BASE}/tickets?phase=5.2", headers=member_auth)).json()[
        "items"
    ] == []
    events = await _events(client, member_auth, t["key"])
    assert [e["payload_json"] for e in events] == [{"from": None, "to": "5.2"}]

    r = await client.delete(f"{BASE}/phases/5.3", headers=lead_auth)
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "phase_has_tickets"
    assert r.json()["count"] == 1


async def test_done_tickets_never_change_the_phase_status(
    client: AsyncClient, lead_auth, member_auth
):
    phase = await _phase(client, lead_auth, **PHASE_52, status="IN_PROGRESS")
    tickets = [await _ticket(client, member_auth, phase_id=phase["id"]) for _ in range(2)]
    for t in tickets:
        r = await client.patch(
            f"{BASE}/tickets/{t['key']}", json={"status": "DONE"}, headers=member_auth
        )
        assert r.status_code == 200, r.text

    r = await client.get(f"{BASE}/phases/5.2", headers=member_auth)
    body = r.json()
    assert body["status"] == "IN_PROGRESS"
    assert body["progress"]["done"] == 2 and body["progress"]["total"] == 2
    assert body["closed_at"] is None


# ── Task 3: MCP ──────────────────────────────────────────────────────────────


@pytest.fixture
def as_user(monkeypatch):
    def _set(user):
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id)

    return _set


async def _phase_events(ticket_id: int) -> list[dict]:
    async with SessionLocal() as db:
        rows = (
            await db.execute(
                select(ActivityEvent.payload_json)
                .where(ActivityEvent.ticket_id == ticket_id, ActivityEvent.kind == "PHASE_CHANGE")
                .order_by(ActivityEvent.id)
            )
        ).scalars()
        return list(rows)


async def test_mcp_update_ticket_sets_and_clears_the_phase(
    client: AsyncClient, lead_auth, member, as_user
):
    await _phase(client, lead_auth, **PHASE_52)
    as_user(member)
    t = await m.create_ticket(title="MCP phase probe", area="BACKEND")
    assert t["phase"] is None

    out = await m.update_ticket(t["key"], phase="5.2")
    assert out["phase"] == "5.2"
    assert await _phase_events(t["id"]) == [{"from": None, "to": "5.2"}]

    out = await m.update_ticket(t["key"], phase=" 5.2 ")
    assert out["phase"] == "5.2"
    assert len(await _phase_events(t["id"])) == 1  # the same phase writes nothing

    out = await m.update_ticket(t["key"], phase="none")
    assert out["phase"] is None
    assert await _phase_events(t["id"]) == [
        {"from": None, "to": "5.2"},
        {"from": "5.2", "to": None},
    ]


# Phase "5" is seeded, so a coercion of the int 5 (or of True to 1) would succeed visibly (WR-04).
@pytest.mark.parametrize(
    ("value", "code"),
    [
        ("7.7", "unknown_phases"),
        (5.2, "invalid_phase_num"),
        ("5.02", "invalid_phase_num"),
        (5, "invalid_phase_num"),
        (True, "invalid_phase_num"),
        ("999", "invalid_phase_num"),
        ("", "invalid_phase_num"),
    ],
)
async def test_mcp_update_ticket_refuses_a_bad_phase(
    client: AsyncClient, lead_auth, member, as_user, value, code
):
    await _phase(client, lead_auth, **PHASE_52)
    await _phase(client, lead_auth, num="5", title="Каналы — каналы", area="FULLSTACK")
    as_user(member)
    t = await m.create_ticket(title="MCP phase probe", area="BACKEND")
    with pytest.raises(m.ToolError, match=re.escape(f"(code: {code})")):
        await m.update_ticket(t["key"], phase=value, title="Not renamed")
    got = await m.get_ticket(t["key"])
    assert got["phase"] is None
    assert "Not renamed" not in got["title"]
    assert await _phase_events(t["id"]) == []


async def test_mcp_create_ticket_in_a_phase(client: AsyncClient, lead_auth, member, as_user):
    await _phase(client, lead_auth, **PHASE_52)
    as_user(member)
    t = await m.create_ticket(title="Born in 5.2", area="BACKEND", phase="5.2")
    assert t["phase"] == "5.2"
    events = await _events(client, lead_auth, t["key"])
    assert [e["payload_json"] for e in events] == [{"from": None, "to": "5.2"}]
    loose = await m.create_ticket(title="Born loose", area="BACKEND")
    assert loose["phase"] is None
    r = await client.get(f"{BASE}/phases/5.2", headers=lead_auth)
    assert [x["key"] for x in r.json()["tickets"]] == [t["key"]]

    with pytest.raises(m.ToolError, match=re.escape("(code: unknown_phases)")):
        await m.create_ticket(title="Nowhere", area="BACKEND", phase="7.7")
    with pytest.raises(m.ToolError, match=re.escape("(code: invalid_phase_num)")):
        await m.create_ticket(title="Nowhere", area="BACKEND", phase=5.2)
    async with SessionLocal() as db:
        assert (await db.execute(select(func.count()).select_from(Ticket))).scalar_one() == 2


async def test_mcp_ticket_rows_carry_the_phase_and_search_rows_do_not(
    client: AsyncClient, lead_auth, member, as_user
):
    await _phase(client, lead_auth, **PHASE_52)
    as_user(member)
    inside = await m.create_ticket(title="Zebra inside", area="BACKEND", phase="5.2")
    loose = await m.create_ticket(title="Zebra loose", area="BACKEND")
    expected = {inside["key"]: "5.2", loose["key"]: None}

    listed = await m.list_tickets()
    assert {row["key"]: row["phase"] for row in listed["items"]} == expected
    board = await m.board()
    assert {row["key"]: row["phase"] for row in board["columns"]["TODO"]} == expected
    assert (await m.get_ticket(inside["key"]))["phase"] == "5.2"
    assert (await m.get_ticket(loose["key"]))["phase"] is None

    hits = [row for row in await m.search("Zebra", scope="tickets") if row["kind"] == "ticket"]
    assert {row["key"] for row in hits} == set(expected)
    assert all("phase" not in row for row in hits)


@pytest.mark.parametrize("value", [5.2, 5, True], ids=["float", "int", "bool"])
@pytest.mark.parametrize("tool", ["create_ticket", "update_ticket"])
async def test_mcp_phase_as_a_json_number_is_refused_over_the_protocol(
    client: AsyncClient, lead_auth, member, as_user, tool, value
):
    """Through the SDK's own argument validation too: a JSON number or boolean never reaches the
    parser as a phase, even with phase "5" there to be found by a coercion (WR-04)."""
    await _phase(client, lead_auth, **PHASE_52)
    await _phase(client, lead_auth, num="5", title="Каналы — каналы", area="FULLSTACK")
    as_user(member)
    t = await m.create_ticket(title="MCP phase probe", area="BACKEND")
    args = {"ticket": t["key"]} if tool == "update_ticket" else {"title": "X", "area": "QA"}
    with pytest.raises(Exception, match=re.escape("(code: invalid_phase_num)")):
        await m.mcp.call_tool(tool, {**args, "phase": value})
    assert await _phase_events(t["id"]) == []
    async with SessionLocal() as db:
        assert (await db.execute(select(func.count()).select_from(Ticket))).scalar_one() == 1


@pytest.mark.parametrize("kept", [None, "null"], ids=["null", "string-null"])
async def test_mcp_null_phase_leaves_it_unchanged_over_the_protocol(
    client: AsyncClient, lead_auth, member, as_user, kept
):
    """Round 2 WR-02: null (the SDK turns "null" into it) means "unchanged", like every sibling
    argument and the published `default: null`; a client that sends every property with null for
    the unused ones never clears the phase. Only the string 'none' clears (REST differs)."""
    await _phase(client, lead_auth, **PHASE_52)
    as_user(member)
    t = await m.create_ticket(title="MCP phase probe", area="BACKEND", phase="5.2")
    events = len(await _phase_events(t["id"]))

    await m.mcp.call_tool("update_ticket", {"ticket": t["key"], "title": "Renamed"})
    assert (await m.get_ticket(t["key"]))["phase"] == "5.2"  # absent: unchanged

    await m.mcp.call_tool("update_ticket", {"ticket": t["key"], "title": "X", "phase": kept})
    got = await m.get_ticket(t["key"])
    assert got["phase"] == "5.2" and "X" in got["title"]
    assert len(await _phase_events(t["id"])) == events  # no PHASE_CHANGE nobody asked for

    with pytest.raises(Exception, match="Nothing to change"):
        await m.mcp.call_tool("update_ticket", {"ticket": t["key"], "phase": kept})

    await m.mcp.call_tool("create_ticket", {"title": "Loose", "area": "QA", "phase": kept})
    async with SessionLocal() as db:
        loose = (await db.execute(select(Ticket).where(Ticket.title == "Loose"))).scalar_one()
        assert loose.phase_id is None


async def test_mcp_none_clears_the_phase_over_the_protocol(
    client: AsyncClient, lead_auth, member, as_user
):
    await _phase(client, lead_auth, **PHASE_52)
    as_user(member)
    t = await m.create_ticket(title="MCP phase probe", area="BACKEND", phase="5.2")

    await m.mcp.call_tool("update_ticket", {"ticket": t["key"], "phase": "none"})
    assert (await m.get_ticket(t["key"]))["phase"] is None
    assert (await _phase_events(t["id"]))[-1] == {"from": "5.2", "to": None}

    await m.mcp.call_tool("create_ticket", {"title": "Loose", "area": "QA", "phase": "none"})
    async with SessionLocal() as db:
        loose = (await db.execute(select(Ticket).where(Ticket.title == "Loose"))).scalar_one()
        assert loose.phase_id is None


async def test_mcp_phase_schema_still_defaults_to_null():
    tools = {t.name: t for t in await m.mcp.list_tools()}
    for name in ("create_ticket", "update_ticket"):
        prop = tools[name].input_schema["properties"]["phase"]
        assert prop["default"] is None
        assert prop["anyOf"] == [{"type": "string"}, {"type": "null"}]
        assert "phase" not in tools[name].input_schema.get("required", [])


# ── WR-01 (api-surface) / IN-03 (api-engine): the phase detail rolls the week forward ─


THURSDAY_W45 = datetime(2026, 11, 5, 9, tzinfo=UTC)
MONDAY_W46 = datetime(2026, 11, 8, 21, 0, 1, tzinfo=UTC)  # just after Monday 00:00 MSK


async def _started_ticket_in_last_week(lead) -> None:
    """Phase 5.2 with one IN_PROGRESS ticket, which joins the W45 cycle."""
    with time_machine.travel(THURSDAY_W45, tick=False):
        async with SessionLocal() as db:
            boss = await db.get(User, lead.id)
            phase = await roadmap_service.create_phase(db, actor=boss, data=dict(PHASE_52))
            await ticket_service.create_ticket(
                db,
                actor=boss,
                title="Started last week",
                body_md="",
                area="BACKEND",
                status="IN_PROGRESS",
                priority="MEDIUM",
                type="TASK",
                assignees=[],
                labels=[],
                due_date=None,
                phase_id=phase.id,
            )
            await db.commit()


async def _closed_weeks() -> list[str]:
    async with SessionLocal() as db:
        rows = await db.execute(select(Cycle).where(Cycle.status == "closed"))
        return [c.key for c in rows.scalars()]


async def test_rest_phase_detail_runs_the_lazy_close_and_commits(client: AsyncClient, lead, login):
    await _started_ticket_in_last_week(lead)
    with time_machine.travel(MONDAY_W46, tick=False):
        auth = await login(client, lead.username)
        r = await client.get(f"{BASE}/phases/5.2", headers=auth)
    assert r.status_code == 200, r.text
    row = r.json()["tickets"][0]
    assert (row["cycle_key"], row["carry_count"]) == ("2026-W46", 1)
    assert await _closed_weeks() == ["2026-W45"]  # committed, not rolled back


async def test_mcp_get_phase_runs_the_lazy_close_and_commits(lead, as_user):
    await _started_ticket_in_last_week(lead)
    with time_machine.travel(MONDAY_W46, tick=False):
        as_user(lead)
        out = await m.get_phase("5.2")
    row = out["tickets"][0]
    assert (row["cycle"], row["carry_count"]) == ("2026-W46", 1)
    assert await _closed_weeks() == ["2026-W45"]
