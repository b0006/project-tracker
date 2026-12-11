"""Roadmap phases over REST (Phase 5.2, 05.2-01: D-01..D-10, RMAP-01, RMAP-03).

A lead adds phases; every active teammate reads the overview, the phase list and one phase with
its tickets. Numbers and titles follow `core/phase_nums.py`, every field limit comes back with
its own code, and a member's write is 403 before any check.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from src.core.db import SessionLocal
from src.models import Phase, PhaseLink, Ticket

BASE = "/api/v1"

PHASE_1 = {"num": "1", "title": "Фундамент — монорепо, CI", "area": "INFRA"}


async def _create(client: AsyncClient, auth: dict, **body) -> dict:
    r = await client.post(f"{BASE}/phases", json=body, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


# ── Task 1: the tracer ───────────────────────────────────────────────────────


async def test_tracer_lead_creates_a_phase_and_a_member_reads_the_roadmap(
    client: AsyncClient, lead_auth, member_auth
):
    created = await _create(client, lead_auth, **PHASE_1)
    assert created["num"] == "1"
    assert created["revision"] == 1
    assert created["theme"] == "Фундамент"
    assert created["scope"] == ["монорепо", "CI"]
    assert created["status"] == "TODO"
    assert created["is_backlog"] is False

    r = await client.get(f"{BASE}/roadmap", headers=member_auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["counts"] == {"TODO": 1, "IN_PROGRESS": 0, "DONE": 0, "backlog": 0}
    assert [p["num"] for p in body["open"]] == ["1"]
    row = body["open"][0]
    assert row["theme"] == "Фундамент"
    assert row["scope"] == ["монорепо", "CI"]
    assert row["ready"] is True
    assert row["depends_on"] == [] and row["blocks"] == []
    assert row["progress"] == {"done": 0, "total": 0, "open_tickets": 0, "by_status": {}}
    assert body["recently_closed"] == [] and body["backlog"] == []

    r = await client.get(f"{BASE}/phases/1", headers=member_auth)
    assert r.status_code == 200, r.text
    phase = r.json()
    assert phase["num"] == "1"
    assert phase["title"] == PHASE_1["title"]
    assert phase["revision"] == 1
    assert phase["tickets"] == []
    assert phase["goal"] == "" and phase["success_criteria"] == []

    r = await client.post(f"{BASE}/phases", json={**PHASE_1, "num": "2"}, headers=member_auth)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"


# ── Task 2: numbers, titles and field limits ─────────────────────────────────


# A numbered title of exactly `n` characters.
def _title(n: int) -> str:
    head = "T — "
    return head + "a" * (n - len(head))


def _labels(n: int) -> list[str]:
    return [f"spec:l{i}" for i in range(n)]


# (body over a fresh number, expected code, expected `field` or None)
INVALID_BODIES: list[tuple[dict, str, str | None]] = [
    ({"title": _title(201)}, "invalid_phase_title", None),
    ({"title": "Без разделителя"}, "invalid_phase_title", None),
    ({"title": "Тема - дефис"}, "invalid_phase_title", None),
    # WR-02: a backlog title is free text, but never blank.
    ({"num": "999.1", "title": "   "}, "invalid_phase_title", None),
    ({"num": "999.1", "title": ""}, "invalid_phase_title", None),
    ({"goal": "g" * 4001}, "invalid_phase", "goal"),
    ({"success_criteria": [f"c{i}" for i in range(21)]}, "invalid_phase", "success_criteria"),
    ({"success_criteria": ["c" * 501]}, "invalid_phase", "success_criteria"),
    ({"schedule": "s" * 101}, "invalid_phase", "schedule"),
    ({"notes_md": "n" * 4001}, "invalid_phase", "notes_md"),
    ({"area": "MOBILE"}, "invalid_phase", "area"),
    ({"status": "VERIFYING"}, "invalid_phase", "status"),
    ({"num": "999.4", "title": "PWA", "status": "DONE"}, "invalid_phase", "status"),
    ({"spec_labels": _labels(11)}, "invalid_spec_labels", None),
    ({"spec_labels": ["spec:Bad"]}, "invalid_spec_labels", None),
    ({"spec_labels": ["docs:x"]}, "invalid_spec_labels", None),
    ({"num": "05"}, "invalid_phase_num", None),
    ({"num": 5.2}, "invalid_phase_num", None),
    ({"num": 16}, "invalid_phase_num", None),
    ({"num": True}, "invalid_phase_num", None),
    ({"depends_on": ["7"]}, "unknown_phases", None),
    ({"depends_on": [5.1]}, "invalid_phase_num", None),
]


def _body(**over) -> dict:
    return {"num": "3", "title": "Тема — a, b", "area": "BACKEND", **over}


@pytest.mark.parametrize(("over", "code", "field"), INVALID_BODIES, ids=lambda x: repr(x)[:40])
async def test_an_invalid_phase_is_refused_with_its_code(
    client: AsyncClient, lead_auth, over: dict, code: str, field: str | None
):
    r = await client.post(f"{BASE}/phases", json=_body(**over), headers=lead_auth)
    assert r.status_code == 422, r.text
    body = r.json()
    assert body["code"] == code, body
    if field is not None:
        assert body["field"] == field, body
    r = await client.get(f"{BASE}/roadmap", headers=lead_auth)
    assert sum(r.json()["counts"].values()) == 0  # nothing was written


async def test_unknown_dependencies_are_named_in_number_order(client: AsyncClient, lead_auth):
    await _create(client, lead_auth, **PHASE_1)
    r = await client.post(
        f"{BASE}/phases", json=_body(depends_on=["7", "1", "2.10", "2.9"]), headers=lead_auth
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "unknown_phases"
    assert r.json()["nums"] == ["2.9", "2.10", "7"]


@pytest.mark.parametrize(
    "over",
    [
        {"title": _title(200)},
        {"goal": "g" * 4000},
        {"success_criteria": [f"c{i}" for i in range(20)]},
        {"success_criteria": ["c" * 500]},
        {"schedule": "s" * 100},
        {"notes_md": "n" * 4000},
        {"spec_labels": _labels(10)},
        {"status": "IN_PROGRESS"},
        {"num": "999.4", "title": "PWA — оффлайн, пуши", "status": "TODO"},
    ],
    ids=lambda x: repr(x)[:40],
)
async def test_values_at_the_limit_are_accepted(client: AsyncClient, lead_auth, over: dict):
    created = await _create(client, lead_auth, **_body(**over))
    for key, value in over.items():
        assert created[key] == value


async def test_a_backlog_title_is_free_text_even_with_the_separator(client: AsyncClient, lead_auth):
    created = await _create(client, lead_auth, num="999.4", title="PWA — оффлайн", area="FRONTEND")
    assert created["is_backlog"] is True
    assert created["theme"] is None and created["scope"] == []


async def test_spec_labels_are_deduplicated_in_order(client: AsyncClient, lead_auth):
    created = await _create(client, lead_auth, **_body(spec_labels=["spec:a", "spec:b", "spec:a"]))
    assert created["spec_labels"] == ["spec:a", "spec:b"]
    # Duplicates do not count against the cap of 10.
    created = await _create(client, lead_auth, **_body(num="4", spec_labels=_labels(10) * 2))
    assert created["spec_labels"] == _labels(10)


async def test_blank_success_criteria_are_dropped_before_counting(client: AsyncClient, lead_auth):
    criteria = [f"c{i}" for i in range(20)] + ["", "  "]
    created = await _create(client, lead_auth, **_body(success_criteria=criteria))
    assert created["success_criteria"] == [f"c{i}" for i in range(20)]


async def test_a_taken_number_is_409(client: AsyncClient, lead_auth):
    await _create(client, lead_auth, **PHASE_1)
    r = await client.post(f"{BASE}/phases", json={**PHASE_1, "title": "Ещё — x"}, headers=lead_auth)
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "phase_num_taken"


async def test_depends_on_is_stored_as_links_and_blocks_is_the_inverse(
    client: AsyncClient, lead_auth
):
    await _create(client, lead_auth, **PHASE_1)
    created = await _create(client, lead_auth, **_body(num="2", depends_on=["1", " 1 "]))
    assert created["depends_on"] == [{"num": "1", "title": PHASE_1["title"], "status": "TODO"}]
    assert created["ready"] is False
    r = await client.get(f"{BASE}/phases/1", headers=lead_auth)
    assert [b["num"] for b in r.json()["blocks"]] == ["2"]
    async with SessionLocal() as db:
        links = (await db.execute(select(PhaseLink.phase_id, PhaseLink.depends_on_id))).all()
    assert len(links) == 1


async def test_closed_at_is_set_only_when_created_done(client: AsyncClient, lead_auth):
    done = await _create(client, lead_auth, **_body(num="1", status="DONE"))
    assert done["closed_at"] is not None
    for i, status in enumerate(("TODO", "IN_PROGRESS"), start=2):
        created = await _create(client, lead_auth, **_body(num=str(i), status=status))
        assert created["closed_at"] is None


async def test_created_by_is_the_lead(client: AsyncClient, lead, lead_auth):
    await _create(client, lead_auth, **PHASE_1)
    async with SessionLocal() as db:
        phase = (await db.execute(select(Phase))).scalar_one()
    assert phase.created_by == lead.id and phase.updated_by == lead.id


async def test_a_member_is_refused_before_any_check(client: AsyncClient, lead_auth, member_auth):
    """Authorization before validation and existence (ADR 0010): every invalid body, a taken
    number and a 300-character title are all 403 `forbidden` for a member."""
    await _create(client, lead_auth, **PHASE_1)
    bodies = [_body(**over) for over, _, _ in INVALID_BODIES]
    bodies += [PHASE_1, _body(title="x" * 300), _body(num="05", title="x" * 300), _body()]
    for body in bodies:
        r = await client.post(f"{BASE}/phases", json=body, headers=member_auth)
        assert r.status_code == 403, (body, r.text)
        assert r.json()["code"] == "forbidden"


# ── Task 3: the read model ───────────────────────────────────────────────────


async def _seed_roadmap(client: AsyncClient, auth: dict) -> None:
    """1 DONE; 2 IN_PROGRESS on 1; 3 TODO on 1 and 2; 5.10 and 5.9 TODO (FULLSTACK); 999.10 and
    999.2 in the backlog."""
    await _create(
        client, auth, num="1", title="Фундамент — монорепо, CI", area="INFRA", status="DONE"
    )
    await _create(
        client,
        auth,
        num="2",
        title="Доска — колонки, фильтры",
        area="FRONTEND",
        status="IN_PROGRESS",
        depends_on=["1"],
    )
    await _create(
        client,
        auth,
        num="3",
        title="Файлы — загрузка, превью",
        area="BACKEND",
        depends_on=["1", "2"],
    )
    await _create(client, auth, num="5.10", title="Поиск — индекс, ранжирование", area="FULLSTACK")
    await _create(client, auth, num="5.9", title="Уведомления — колокол, почта", area="FULLSTACK")
    await _create(client, auth, num="999.10", title="PWA", area="FRONTEND", notes_md="Later.")
    await _create(client, auth, num="999.2", title="Тёмная тема", area="DESIGN", notes_md="Maybe.")


async def test_the_overview_counts_orders_and_links_the_phases(
    client: AsyncClient, lead_auth, member_auth
):
    await _seed_roadmap(client, lead_auth)
    r = await client.get(f"{BASE}/roadmap", headers=member_auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["counts"] == {"TODO": 3, "IN_PROGRESS": 1, "DONE": 1, "backlog": 2}
    assert [p["num"] for p in body["open"]] == ["2", "3", "5.9", "5.10"]
    rows = {p["num"]: p for p in body["open"]}
    assert rows["2"]["ready"] is True
    assert rows["3"]["ready"] is False
    assert [(d["num"], d["status"]) for d in rows["3"]["depends_on"]] == [
        ("1", "DONE"),
        ("2", "IN_PROGRESS"),
    ]
    assert rows["5.9"]["ready"] is True  # no dependencies
    assert [p["num"] for p in body["recently_closed"]] == ["1"]
    assert [b["num"] for b in body["recently_closed"][0]["blocks"]] == ["2", "3"]
    assert [(p["num"], p["notes_md"]) for p in body["backlog"]] == [
        ("999.2", "Maybe."),
        ("999.10", "Later."),
    ]
    assert all(p["is_backlog"] and p["status"] == "TODO" for p in body["backlog"])


async def test_recently_closed_is_the_eight_newest_closes(client: AsyncClient, lead_auth):
    for i in range(1, 11):
        await _create(client, lead_auth, **_body(num=str(i), status="DONE"))
    base = datetime(2026, 1, 1, tzinfo=UTC)
    async with SessionLocal() as db:
        # Phase i closed on day (i * 7) % 11, so the close order differs from the number order.
        for phase in (await db.execute(select(Phase))).scalars():
            phase.closed_at = base + timedelta(days=(int(phase.num) * 7) % 11)
        await db.commit()
    expected = sorted(range(1, 11), key=lambda i: (i * 7) % 11, reverse=True)[:8]
    r = await client.get(f"{BASE}/roadmap", headers=lead_auth)
    assert [p["num"] for p in r.json()["recently_closed"]] == [str(i) for i in expected]


async def _ticket_in_phase(client: AsyncClient, auth: dict, phase_num: str, status: str) -> int:
    r = await client.post(
        f"{BASE}/tickets",
        json={"title": f"Ticket {status}", "area": "BACKEND", "status": status},
        headers=auth,
    )
    assert r.status_code == 201, r.text
    ticket_id = r.json()["id"]
    async with SessionLocal() as db:
        phase = (await db.execute(select(Phase).where(Phase.num == phase_num))).scalar_one()
        ticket = await db.get(Ticket, ticket_id)
        ticket.phase_id = phase.id
        await db.commit()
    return ticket_id


async def test_progress_counts_the_tickets_of_each_phase(
    client: AsyncClient, lead_auth, member_auth
):
    await _create(client, lead_auth, **PHASE_1)
    await _create(client, lead_auth, **_body(num="2"))
    ids = [
        await _ticket_in_phase(client, lead_auth, "1", s)
        for s in ("DONE", "DONE", "TODO", "WONTFIX", "IN_REVIEW")
    ]
    r = await client.get(f"{BASE}/roadmap", headers=member_auth)
    rows = {p["num"]: p for p in r.json()["open"]}
    assert rows["1"]["progress"] == {
        "done": 2,
        "total": 4,
        "open_tickets": 2,
        "by_status": {"DONE": 2, "TODO": 1, "WONTFIX": 1, "IN_REVIEW": 1},
    }
    assert rows["2"]["progress"] == {"done": 0, "total": 0, "open_tickets": 0, "by_status": {}}
    r = await client.get(f"{BASE}/phases/1", headers=member_auth)
    assert [t["id"] for t in r.json()["tickets"]] == ids
    assert r.json()["progress"]["total"] == 4


async def _ticket_without_phase(client: AsyncClient, auth: dict, status: str) -> int:
    r = await client.post(
        f"{BASE}/tickets",
        json={"title": f"Loose {status}", "area": "BACKEND", "status": status},
        headers=auth,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_the_project_tickets_are_zero_on_an_empty_tracker(client: AsyncClient, member_auth):
    r = await client.get(f"{BASE}/roadmap", headers=member_auth)
    assert r.status_code == 200, r.text
    assert r.json()["tickets"] == {
        "total": 0,
        "done": 0,
        "in_progress": 0,
        "remaining": 0,
        "wontfix": 0,
        "by_status": {},
    }


async def test_the_project_tickets_count_every_phase_backlog_and_no_phase(
    client: AsyncClient, lead_auth, member_auth
):
    await _create(client, lead_auth, **PHASE_1)
    await _create(client, lead_auth, **_body(num="2", status="DONE"))
    await _create(client, lead_auth, **_body(num="999.1", title="Later"))
    for status in ("DONE", "IN_PROGRESS", "TODO", "WONTFIX"):
        await _ticket_in_phase(client, lead_auth, "1", status)
    for status in ("DONE", "DONE", "IN_REVIEW"):
        await _ticket_in_phase(client, lead_auth, "2", status)
    for status in ("IDEA", "BACKLOG"):
        await _ticket_in_phase(client, lead_auth, "999.1", status)
    for status in ("BLOCKED", "DONE", "WONTFIX"):
        await _ticket_without_phase(client, lead_auth, status)

    r = await client.get(f"{BASE}/roadmap", headers=member_auth)
    assert r.status_code == 200, r.text
    tickets = r.json()["tickets"]
    # WONTFIX is out of the total; IN_PROGRESS and IN_REVIEW are one group; IDEA, BACKLOG, TODO
    # and BLOCKED are what remains.
    assert tickets == {
        "total": 10,
        "done": 4,
        "in_progress": 2,
        "remaining": 4,
        "wontfix": 2,
        "by_status": {
            "IDEA": 1,
            "BACKLOG": 1,
            "TODO": 1,
            "IN_PROGRESS": 1,
            "IN_REVIEW": 1,
            "BLOCKED": 1,
            "DONE": 4,
            "WONTFIX": 2,
        },
    }
    assert tickets["done"] + tickets["in_progress"] + tickets["remaining"] == tickets["total"]


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("", ["1", "2", "3", "5.9", "5.10", "999.2", "999.10"]),
        ("?view=all", ["1", "2", "3", "5.9", "5.10", "999.2", "999.10"]),
        ("?view=open", ["2", "3", "5.9", "5.10"]),
        ("?view=done", ["1"]),
        ("?view=backlog", ["999.2", "999.10"]),
        ("?area=FULLSTACK", ["5.9", "5.10"]),
        ("?view=open&area=INFRA", []),
        ("?q=5.1", ["5.10"]),
        ("?q=файл", ["3"]),
        ("?q=ФАЙЛ", ["3"]),
        ("?q=pwa", ["999.10"]),
        ("?view=backlog&q=999.1", ["999.10"]),
    ],
)
async def test_the_phase_list_filters_by_view_area_and_text(
    client: AsyncClient, lead_auth, member_auth, query: str, expected: list[str]
):
    await _seed_roadmap(client, lead_auth)
    for auth in (lead_auth, member_auth):
        r = await client.get(f"{BASE}/phases{query}", headers=auth)
        assert r.status_code == 200, r.text
        assert [p["num"] for p in r.json()["phases"]] == expected


async def test_an_unknown_view_is_422(client: AsyncClient, member_auth):
    r = await client.get(f"{BASE}/phases?view=nope", headers=member_auth)
    assert r.status_code == 422, r.text


async def test_dotted_numbers_route_and_bad_numbers_are_refused(
    client: AsyncClient, lead_auth, member_auth
):
    await _seed_roadmap(client, lead_auth)
    ticket_id = await _ticket_in_phase(client, lead_auth, "5.10", "TODO")
    for auth in (lead_auth, member_auth):
        r = await client.get(f"{BASE}/phases/5.10", headers=auth)
        assert r.status_code == 200, r.text
        assert r.json()["num"] == "5.10"
        assert [t["id"] for t in r.json()["tickets"]] == [ticket_id]
        r = await client.get(f"{BASE}/phases/999.10", headers=auth)
        assert r.status_code == 200, r.text
        assert r.json()["is_backlog"] is True and r.json()["tickets"] == []
        r = await client.get(f"{BASE}/phases/9.9", headers=auth)
        assert r.status_code == 404 and r.json()["code"] == "not_found"
        r = await client.get(f"{BASE}/phases/5.02", headers=auth)
        assert r.status_code == 422 and r.json()["code"] == "invalid_phase_num"
