"""Planning a week with a preview (CYC-02; D-18, D-19) and the IN_PROGRESS auto-add (CYC-04;
D-22), over the service and REST.

Time is pinned in every test (ADR 0013); REST tests log in inside the travel block.
"""

from __future__ import annotations

import asyncio
from datetime import datetime

import pytest
from sqlalchemy import func, select

from src import mcp_server as m
from src.core.db import SessionLocal
from src.core.errors import UnprocessableError
from src.core.security import hash_password
from src.models import ActivityEvent, Cycle, CycleTicket, Notification, Ticket, User
from src.services import cycle_service, ticket_service

from .test_cycles import THURSDAY_W45, THURSDAY_W46, _cycle_events, _rows, _seed, _travel

PLAN = "/api/v1/cycles/{}/plan"


async def _make(reporter: User, specs: list[tuple[str, str]], at: datetime) -> list[int]:
    """Tickets (title, status) outside every cycle, created through the service."""
    ids: list[int] = []
    with _travel(at):
        async with SessionLocal() as db:
            await cycle_service.ensure_current(db)
            for title, status in specs:
                t = await ticket_service.create_ticket(
                    db,
                    actor=reporter,
                    title=title,
                    body_md="",
                    area="BACKEND",
                    status=status,
                    priority="MEDIUM",
                    type="TASK",
                    assignees=[],
                    labels=[],
                    due_date=None,
                )
                ids.append(t.id)
            await db.commit()
    return ids


async def _db_counts() -> dict[str, int]:
    async with SessionLocal() as db:

        async def q(stmt) -> int:
            return (await db.execute(stmt)).scalar_one()

        return {
            "rows": await q(select(func.count()).select_from(CycleTicket)),
            "pointers": await q(
                select(func.count()).select_from(Ticket).where(Ticket.cycle_id.is_not(None))
            ),
            "events": await q(select(func.count()).select_from(ActivityEvent)),
        }


async def _cycle_key_of(ticket_id: int) -> str | None:
    async with SessionLocal() as db:
        t = await db.get(Ticket, ticket_id)
        assert t is not None
        if t.cycle_id is None:
            return None
        c = await db.get(Cycle, t.cycle_id)
        assert c is not None
        return c.key


def _actions(body: dict) -> list[tuple[str, str, str | None]]:
    return [(i["key"], i["action"], i["reason"]) for i in body["items"]]


# ── Preview, apply, idempotence ──────────────────────────────────────────────


async def test_preview_writes_nothing_and_apply_adds_once(client, login, lead):
    a, b = await _make(lead, [("A", "TODO"), ("B", "BACKLOG")], THURSDAY_W46)
    body = {"add": [f"UL-{a}", f"UL-{b}"], "remove": [], "apply": False}
    with _travel(THURSDAY_W46):
        auth = await login(client, lead.username)
        before = await _db_counts()
        preview = await client.post(PLAN.format("current"), json=body, headers=auth)
        assert preview.status_code == 200, preview.text
        assert _actions(preview.json()) == [(f"UL-{a}", "add", None), (f"UL-{b}", "add", None)]
        assert preview.json()["applied"] is False
        assert (preview.json()["added"], preview.json()["skipped"]) == (2, 0)
        assert preview.json()["items"][0]["title"] == "A"
        assert await _db_counts() == before

        applied = await client.post(
            PLAN.format("current"), json=body | {"apply": True}, headers=auth
        )
        assert applied.status_code == 200, applied.text
        assert applied.json()["items"] == preview.json()["items"]  # the preview is what applies
        assert applied.json()["applied"] is True
        after_apply = await _db_counts()

        again = await client.post(PLAN.format("current"), json=body | {"apply": True}, headers=auth)
        assert _actions(again.json()) == [
            (f"UL-{a}", "skip", "already_in_cycle"),
            (f"UL-{b}", "skip", "already_in_cycle"),
        ]
        assert await _db_counts() == after_apply
    for tid in (a, b):
        events = await _cycle_events(tid)
        assert [e.payload_json for e in events] == [
            {"from": None, "to": "2026-W46", "reason": "plan"}
        ]
        row = (await _rows(tid))["2026-W46"]
        assert row.added_mid_cycle is True and row.outcome is None


