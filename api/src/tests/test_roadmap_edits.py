"""Roadmap phase edits over REST (Phase 5.2, 05.2-02: D-01, D-03, D-04, D-06, D-08, D-09, D-21;
RMAP-01, RMAP-03).

A lead edits a phase with the revision they loaded; an old revision is refused, so a concurrent
edit is never overwritten. A member is 403 on every write before any number parse or lookup.
"""

from __future__ import annotations

from httpx import AsyncClient
from sqlalchemy import select

from src.core.db import SessionLocal
from src.models import Phase, Ticket

BASE = "/api/v1"

PHASE_1 = {"num": "1", "title": "Фундамент — монорепо, CI", "area": "INFRA", "goal": "Цель"}


async def _create(client: AsyncClient, auth: dict, **body) -> dict:
    r = await client.post(f"{BASE}/phases", json=body, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


async def _patch(client: AsyncClient, auth: dict, num: str, **body):
    return await client.patch(f"{BASE}/phases/{num}", json=body, headers=auth)


async def _stored(num: str) -> Phase:
    async with SessionLocal() as db:
        return (await db.execute(select(Phase).where(Phase.num == num))).scalar_one()


# ── Task 1: the tracer ───────────────────────────────────────────────────────


async def test_tracer_lead_edits_with_revision_and_a_stale_edit_is_refused(
    client: AsyncClient, lead, lead_auth, member_auth
):
    await _create(client, lead_auth, **PHASE_1)
    edit = {"title": "Новое — a, b", "status": "IN_PROGRESS", "revision": 1}

    r = await _patch(client, lead_auth, "1", **edit)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["revision"] == 2
    assert body["theme"] == "Новое"
    assert body["scope"] == ["a", "b"]
    assert body["status"] == "IN_PROGRESS"
    assert body["closed_at"] is None
    assert body["goal"] == "Цель"
    stored = await _stored("1")
    assert stored.updated_by == lead.id
    assert stored.updated_at >= stored.created_at

    # The same edit based on revision 1 again: someone (here: the lead) changed it since.
    r = await _patch(client, lead_auth, "1", **{**edit, "title": "Другое — c"})
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "stale_phase"
    assert r.json()["revision"] == 2
    stored = await _stored("1")
    assert stored.title == "Новое — a, b"
    assert stored.revision == 2

    r = await _patch(client, member_auth, "1", title="Чужое — x", revision=2)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"
    assert (await _stored("1")).title == "Новое — a, b"


async def test_a_patch_without_revision_is_refused(client: AsyncClient, lead_auth):
    await _create(client, lead_auth, **PHASE_1)
    r = await _patch(client, lead_auth, "1", title="Новое — a")
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "revision_required"
    r = await _patch(client, lead_auth, "1", title="Новое — a", revision=None)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "revision_required"
    stored = await _stored("1")
    assert stored.title == PHASE_1["title"]
    assert stored.revision == 1


async def test_done_sets_closed_at_and_leaving_done_clears_it(client: AsyncClient, lead_auth):
    await _create(client, lead_auth, **PHASE_1)
    r = await _patch(client, lead_auth, "1", status="IN_PROGRESS", revision=1)
    assert r.status_code == 200, r.text
    assert r.json()["closed_at"] is None

    r = await _patch(client, lead_auth, "1", status="DONE", revision=2)
    assert r.status_code == 200, r.text
    assert r.json()["revision"] == 3
    assert r.json()["closed_at"] is not None

    r = await _patch(client, lead_auth, "1", status="TODO", revision=3)
    assert r.status_code == 200, r.text
    assert r.json()["revision"] == 4
    assert r.json()["closed_at"] is None


async def test_done_again_keeps_the_first_close_time(client: AsyncClient, lead_auth):
    await _create(client, lead_auth, **PHASE_1, status="DONE")
    closed = (await _stored("1")).closed_at
    assert closed is not None
    r = await _patch(client, lead_auth, "1", status="DONE", goal="Другая цель", revision=1)
    assert r.status_code == 200, r.text
    assert r.json()["revision"] == 2
    assert (await _stored("1")).closed_at == closed


async def test_a_patch_that_changes_nothing_keeps_the_revision(client: AsyncClient, lead_auth):
    created = await _create(client, lead_auth, **PHASE_1)
    r = await _patch(client, lead_auth, "1", goal="Цель", revision=1)
    assert r.status_code == 200, r.text
    assert r.json()["revision"] == 1
    # Normalised values count as equal: the stored goal is stripped, so is the patch's.
    r = await _patch(client, lead_auth, "1", goal="  Цель  ", title=PHASE_1["title"], revision=1)
    assert r.status_code == 200, r.text
    assert r.json()["revision"] == 1
    stored = await _stored("1")
    assert stored.revision == 1
    assert stored.updated_at == stored.created_at
    assert r.json()["updated_at"] == created["updated_at"]


async def test_a_patch_with_only_the_revision_writes_nothing(client: AsyncClient, lead_auth):
    await _create(client, lead_auth, **PHASE_1)
    r = await _patch(client, lead_auth, "1", revision=1)
    assert r.status_code == 200, r.text
    assert r.json()["revision"] == 1


async def test_a_stale_noop_is_still_refused(client: AsyncClient, lead_auth):
    await _create(client, lead_auth, **PHASE_1)
    r = await _patch(client, lead_auth, "1", goal="Цель", revision=7)
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "stale_phase"
    assert r.json()["revision"] == 1


async def test_every_field_can_be_edited(client: AsyncClient, lead_auth):
    await _create(client, lead_auth, **PHASE_1)
    r = await _patch(
        client,
        lead_auth,
        "1",
        area="BACKEND",
        goal="Новая цель",
        success_criteria=["один", " ", "два"],
        spec_labels=["spec:login", "spec:login"],
        schedule="  W3  ",
        optional=True,
        notes_md="# Заметки",
        revision=1,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["revision"] == 2
    assert body["area"] == "BACKEND"
    assert body["goal"] == "Новая цель"
    assert body["success_criteria"] == ["один", "два"]
    assert body["spec_labels"] == ["spec:login"]
    assert body["schedule"] == "W3"
    assert body["optional"] is True
    assert body["notes_md"] == "# Заметки"


async def test_an_edit_follows_the_create_limits(client: AsyncClient, lead_auth):
    await _create(client, lead_auth, **PHASE_1)
    cases = [
        ({"title": "Без разделителя"}, "invalid_phase_title", None),
        ({"title": None}, "invalid_phase_title", None),
        ({"goal": "g" * 4001}, "invalid_phase", "goal"),
        ({"area": "MOBILE"}, "invalid_phase", "area"),
        ({"status": "VERIFYING"}, "invalid_phase", "status"),
        ({"spec_labels": ["docs:x"]}, "invalid_spec_labels", None),
    ]
    for over, code, field in cases:
        r = await _patch(client, lead_auth, "1", **over, revision=1)
        assert r.status_code == 422, (over, r.text)
        assert r.json()["code"] == code, (over, r.json())
        if field is not None:
            assert r.json()["field"] == field
    assert (await _stored("1")).revision == 1


async def test_a_backlog_phase_stays_todo(client: AsyncClient, lead_auth):
    await _create(client, lead_auth, num="999.4", title="PWA", area="FRONTEND")
    r = await _patch(client, lead_auth, "999.4", status="IN_PROGRESS", revision=1)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_phase"
    assert r.json()["field"] == "status"
    # A backlog title is free text.
    r = await _patch(client, lead_auth, "999.4", title="Офлайн-режим", revision=1)
    assert r.status_code == 200, r.text
    assert r.json()["title"] == "Офлайн-режим"


async def test_done_with_open_tickets_is_allowed_and_never_automatic(
    client: AsyncClient, lead_auth
):
    await _create(client, lead_auth, **PHASE_1)
    r = await client.post(
        f"{BASE}/tickets", json={"title": "Open", "area": "BACKEND"}, headers=lead_auth
    )
    assert r.status_code == 201, r.text
    ticket_id = r.json()["id"]
    async with SessionLocal() as db:
        phase = (await db.execute(select(Phase).where(Phase.num == "1"))).scalar_one()
        ticket = await db.get(Ticket, ticket_id)
        ticket.phase_id = phase.id
        await db.commit()

    # Closing the ticket never moves the phase.
    r = await client.patch(
        f"{BASE}/tickets/{ticket_id}", json={"status": "DONE"}, headers=lead_auth
    )
    assert r.status_code == 200, r.text
    assert (await _stored("1")).status == "TODO"
    r = await client.patch(
        f"{BASE}/tickets/{ticket_id}", json={"status": "IN_PROGRESS"}, headers=lead_auth
    )
    assert r.status_code == 200, r.text

    r = await _patch(client, lead_auth, "1", status="DONE", revision=1)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "DONE"
    assert r.json()["progress"]["open_tickets"] == 1


async def test_an_unknown_or_malformed_number_is_404_or_422_for_a_lead(
    client: AsyncClient, lead_auth
):
    r = await _patch(client, lead_auth, "9.9", title="X — y", revision=1)
    assert r.status_code == 404, r.text
    assert r.json()["code"] == "not_found"
    r = await _patch(client, lead_auth, "5.02", title="X — y", revision=1)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_phase_num"


async def test_a_member_is_refused_before_any_check(client: AsyncClient, lead_auth, member_auth):
    await _create(client, lead_auth, **PHASE_1)
    for num, body in [
        ("1", {"title": "X — y", "revision": 1}),
        ("1", {"title": "Без разделителя"}),
        ("1", {"revision": 99}),
        ("5.02", {"title": "X — y", "revision": 1}),
        ("9.9", {"title": "X — y", "revision": 1}),
    ]:
        r = await _patch(client, member_auth, num, **body)
        assert r.status_code == 403, (num, body, r.text)
        assert r.json()["code"] == "forbidden"
    assert (await _stored("1")).revision == 1
