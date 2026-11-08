"""Roadmap phases over REST (Phase 5.2, 05.2-01: D-01..D-10, RMAP-01, RMAP-03).

A lead adds phases; every active teammate reads the overview, the phase list and one phase with
its tickets. Numbers and titles follow `core/phase_nums.py`, every field limit comes back with
its own code, and a member's write is 403 before any check.
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from src.core.db import SessionLocal
from src.models import Phase, PhaseLink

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