async def test_skip_reasons(client, login, lead):
    (in_week,) = await _seed(lead, [("In the week", "TODO", [])], THURSDAY_W46)
    done, outside = await _make(lead, [("Done", "DONE"), ("Outside", "TODO")], THURSDAY_W46)
    with _travel(THURSDAY_W46):
        auth = await login(client, lead.username)
        current = await client.post(
            PLAN.format("current"),
            json={"add": [f"UL-{done}", "UL-99999"], "remove": [f"UL-{outside}"]},
            headers=auth,
        )
        nxt = await client.post(PLAN.format("next"), json={"add": [f"UL-{in_week}"]}, headers=auth)
    assert current.status_code == 200, current.text
    assert _actions(current.json()) == [
        (f"UL-{done}", "skip", "ticket_closed"),
        ("UL-99999", "skip", "not_found"),
        (f"UL-{outside}", "skip", "not_in_cycle"),
    ]
    missing = current.json()["items"][1]
    assert (missing["ticket_id"], missing["title"]) == (None, None)
    assert current.json()["skipped"] == 3
    assert _actions(nxt.json()) == [(f"UL-{in_week}", "skip", "in_current_cycle")]


async def test_invalid_plans_are_422(client, login, lead):
    (a,) = await _make(lead, [("A", "TODO")], THURSDAY_W46)
    with _travel(THURSDAY_W46):
        auth = await login(client, lead.username)
        bad = await client.post(PLAN.format("current"), json={"add": ["abc"]}, headers=auth)
        both = await client.post(
            PLAN.format("current"), json={"add": [f"UL-{a}"], "remove": [a]}, headers=auth
        )
        big = await client.post(
            PLAN.format("current"), json={"add": list(range(1, 202))}, headers=auth
        )
    assert (bad.status_code, bad.json()["code"]) == (422, "invalid_ticket_key")
    assert (both.status_code, both.json()["code"]) == (422, "invalid_plan")
    # WR-API-01: the 200 cap is the service's `invalid_plan`, the same code MCP gets.
    assert (big.status_code, big.json()["code"]) == (422, "invalid_plan"), big.text


async def test_service_caps_each_list_at_200(lead):
    with _travel(THURSDAY_W46):
        async with SessionLocal() as db:
            with pytest.raises(UnprocessableError) as caught:
                await cycle_service.plan_cycle(
                    db,
                    actor=lead,
                    cycle_ref="current",
                    add=list(range(1, 202)),
                    remove=[],
                    apply=False,
                )
    assert caught.value.code == "invalid_plan"


async def test_plan_next_closed_and_far_weeks(client, login, lead):
    await _seed(lead, [("Last week", "DONE", [])], THURSDAY_W45)  # W45 exists, closes later
    (a,) = await _make(lead, [("A", "TODO")], THURSDAY_W46)
    with _travel(THURSDAY_W46):
        auth = await login(client, lead.username)
        nxt = await client.post(
            PLAN.format("next"), json={"add": [f"UL-{a}"], "apply": True}, headers=auth
        )
        closed = await client.post(PLAN.format("2026-W45"), json={"add": [a]}, headers=auth)
        far = await client.post(PLAN.format("2026-W48"), json={"add": [a]}, headers=auth)
    assert nxt.status_code == 200, nxt.text
    assert nxt.json()["cycle"]["key"] == "2026-W47"
    assert (await _rows(a))["2026-W47"].added_mid_cycle is False
    assert await _cycle_key_of(a) == "2026-W47"
    assert (closed.status_code, closed.json()["code"]) == (409, "cycle_read_only")
    assert (far.status_code, far.json()["code"]) == (404, "not_found")


async def test_remove_then_readd(client, login, lead):
    (a,) = await _seed(lead, [("A", "TODO", [])], THURSDAY_W46)
    with _travel(THURSDAY_W46):
        auth = await login(client, lead.username)
        r = await client.post(
            PLAN.format("current"), json={"remove": [f"UL-{a}"], "apply": True}, headers=auth
        )
        assert _actions(r.json()) == [(f"UL-{a}", "remove", None)]
        assert r.json()["removed"] == 1
        assert await _cycle_key_of(a) is None
        row = (await _rows(a))["2026-W46"]
        assert row.outcome == "removed" and row.removed_at is not None

        back = await client.post(
            PLAN.format("current"), json={"add": [f"UL-{a}"], "apply": True}, headers=auth
        )
        assert _actions(back.json()) == [(f"UL-{a}", "add", None)]
    row = (await _rows(a))["2026-W46"]
    assert row.outcome is None and row.removed_at is None
    assert await _cycle_key_of(a) == "2026-W46"


async def test_a_reopened_ticket_of_a_closed_week_can_be_planned(client, login, lead):
    (a,) = await _seed(lead, [("Shipped", "DONE", [])], THURSDAY_W45)
    with _travel(THURSDAY_W46):
        async with SessionLocal() as db:  # W45 closes lazily; the DONE ticket stays there
            await cycle_service.ensure_current(db)
            t = await db.get(Ticket, a)
            await ticket_service.update_ticket(db, actor=lead, ticket=t, patch={"status": "TODO"})
            await db.commit()
        assert await _cycle_key_of(a) == "2026-W45"
        auth = await login(client, lead.username)
        r = await client.post(
            PLAN.format("current"), json={"add": [f"UL-{a}"], "apply": True}, headers=auth
        )
    assert _actions(r.json()) == [(f"UL-{a}", "add", None)]
    assert await _cycle_key_of(a) == "2026-W46"
    assert (await _rows(a))["2026-W45"].outcome == "done"  # the old week's history is kept


async def test_planning_current_moves_a_ticket_out_of_next_week(client, login, lead):
    (a,) = await _make(lead, [("A", "TODO")], THURSDAY_W46)
    with _travel(THURSDAY_W46):
        auth = await login(client, lead.username)
        await client.post(PLAN.format("next"), json={"add": [a], "apply": True}, headers=auth)
        r = await client.post(
            PLAN.format("current"), json={"add": [a], "apply": True}, headers=auth
        )
    assert _actions(r.json()) == [(f"UL-{a}", "add", None)]
    rows = await _rows(a)
    assert rows["2026-W47"].outcome == "removed" and rows["2026-W46"].outcome is None


async def test_member_cannot_plan(client, login, member):
    with _travel(THURSDAY_W46):
        auth = await login(client, member.username)
        for path, body in (
            (PLAN.format("current"), {"add": ["abc"]}),
            (PLAN.format("abc"), {"add": [], "apply": True}),
            (PLAN.format("current"), {"add": ["UL-99999"], "apply": True}),
        ):
            r = await client.post(path, json=body, headers=auth)
            assert (r.status_code, r.json()["code"]) == (403, "forbidden"), r.text


async def test_two_concurrent_applies_both_land(file_db):
    first, second = file_db
    async with first() as db:
        lead = User(username="lead", name="Lead", password_hash=hash_password("x"), role="lead")
        db.add(lead)
        await db.flush()
        ids = []
        for title in ("One", "Two"):
            t = await ticket_service.create_ticket(
                db,
                actor=lead,
                title=title,
                body_md="",
                area="BACKEND",
                status="TODO",
                priority="MEDIUM",
                type="TASK",
                assignees=[],
                labels=[],
                due_date=None,
            )
            ids.append(t.id)
        await db.commit()

    async def _apply(maker, ticket_id: int) -> None:
        async with maker() as db:
            await cycle_service.plan_cycle(
                db,
                actor=lead,
                cycle_ref="current",
                add=[ticket_id],
                remove=[],
                apply=True,
                now=THURSDAY_W46,
            )
            await db.commit()

    await asyncio.gather(_apply(first, ids[0]), _apply(second, ids[1]))
    async with first() as db:
        pointers = (
            (await db.execute(select(Ticket.cycle_id).where(Ticket.id.in_(ids)))).scalars().all()
        )
        cycles = (await db.execute(select(Cycle))).scalars().all()
    assert len(cycles) == 1 and cycles[0].key == "2026-W46"
    assert pointers == [cycles[0].id, cycles[0].id]


# ── Auto-add on IN_PROGRESS (D-22) ───────────────────────────────────────────


async def _cycle_change_notifications(ticket_id: int) -> int:
    async with SessionLocal() as db:
        return (
            await db.execute(
                select(func.count())
                .select_from(Notification)
                .join(ActivityEvent, ActivityEvent.id == Notification.event_id)
                .where(ActivityEvent.ticket_id == ticket_id, ActivityEvent.kind == "CYCLE_CHANGE")
            )
        ).scalar_one()


async def test_patch_to_in_progress_adds_the_ticket_to_the_week(client, login, lead, alice):
    (a,) = await _make(lead, [("A", "TODO")], THURSDAY_W46)
    with _travel(THURSDAY_W46):
        auth = await login(client, alice.username)
        r = await client.patch(
            f"/api/v1/tickets/UL-{a}", json={"status": "IN_PROGRESS"}, headers=auth
        )
    assert r.status_code == 200, r.text
    assert await _cycle_key_of(a) == "2026-W46"
    assert [e.payload_json for e in await _cycle_events(a)] == [
        {"from": None, "to": "2026-W46", "reason": "auto_add"}
    ]
    assert (await _rows(a))["2026-W46"].added_mid_cycle is True
    assert await _cycle_change_notifications(a) == 0  # only the STATUS_CHANGE fans out


async def test_bulk_mcp_and_create_paths_auto_add(client, login, lead, alice, monkeypatch):
    bulk_id, mcp_id = await _make(lead, [("Bulk", "TODO"), ("Mcp", "BACKLOG")], THURSDAY_W46)
    monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: alice.id)
    with _travel(THURSDAY_W46):
        auth = await login(client, alice.username)
        r = await client.patch(
            "/api/v1/tickets/bulk",
            json={"items": [{"id": bulk_id, "status": "IN_PROGRESS"}]},
            headers=auth,
        )
        assert r.status_code == 200, r.text
        await m.update_ticket(f"UL-{mcp_id}", status="IN_PROGRESS")
        created = await client.post(
            "/api/v1/tickets",
            json={"title": "Started", "area": "BACKEND", "status": "IN_PROGRESS"},
            headers=auth,
        )
        assert created.status_code == 201, created.text
        via_mcp = await m.create_ticket(title="Started too", area="QA", status="IN_PROGRESS")
    for tid in (bulk_id, mcp_id, created.json()["id"], via_mcp["id"]):
        assert await _cycle_key_of(tid) == "2026-W46", tid
        assert [e.payload_json["reason"] for e in await _cycle_events(tid)] == ["auto_add"]
        assert (await _rows(tid))["2026-W46"].added_mid_cycle is True


async def test_no_auto_add_when_already_in_the_week_or_for_other_statuses(client, login, lead):
    (planned,) = await _seed(lead, [("Planned", "TODO", [])], THURSDAY_W46)
    review, todo, blocked = await _make(
        lead, [("Review", "BACKLOG"), ("Todo", "BACKLOG"), ("Blocked", "BACKLOG")], THURSDAY_W46
    )
    (started,) = await _make(lead, [("Started", "IN_PROGRESS")], THURSDAY_W46)
    with _travel(THURSDAY_W46):
        auth = await login(client, lead.username)
        await client.patch(
            f"/api/v1/tickets/{planned}", json={"status": "IN_PROGRESS"}, headers=auth
        )
        for tid, status in ((review, "IN_REVIEW"), (todo, "TODO"), (blocked, "BLOCKED")):
            r = await client.patch(f"/api/v1/tickets/{tid}", json={"status": status}, headers=auth)
            assert r.status_code == 200, r.text
        # IN_PROGRESS → IN_PROGRESS is not a transition: take it out of the week, then re-send.
        await client.post(
            PLAN.format("current"), json={"remove": [started], "apply": True}, headers=auth
        )
        r = await client.patch(
            f"/api/v1/tickets/{started}", json={"status": "IN_PROGRESS"}, headers=auth
        )
        assert r.status_code == 200, r.text
    assert [e.payload_json["reason"] for e in await _cycle_events(planned)] == ["plan"]
    for tid in (review, todo, blocked):
        assert await _cycle_events(tid) == []
        assert await _cycle_key_of(tid) is None
    assert [e.payload_json["reason"] for e in await _cycle_events(started)] == ["auto_add", "plan"]
    assert await _cycle_key_of(started) is None


async def test_a_ticket_planned_for_next_week_joins_this_week_when_started(client, login, lead):
    (a,) = await _make(lead, [("A", "TODO")], THURSDAY_W46)
    with _travel(THURSDAY_W46):
        auth = await login(client, lead.username)
        await client.post(PLAN.format("next"), json={"add": [a], "apply": True}, headers=auth)
        await client.patch(f"/api/v1/tickets/{a}", json={"status": "IN_PROGRESS"}, headers=auth)
    assert await _cycle_key_of(a) == "2026-W46"
    rows = await _rows(a)
    assert rows["2026-W47"].outcome == "removed" and rows["2026-W47"].removed_at is not None
    assert rows["2026-W46"].outcome is None and rows["2026-W46"].added_mid_cycle is True
    assert [e.payload_json["reason"] for e in await _cycle_events(a)] == ["plan", "auto_add"]


async def test_auto_add_after_an_early_close_is_not_mid_cycle(client, login, lead):
    (a,) = await _make(lead, [("A", "TODO")], THURSDAY_W46)
    with _travel(THURSDAY_W46):
        auth = await login(client, lead.username)
        closed = await client.post(
            "/api/v1/cycles/current/close", json={"confirm": True}, headers=auth
        )
        assert closed.status_code == 200, closed.text
        await client.patch(f"/api/v1/tickets/{a}", json={"status": "IN_PROGRESS"}, headers=auth)
    assert await _cycle_key_of(a) == "2026-W47"
    assert (await _rows(a))["2026-W47"].added_mid_cycle is False
