"""The roadmap importer (Phase 5.2, 05.2-04: RMAP-05, D-15..D-18a).

Runs on a byte-for-byte copy of the real `slack-analog-roadmap.json` (`fixtures/`): 15 numbered
phases, 13 backlog items and 118 tickets. The lead previews it (nothing written), applies it
(one transaction) and can apply it again with nothing created twice (D-17: create-only,
idempotent by phase number and `source_key`). D-18 maps each ticket (TODO for phases 1-5,
spec labels plus `size:*`, the «Готово, когда …» body). D-18a, the lead's scope rule, is proven
on the real file after apply: nobody is assigned, nobody but the importing lead watches, no
ticket joins a cycle, nothing is IN_PROGRESS and no notification is written; the file's `owner`
lives only in `ticket_imports.extra.suggested_owner`.
"""

from __future__ import annotations

import json
import re
import sqlite3
import time
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, text

from src.core.db import SessionLocal
from src.models import ActivityEvent, Notification, Phase, PhaseLink, Ticket, TicketImport
from src.services.roadmap_service import IMPORT_SOURCE, dod_sentence, source_key

BASE = "/api/v1"
FIXTURE = Path(__file__).parent / "fixtures" / "slack-analog-roadmap.json"
FIXTURE_BYTES = 152_920
MOSCOW = {"must", "should", "could", "split"}


def _doc() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


async def _import(client: AsyncClient, auth: dict, document, *, apply: bool = False):
    return await client.post(
        f"{BASE}/roadmap/import", json={"document": document, "apply": apply}, headers=auth
    )


async def _ok(client: AsyncClient, auth: dict, document, *, apply: bool = False) -> dict:
    r = await _import(client, auth, document, apply=apply)
    assert r.status_code == 200, r.text
    return r.json()


async def _table_counts() -> dict[str, int]:
    async with SessionLocal() as db:
        out = {}
        for table in (
            "phases",
            "phase_links",
            "phase_imports",
            "tickets",
            "ticket_imports",
            "activity_events",
            "notifications",
            "watchers",
            "ticket_assignees",
            "cycle_tickets",
            "cycles",
        ):
            out[table] = (await db.execute(text(f"SELECT COUNT(*) FROM {table}"))).scalar_one()
        return out


def _pc(create: int = 0, unchanged: int = 0, differs: int = 0, **skipped: int) -> dict:
    """The phase counts of a report: every key, skips 0 unless given."""
    return {
        "create": create,
        "unchanged": unchanged,
        "differs": differs,
        "deleted_skipped": skipped.get("deleted_skipped", 0),
        "num_taken": skipped.get("num_taken", 0),
    }


def _file_edges(doc: dict) -> set[tuple[str, str]]:
    return {(p["num"], d) for p in doc["phases"] for d in p["depends_on"]}


def _expected_links(doc: dict) -> int:
    return sum(len(p["depends_on"]) for p in doc["phases"])


def _file_tickets(doc: dict) -> list[tuple[str, dict]]:
    return [(p["num"], t) for p in doc["phases"] for t in p["tickets"]]


# ── Task 1: the tracer ───────────────────────────────────────────────────────


def test_the_fixture_is_the_real_file():
    assert FIXTURE.stat().st_size == FIXTURE_BYTES
    doc = _doc()
    assert len(doc["phases"]) == 15
    assert len(doc["backlog"]) == 13
    assert len(_file_tickets(doc)) == 118
    assert _expected_links(doc) == 23


async def test_tracer_lead_previews_then_applies_the_real_file(
    client: AsyncClient, lead, lead_auth
):
    doc = _doc()
    links = _expected_links(doc)
    before = await _table_counts()

    preview = await _ok(client, lead_auth, doc)
    assert preview["applied"] is False
    assert preview["phases"] == _pc(create=15)
    assert preview["backlog"] == _pc(create=13)
    assert preview["links_add"] == links == 23
    # The preview lists every edge it adds (WR-01).
    assert {(e["phase"], e["depends_on"]) for e in preview["link_rows"]} == _file_edges(doc)
    assert len(preview["link_rows"]) == 23
    assert preview["links_skipped"] == []
    assert preview["tickets"] == {
        "create": 118,
        "create_todo": 44,
        "create_backlog": 74,
        "exists": 0,
        "deleted_skipped": 0,
        "phase_skipped": 0,
    }
    assert preview["warnings"] == []
    assert preview["created_keys"] is None
    assert len(preview["phase_rows"]) == 28
    assert len(preview["ticket_rows"]) == 118
    assert {r["status"] for r in preview["ticket_rows"]} == {"TODO", "BACKLOG"}
    assert all(r["key"] is None for r in preview["ticket_rows"])
    assert await _table_counts() == before  # a preview writes nothing

    started = time.monotonic()
    applied = await _ok(client, lead_auth, doc, apply=True)
    assert time.monotonic() - started < 5
    assert applied["applied"] is True
    for part in ("phases", "backlog", "links_add", "link_rows", "tickets", "warnings"):
        assert applied[part] == preview[part], part
    first, last = applied["created_keys"]["first"], applied["created_keys"]["last"]
    first_id, last_id = int(first.removeprefix("UL-")), int(last.removeprefix("UL-"))
    assert last_id - first_id + 1 == 118
    assert {r["key"] for r in applied["ticket_rows"]} == {
        f"UL-{i}" for i in range(first_id, last_id + 1)
    }

    after = await _table_counts()
    assert after["phases"] == 28
    assert after["phase_links"] == links
    assert after["phase_imports"] == 28
    assert after["tickets"] == 118
    assert after["ticket_imports"] == 118
    assert after["notifications"] == 0

    async with SessionLocal() as db:
        tickets = list((await db.execute(select(Ticket))).scalars())
        ids = [t.id for t in tickets]
        # D-18a on every imported ticket.
        assert sorted(ids) == list(range(first_id, last_id + 1))
        assert after["ticket_assignees"] == 0
        assert all(t.cycle_id is None for t in tickets)
        assert after["cycle_tickets"] == 0
        cycle_events = (
            await db.execute(
                select(func.count())
                .select_from(ActivityEvent)
                .where(ActivityEvent.kind == "CYCLE_CHANGE")
            )
        ).scalar_one()
        assert cycle_events == 0
        watchers = (await db.execute(text("SELECT user_id, ticket_id FROM watchers"))).all()
        assert {uid for uid, _ in watchers} == {lead.id}
        assert len(watchers) == 118
        assert {t.status for t in tickets} == {"TODO", "BACKLOG"}
        assert sum(t.status == "TODO" for t in tickets) == 44
        assert sum(t.status == "BACKLOG" for t in tickets) == 74
        assert (await db.execute(select(func.count()).select_from(Notification))).scalar_one() == 0
        assert all(t.reporter_id == lead.id for t in tickets)
        kinds = (await db.execute(select(ActivityEvent.kind).distinct())).scalars().all()
        # WR-03: each ticket's history names the phase it was created in.
        assert set(kinds) == {"CREATE", "PHASE_CHANGE"}
        phase_events = list(
            (
                await db.execute(select(ActivityEvent).where(ActivityEvent.kind == "PHASE_CHANGE"))
            ).scalars()
        )
        assert len(phase_events) == 118
        assert all(e.payload_json["from"] is None for e in phase_events)
        assert all(e.actor_id == lead.id for e in phase_events)

        phases = {p.num: p for p in (await db.execute(select(Phase))).scalars()}
        imports = {i.source_key: i for i in (await db.execute(select(TicketImport))).scalars()}
        by_id = {t.id: t for t in tickets}

    assert set(phases) == {p["num"] for p in doc["phases"]} | {b["num"] for b in doc["backlog"]}
    for num, ft in _file_tickets(doc):
        row = imports[source_key(num, ft["title"])]
        assert row.source == IMPORT_SOURCE
        assert row.tz_refs == ft["tz_refs"]
        assert row.imported_by == lead.id
        spec = [x for x in ft["labels"] if x.startswith("spec:")]
        tier = next(x for x in ft["labels"] if x in ("must", "should", "could"))
        assert row.extra == {
            "moscow": tier,
            "split": "split" in ft["labels"],
            "suggested_owner": ft["owner"],
            "size": ft["size"],
        }
        ticket = by_id[row.ticket_id]
        assert ticket.title == ft["title"]
        assert (ticket.type, ticket.area, ticket.priority) == (
            ft["type"],
            ft["area"],
            ft["priority"],
        )
        assert ticket.labels == [*spec, f"size:{ft['size']}"]
        assert not set(ticket.labels) & MOSCOW
        assert ticket.body_md == dod_sentence(ft["dod"])
        assert ticket.phase_id == phases[num].id
        assert ticket.status == ("TODO" if int(num.split(".")[0]) <= 5 else "BACKLOG")

    for fp in doc["phases"]:
        p = phases[fp["num"]]
        assert (p.title, p.status, p.area, p.goal) == (
            fp["title"],
            fp["status"],
            fp["area"],
            fp["goal"],
        )
        assert p.success_criteria == fp["success_criteria"]
        assert p.spec_labels == fp["spec_labels"]
        assert (p.optional, p.schedule) == (fp["optional"], fp["weeks"])
        assert p.created_by == lead.id
    for fb in doc["backlog"]:
        p = phases[fb["num"]]
        assert (p.title, p.area, p.notes_md, p.status) == (
            fb["title"],
            fb["area"],
            fb["why_deferred"],
            "TODO",
        )
        assert p.goal == "" and p.success_criteria == []

    # Imported text is never rewritten (gate log e): phase 15 keeps its own ★.
    r = await client.get(f"{BASE}/phases/15", headers=lead_auth)
    assert r.status_code == 200, r.text
    assert r.json()["title"] == doc["phases"][14]["title"]
    assert "★" in r.json()["title"]
    assert r.json()["optional"] is True
    # The dependency edges are the file's.
    async with SessionLocal() as db:
        num_of = {p.id: p.num for p in (await db.execute(select(Phase))).scalars()}
        edges = {
            (num_of[a], num_of[b])
            for a, b in (await db.execute(select(PhaseLink.phase_id, PhaseLink.depends_on_id)))
        }
    assert edges == {(p["num"], d) for p in doc["phases"] for d in p["depends_on"]}


# ── The DoD rule and the source key (D-18, D-17) ─────────────────────────────


@pytest.mark.parametrize(
    ("dod", "body"),
    [
        ("К вт W1 договорённости записаны", "Готово, когда к вт W1 договорённости записаны."),  # noqa: RUF001
        ("CI зелёный", "Готово, когда CI зелёный."),
        ("`pnpm i` проходит", "Готово, когда `pnpm i` проходит."),
        ("2FA включена", "Готово, когда 2FA включена."),
        ("Docker собран", "Готово, когда Docker собран."),
        ("«Кнопка» есть", "Готово, когда «Кнопка» есть."),
        ("Пользователь видит", "Готово, когда пользователь видит."),
        ("Кто-то ответил", "Готово, когда кто-то ответил."),
        ("API отвечает", "Готово, когда API отвечает."),
        ("Всё работает!", "Готово, когда всё работает!"),
        ("Работает?", "Готово, когда работает?"),
        ("Работает…", "Готово, когда работает…"),
        ("Работает.", "Готово, когда работает."),
        ("  К пт W3   два  пробела ", "Готово, когда к пт W3   два  пробела."),  # noqa: RUF001
    ],
)
def test_dod_sentence(dod: str, body: str):
    assert dod_sentence(dod) == body


def test_dod_sentence_on_three_real_values():
    tickets = _file_tickets(_doc())
    assert dod_sentence(tickets[0][1]["dod"]) == (
        "Готово, когда к вт W1 договорённости (роли, время синка и daily, DoR/DoD, правила ревью"
        " и пятничного отчёта) записаны в Docs или docs/adr/0000, фазы роадмапа импортированы в"
        " трекер."
    )
    assert dod_sentence(tickets[1][1]["dod"]) == (
        "Готово, когда к ср W1 `pnpm i && pnpm turbo run build` проходит с нуля на чистой"  # noqa: RUF001
        " машине, версии закреплены без ^."
    )
    for _, ticket in tickets:
        body = dod_sentence(ticket["dod"])
        assert body.startswith("Готово, когда к ")
        assert body.endswith(".")
        assert body.removeprefix("Готово, когда ")[1:-1] == ticket["dod"][1:]


def test_source_key():
    assert source_key("5", "  Чат   канала\tи  ЛС ") == "5:чат канала и лс"
    assert source_key("5.2", "Kickoff и Договорённости") == "5.2:kickoff и договорённости"
    assert source_key("1", "A  b") == source_key("1", "a B")


# ── Task 2: idempotency, the lead's edits, bad and oversize files ────────────


async def _lead_user(lead_id: int):
    from src.models import User

    async with SessionLocal() as db:
        return await db.get(User, lead_id)


async def _phase(client: AsyncClient, auth: dict, path_num: str, /) -> dict:
    r = await client.get(f"{BASE}/phases/{path_num}", headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


async def _patch_phase(client: AsyncClient, auth: dict, path_num: str, /, **body) -> dict:
    revision = (await _phase(client, auth, path_num))["revision"]
    r = await client.patch(
        f"{BASE}/phases/{path_num}", json={**body, "revision": revision}, headers=auth
    )
    assert r.status_code == 200, r.text
    return r.json()


async def test_a_second_apply_creates_nothing(client: AsyncClient, lead_auth):
    doc = _doc()
    await _ok(client, lead_auth, doc, apply=True)
    before = await _table_counts()

    again = await _ok(client, lead_auth, doc, apply=True)
    assert again["applied"] is True
    assert again["phases"] == _pc(unchanged=15)
    assert again["backlog"] == _pc(unchanged=13)
    assert again["links_add"] == 0
    assert again["link_rows"] == [] and again["links_skipped"] == []
    assert again["tickets"] == {
        "create": 0,
        "create_todo": 0,
        "create_backlog": 0,
        "exists": 118,
        "deleted_skipped": 0,
        "phase_skipped": 0,
    }
    assert again["created_keys"] is None
    assert {r["action"] for r in again["phase_rows"]} == {"unchanged"}
    assert {r["action"] for r in again["ticket_rows"]} == {"exists"}
    assert all(r["key"] and r["key"].startswith("UL-") for r in again["ticket_rows"])
    assert await _table_counts() == before


async def test_the_leads_edits_win_and_a_deleted_ticket_is_never_recreated(
    client: AsyncClient, lead_auth
):
    doc = _doc()
    applied = await _ok(client, lead_auth, doc, apply=True)
    await _patch_phase(client, lead_auth, "3", goal="Цель, которую лид переписал.")
    gone = next(r for r in applied["ticket_rows"] if r["phase"] == "7")
    r = await client.delete(f"{BASE}/tickets/{gone['key']}", headers=lead_auth)
    assert r.status_code == 204, r.text

    preview = await _ok(client, lead_auth, doc)
    rows = {r["num"]: r for r in preview["phase_rows"]}
    assert rows["3"]["action"] == "differs"
    assert rows["3"]["fields"] == ["goal"]
    assert all(r["action"] == "unchanged" for num, r in rows.items() if num != "3")
    assert preview["phases"] == _pc(unchanged=14, differs=1)
    assert preview["tickets"]["deleted_skipped"] == 1
    assert preview["tickets"]["exists"] == 117
    assert preview["tickets"]["create"] == 0
    skipped = [r for r in preview["ticket_rows"] if r["action"] == "deleted_skipped"]
    assert [(r["phase"], r["title"]) for r in skipped] == [(gone["phase"], gone["title"])]
    assert skipped[0]["key"] is None

    before = await _table_counts()
    await _ok(client, lead_auth, doc, apply=True)
    assert await _table_counts() == before
    assert (await _phase(client, lead_auth, "3"))["goal"] == "Цель, которую лид переписал."
    r = await client.get(f"{BASE}/tickets/{gone['key']}", headers=lead_auth)
    assert r.status_code == 404


async def test_an_edge_the_lead_added_is_kept(client: AsyncClient, lead_auth):
    doc = _doc()
    await _ok(client, lead_auth, doc, apply=True)
    await _patch_phase(client, lead_auth, "10", depends_on=["2", "4", "8", "9"])
    assert len((await _phase(client, lead_auth, "10"))["depends_on"]) == 4

    report = await _ok(client, lead_auth, doc, apply=True)
    assert report["links_add"] == 0
    assert [d["num"] for d in (await _phase(client, lead_auth, "10"))["depends_on"]] == [
        "2",
        "4",
        "8",
        "9",
    ]
    assert (await _table_counts())["phase_links"] == _expected_links(doc) + 1


async def test_a_renumbered_phase_is_found_under_its_new_number(client: AsyncClient, lead_auth):
    """WR-01: the import's own record finds the phase the lead renumbered; nothing is created
    at the old number, and a new file ticket of that phase goes into it."""
    doc = _doc()
    await _ok(client, lead_auth, doc, apply=True)
    moved = await _patch_phase(client, lead_auth, "5", num="5.5")

    preview = await _ok(client, lead_auth, doc)
    rows = {r["num"]: r for r in preview["phase_rows"]}
    assert rows["5"]["action"] == "differs"
    assert rows["5"]["fields"] == ["num"]
    assert rows["5"]["tracker_num"] == "5.5"
    assert all(r["tracker_num"] is None for num, r in rows.items() if num != "5")
    assert preview["phases"] == _pc(unchanged=14, differs=1)
    assert preview["links_add"] == 0 and preview["links_skipped"] == []
    phase_5 = [r for r in preview["ticket_rows"] if r["phase"] == "5"]
    assert phase_5 and {r["action"] for r in phase_5} == {"exists"}
    assert preview["tickets"]["create"] == 0

    doc["phases"][4]["tickets"].append({**doc["phases"][4]["tickets"][0], "title": "Новая задача"})
    before = await _table_counts()
    applied = await _ok(client, lead_auth, doc, apply=True)
    assert applied["tickets"]["create"] == 1
    after = await _table_counts()
    assert after["phases"] == before["phases"]  # no phase 5 again
    assert after["tickets"] == before["tickets"] + 1
    r = await client.get(f"{BASE}/phases/5", headers=lead_auth)
    assert r.status_code == 404
    new_key = next(r["key"] for r in applied["ticket_rows"] if r["title"] == "Новая задача")
    r = await client.get(f"{BASE}/tickets/{new_key}", headers=lead_auth)
    assert r.json()["phase"] == {"id": moved["id"], "num": "5.5", "title": moved["title"]}


async def test_a_deleted_phase_is_never_recreated(client: AsyncClient, lead_auth):
    """WR-01: the lead empties and deletes phase 15; a re-import skips it, its edges and any
    new ticket the file has for it."""
    doc = _doc()
    applied = await _ok(client, lead_auth, doc, apply=True)
    for row in [r for r in applied["ticket_rows"] if r["phase"] == "15"]:
        r = await client.patch(
            f"{BASE}/tickets/{row['key']}", json={"phase_id": None}, headers=lead_auth
        )
        assert r.status_code == 200, r.text
    r = await client.delete(f"{BASE}/phases/15", headers=lead_auth)
    assert r.status_code == 204, r.text
    doc["phases"][14]["tickets"].append({**doc["phases"][14]["tickets"][0], "title": "Новая"})

    preview = await _ok(client, lead_auth, doc)
    rows = {r["num"]: r for r in preview["phase_rows"]}
    assert rows["15"]["action"] == "deleted_skipped"
    assert preview["phases"] == _pc(unchanged=14, deleted_skipped=1)
    assert preview["links_add"] == 0
    assert preview["links_skipped"] == [
        {"phase": "15", "depends_on": d, "reason": "skipped_phase", "path": None}
        for d in doc["phases"][14]["depends_on"]
    ]
    assert preview["links_skipped"]
    phase_15 = {r["title"]: r["action"] for r in preview["ticket_rows"] if r["phase"] == "15"}
    assert phase_15.pop("Новая") == "phase_skipped"
    assert set(phase_15.values()) == {"exists"}  # the old tickets live on, out of any phase
    assert preview["tickets"]["phase_skipped"] == 1
    assert preview["tickets"]["create"] == 0

    before = await _table_counts()
    await _ok(client, lead_auth, doc, apply=True)
    assert await _table_counts() == before
    r = await client.get(f"{BASE}/phases/15", headers=lead_auth)
    assert r.status_code == 404


async def test_an_edge_the_lead_removed_is_not_put_back(client: AsyncClient, lead_auth):
    """WR-01: an edge whose phases both existed before is never added by a re-import."""
    doc = _doc()
    await _ok(client, lead_auth, doc, apply=True)
    own = doc["phases"][4]
    assert own["num"] == "5" and own["depends_on"] == ["2", "3", "4"]
    await _patch_phase(client, lead_auth, "5", depends_on=["3"])

    preview = await _ok(client, lead_auth, doc)
    assert preview["links_add"] == 0 and preview["link_rows"] == []
    assert preview["links_skipped"] == [
        {"phase": "5", "depends_on": d, "reason": "existing_phase", "path": None}
        for d in ("2", "4")
    ]
    assert preview["phases"] == _pc(unchanged=15)  # the phase fields still match

    before = await _table_counts()
    await _ok(client, lead_auth, doc, apply=True)
    assert await _table_counts() == before
    assert [d["num"] for d in (await _phase(client, lead_auth, "5"))["depends_on"]] == ["3"]


def _two_phases() -> dict:
    """A file of two phases of the real file, renumbered 1 and 2, where 2 depends on 1."""
    doc = _doc()
    one = {**doc["phases"][0], "num": "1", "depends_on": [], "blocks": ["2"], "tickets": []}
    two = {**doc["phases"][1], "num": "2", "depends_on": ["1"], "blocks": [], "tickets": []}
    return {"phases": [one, two], "backlog": []}


def _next_phase(doc: dict, num: str, depends_on: list[str]) -> dict:
    """A new numbered phase for a file (a copy of its second phase, no tickets)."""
    return {**doc["phases"][1], "num": num, "depends_on": depends_on, "blocks": [], "tickets": []}


async def _deps(client: AsyncClient, auth: dict, num: str) -> list[str]:
    return [d["num"] for d in (await _phase(client, auth, num))["depends_on"]]


async def test_a_reimport_after_the_lead_reversed_an_edge_is_not_a_loop(
    client: AsyncClient, lead_auth
):
    """Round 2 CR-01: the stored 1 → 2 and the file's 2 → 1 are never joined into a loop; the
    file's edge joins two phases that existed, so it is skipped and the import goes on."""
    doc = _two_phases()
    await _ok(client, lead_auth, doc, apply=True)
    await _patch_phase(client, lead_auth, "2", depends_on=[])
    await _patch_phase(client, lead_auth, "1", depends_on=["2"])

    doc["phases"].append(_next_phase(doc, "3", ["2"]))
    preview = await _ok(client, lead_auth, doc)
    assert preview["phases"] == _pc(create=1, unchanged=2)
    assert preview["links_skipped"] == [
        {"phase": "2", "depends_on": "1", "reason": "existing_phase", "path": None}
    ]
    assert preview["link_rows"] == [{"phase": "3", "depends_on": "2"}]

    await _ok(client, lead_auth, doc, apply=True)
    assert await _deps(client, lead_auth, "1") == ["2"]
    assert await _deps(client, lead_auth, "2") == []
    assert await _deps(client, lead_auth, "3") == ["2"]


async def test_a_reimport_after_the_lead_swapped_two_numbers_is_not_a_loop(
    client: AsyncClient, lead_auth
):
    """Round 2 CR-01: after the lead swaps 1 and 2, the file's 2 → 1 is the stored edge itself
    (by phase id), so the same file is two `differs` rows with `num` and adds nothing."""
    doc = _two_phases()
    await _ok(client, lead_auth, doc, apply=True)
    await _patch_phase(client, lead_auth, "1", num="1.5")
    await _patch_phase(client, lead_auth, "2", num="1")
    await _patch_phase(client, lead_auth, "1.5", num="2")

    before = await _table_counts()
    report = await _ok(client, lead_auth, doc, apply=True)
    rows = {r["num"]: r for r in report["phase_rows"]}
    assert (rows["1"]["action"], rows["1"]["tracker_num"]) == ("differs", "2")
    assert (rows["2"]["action"], rows["2"]["tracker_num"]) == ("differs", "1")
    assert rows["1"]["fields"][0] == "num" and rows["2"]["fields"][0] == "num"
    assert report["links_add"] == 0
    assert report["links_skipped"] == []
    assert await _table_counts() == before
    assert await _deps(client, lead_auth, "1") == ["2"]  # the old 2, now numbered 1


async def test_a_new_phase_gets_its_dependency_on_an_existing_phase(client: AsyncClient, lead_auth):
    """Round 2 WR-01: the lead cannot have removed an edge from a phase that did not exist, so a
    new phase's dependency on an existing one is added and the new phase is not Ready."""
    doc = _two_phases()
    await _ok(client, lead_auth, doc, apply=True)
    doc["phases"][1]["blocks"] = ["3"]
    doc["phases"].append(_next_phase(doc, "3", ["2"]))

    report = await _ok(client, lead_auth, doc, apply=True)
    assert report["phases"] == _pc(create=1, unchanged=2)
    assert report["links_add"] == 1
    assert report["link_rows"] == [{"phase": "3", "depends_on": "2"}]
    assert report["links_skipped"] == []
    three = await _phase(client, lead_auth, "3")
    assert [d["num"] for d in three["depends_on"]] == ["2"]
    assert three["ready"] is False
    assert [b["num"] for b in (await _phase(client, lead_auth, "2"))["blocks"]] == ["3"]


async def test_an_existing_phase_that_gains_a_dependency_gets_a_new_revision(
    client: AsyncClient, lead_auth
):
    """An import that makes an existing phase depend on a new one bumps that phase's revision,
    so an editor opened before the import gets 409 stale_phase instead of saving its old list."""
    doc = _two_phases()
    await _ok(client, lead_auth, doc, apply=True)
    before = await _phase(client, lead_auth, "2")
    doc["phases"][1]["depends_on"] = [*doc["phases"][1]["depends_on"], "3"]
    doc["phases"].append(_next_phase(doc, "3", []))
    doc["phases"][-1]["blocks"] = ["2"]

    report = await _ok(client, lead_auth, doc, apply=True)
    assert {"phase": "2", "depends_on": "3"} in report["link_rows"]
    after = await _phase(client, lead_auth, "2")
    assert "3" in [d["num"] for d in after["depends_on"]]
    assert after["revision"] == before["revision"] + 1

    r = await client.patch(
        f"{BASE}/phases/2",
        json={"revision": before["revision"], "depends_on": before_deps(before)},
        headers=lead_auth,
    )
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "stale_phase"


def before_deps(phase: dict) -> list[str]:
    return [d["num"] for d in phase["depends_on"]]


async def test_a_new_edge_that_would_close_a_loop_through_a_stored_edge_is_skipped(
    client: AsyncClient, lead_auth
):
    """Round 2 CR-01: the lead made 1 depend on 2 in the tracker. The file adds phase 3 with
    2 → 3 and 3 → 1. Edges are taken in document order: 2 → 3 is added, and 3 → 1 would close
    3 → 1 → 2 → 3 through the stored 1 → 2, so it is `would_loop` and the import goes on."""
    doc = _two_phases()
    await _ok(client, lead_auth, doc, apply=True)
    await _patch_phase(client, lead_auth, "2", depends_on=[])
    await _patch_phase(client, lead_auth, "1", depends_on=["2"])
    doc["phases"][1]["depends_on"] = ["1", "3"]
    doc["phases"].append(_next_phase(doc, "3", ["1"]))

    preview = await _ok(client, lead_auth, doc)
    assert preview["link_rows"] == [{"phase": "2", "depends_on": "3"}]
    assert preview["links_skipped"] == [
        {"phase": "2", "depends_on": "1", "reason": "existing_phase", "path": None},
        {"phase": "3", "depends_on": "1", "reason": "would_loop", "path": ["3", "1", "2", "3"]},
    ]
    report = await _ok(client, lead_auth, doc, apply=True)
    assert report["phases"]["create"] == 1
    assert report["links_add"] == 1
    assert report["links_skipped"] == preview["links_skipped"]
    assert await _deps(client, lead_auth, "1") == ["2"]
    assert await _deps(client, lead_auth, "2") == ["3"]
    assert await _deps(client, lead_auth, "3") == []


async def test_a_number_the_lead_gave_to_another_imported_phase_is_skipped(
    client: AsyncClient, lead_auth
):
    """WR-01: the lead renumbered imported phase 15 to 16; a new file phase 16 is not merged
    into it."""
    doc = _doc()
    await _ok(client, lead_auth, doc, apply=True)
    await _patch_phase(client, lead_auth, "15", num="16")
    doc["phases"].append(
        {
            **doc["phases"][14],
            "num": "16",
            "depends_on": [],
            "tickets": [{**doc["phases"][14]["tickets"][0], "title": "Чужая"}],
        }
    )
    preview = await _ok(client, lead_auth, doc)
    rows = {r["num"]: r for r in preview["phase_rows"]}
    assert rows["16"]["action"] == "num_taken"
    assert rows["15"]["tracker_num"] == "16"
    assert preview["phases"]["num_taken"] == 1
    assert [r["action"] for r in preview["ticket_rows"] if r["phase"] == "16"] == ["phase_skipped"]
    before = await _table_counts()
    await _ok(client, lead_auth, doc, apply=True)
    assert await _table_counts() == before


def _mutate(path: str):
    """Minimal mutations of the real file, each with the error path it must produce."""

    def apply(doc: dict) -> None:
        p0, t0 = doc["phases"][0], doc["phases"][0]["tickets"][0]
        if path == "num-json-number":
            p0["num"] = 1
        elif path == "area":
            p0["area"] = "MOBILE"
        elif path == "size":
            t0["size"] = "XL"
        elif path == "priority":
            t0["priority"] = "P1"
        elif path == "numbered-999":
            p0["num"] = "999.1"
        elif path == "backlog-16":
            doc["backlog"][0]["num"] = "16"
        elif path == "duplicate-num":
            p0["num"] = "2"
        elif path == "title":
            p0["title"] = "Фундамент без тире"
        elif path == "unknown-dependency":
            doc["phases"][3]["depends_on"] = ["42"]
        elif path == "loop":
            doc["phases"][0]["depends_on"] = ["2"]
            doc["phases"][1]["depends_on"] = ["1"]
        elif path == "duplicate-ticket":
            p0["tickets"][1]["title"] = "  " + t0["title"].upper().replace(" ", "   ") + " "
        elif path == "extra-key":
            p0["foo"] = "bar"
        elif path == "blank-backlog-title":
            doc["backlog"][0]["title"] = "   "

    return apply


INVALID = [
    ("num-json-number", "phases[0].num"),
    ("area", "phases[0].area"),
    ("size", "phases[0].tickets[0].size"),
    ("priority", "phases[0].tickets[0].priority"),
    ("numbered-999", "phases[0].num"),
    ("backlog-16", "backlog[0].num"),
    ("duplicate-num", "phases[1].num"),
    ("title", "phases[0].title"),
    ("unknown-dependency", "phases[3].depends_on[0]"),
    ("loop", "phases[0].depends_on"),
    ("duplicate-ticket", "phases[0].tickets[1].title"),
    ("extra-key", "phases[0].foo"),
    ("blank-backlog-title", "backlog[0].title"),
]


@pytest.mark.parametrize(("case", "path"), INVALID, ids=[c for c, _ in INVALID])
async def test_an_invalid_document_lists_its_problems(
    client: AsyncClient, lead_auth, case: str, path: str
):
    doc = _doc()
    _mutate(case)(doc)
    before = await _table_counts()
    r = await _import(client, lead_auth, doc, apply=True)
    assert r.status_code == 422, r.text
    body = r.json()
    assert body["code"] == "invalid_roadmap_file"
    assert body["detail"] == "This file doesn't match the roadmap format."
    errors = body["errors"]
    assert errors and all(set(e) == {"path", "message"} for e in errors)
    assert path in [e["path"] for e in errors], errors
    assert await _table_counts() == before


async def test_a_loop_names_its_path(client: AsyncClient, lead_auth):
    doc = _doc()
    _mutate("loop")(doc)
    r = await _import(client, lead_auth, doc)
    loops = [e for e in r.json()["errors"] if e["path"] == "phases[0].depends_on"]
    assert [e["message"] for e in loops] == ["Phases wait on each other in a loop: 1 → 2 → 1."]


async def test_a_number_sent_as_a_json_number_is_refused(client: AsyncClient, lead_auth):
    doc = _doc()
    doc["phases"][4]["num"] = 5.1
    doc["phases"][5]["depends_on"] = [5]
    r = await _import(client, lead_auth, doc)
    assert r.status_code == 422, r.text
    paths = {e["path"] for e in r.json()["errors"]}
    assert {"phases[4].num", "phases[5].depends_on[0]"} <= paths


async def test_unknown_top_level_keys_are_ignored(client: AsyncClient, lead_auth):
    doc = _doc()
    assert "tz_requirements" in doc
    doc["whatever"] = {"x": 1}
    report = await _ok(client, lead_auth, doc)
    assert report["tickets"]["create"] == 118


async def test_a_document_that_is_not_an_object_is_refused(client: AsyncClient, lead_auth):
    r = await _import(client, lead_auth, [1, 2, 3])
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_roadmap_file"
    assert [e["path"] for e in r.json()["errors"]] == ["document"]


async def test_errors_are_capped_at_50(client: AsyncClient, lead_auth):
    doc = _doc()
    tickets = [t for p in doc["phases"] for t in p["tickets"]][:60]
    for t in tickets:
        t["area"] = "MOBILE"
    r = await _import(client, lead_auth, doc)
    assert r.status_code == 422, r.text
    errors = r.json()["errors"]
    assert len(errors) == 50
    assert all(e["path"].endswith(".area") for e in errors)


def _pad_tickets(doc: dict, total: int) -> None:
    """Add plain tickets to phase 6 and later until the file holds `total` tickets."""
    template = doc["phases"][5]["tickets"][0]
    have = len(_file_tickets(doc))
    for i in range(total - have):
        phase = doc["phases"][5 + i // 250]
        phase["tickets"].append({**template, "title": f"Отступ {i}"})


async def test_the_ticket_cap_is_500(client: AsyncClient, lead_auth):
    """WR-05: the apply holds the write lock, so the file is capped well inside busy_timeout."""
    from src.services import roadmap_service

    assert roadmap_service.MAX_IMPORT_TICKETS == 500
    doc = _doc()
    _pad_tickets(doc, 500)
    report = await _ok(client, lead_auth, doc)
    assert report["tickets"]["create"] == 500

    _pad_tickets(doc, 501)
    r = await _import(client, lead_auth, doc)
    assert r.status_code == 422, r.text
    assert {"path": "phases", "message": "At most 500 tickets in one file."} in r.json()["errors"]


@pytest.mark.parametrize("part", ["phases", "backlog"])
async def test_phases_and_backlog_items_are_capped_at_100(
    client: AsyncClient, lead_auth, part: str
):
    from src.schemas.roadmap_import import MAX_IMPORT_BACKLOG, MAX_IMPORT_PHASES

    assert (MAX_IMPORT_PHASES, MAX_IMPORT_BACKLOG) == (100, 100)
    doc = _doc()
    if part == "phases":
        template = {**doc["phases"][14], "depends_on": [], "blocks": [], "tickets": []}
        extra = [{**template, "num": str(100 + i)} for i in range(100 - len(doc["phases"]))]
    else:
        template = doc["backlog"][0]
        extra = [{**template, "num": f"999.{100 + i}"} for i in range(100 - len(doc["backlog"]))]
    doc[part] += extra
    report = await _ok(client, lead_auth, doc)
    assert report["phases" if part == "phases" else "backlog"]["create"] == 100

    doc[part].append({**extra[-1], "num": "200" if part == "phases" else "999.300"})
    before = await _table_counts()
    r = await _import(client, lead_auth, doc, apply=True)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_roadmap_file"
    assert part in [e["path"] for e in r.json()["errors"]]
    assert await _table_counts() == before


async def test_errors_never_echo_the_document(client: AsyncClient, lead_auth):
    doc = _doc()
    ticket = doc["phases"][0]["tickets"][0]
    ticket["title"] = "<script>alert(1)</script>"
    ticket["area"] = "<script>MOBILE</script>"
    doc["phases"][1]["<script>"] = "x"
    r = await _import(client, lead_auth, doc)
    assert r.status_code == 422, r.text
    assert "<script>" not in r.text
    assert "phases[1].?" in [e["path"] for e in r.json()["errors"]]


async def test_the_size_cap_is_two_megabytes(lead):
    from src.core.errors import PayloadTooLargeError
    from src.services import roadmap_service

    user = await _lead_user(lead.id)
    async with SessionLocal() as db:
        with pytest.raises(PayloadTooLargeError) as exc:
            await roadmap_service.import_roadmap(
                db, actor=user, document=_doc(), document_bytes=2_097_153
            )
        assert exc.value.code == "payload_too_large"
        report = await roadmap_service.import_roadmap(
            db, actor=user, document=_doc(), document_bytes=2_097_152
        )
        assert report.tickets.create == 118
        assert roadmap_service.MAX_DOCUMENT_BYTES == 2_097_152


async def test_the_size_is_measured_when_the_caller_gives_none(lead):
    from src.core.errors import PayloadTooLargeError
    from src.services import roadmap_service

    user = await _lead_user(lead.id)
    async with SessionLocal() as db:
        with pytest.raises(PayloadTooLargeError, match="as compact JSON"):
            await roadmap_service.import_roadmap(
                db, actor=user, document={"phases": [], "pad": "x" * 2_100_000}
            )


# ── WR-04 / IN-04: the REST body is capped and parsed by the handler ─────────


def _doc_of_size(size: int) -> dict:
    """A document whose compact JSON (the service's measure) is exactly `size` bytes."""
    doc = {"phases": [], "pad": ""}
    base = len(json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode())
    doc["pad"] = "x" * (size - base)
    return doc


async def test_the_cap_counts_the_document_not_the_request(client: AsyncClient, lead_auth):
    """IN-04: a document of exactly 2 MB passes even with the envelope and httpx's spacing."""
    report = await _ok(client, lead_auth, _doc_of_size(2_097_152))
    assert report["tickets"]["create"] == 0
    r = await _import(client, lead_auth, _doc_of_size(2_097_153))
    assert r.status_code == 413, r.text
    assert r.json()["code"] == "payload_too_large"


async def test_an_oversize_body_is_413_before_it_is_parsed(client: AsyncClient, lead_auth):
    from src.api.v1 import roadmap as route

    big = b'{"document": {"phases": [], "pad": "' + b"x" * 3_000_000 + b'"}}'
    r = await client.post(
        f"{BASE}/roadmap/import",
        content=big,
        headers={**lead_auth, "Content-Type": "application/json"},
    )
    assert r.status_code == 413, r.text
    assert r.json()["code"] == "payload_too_large"
    assert r.json()["detail"].startswith("The request is over 2,101,248 bytes")  # IN-02, R2

    # No Content-Length (chunked): the running count stops the read.
    async def chunks():
        for _ in range(40):
            yield b"x" * 100_000

    r = await client.post(
        f"{BASE}/roadmap/import",
        content=chunks(),
        headers={**lead_auth, "Content-Type": "application/json"},
    )
    assert r.status_code == 413, r.text
    assert route.import_body.MAX_IMPORT_REQUEST_BYTES < 2_097_152 + 8192


async def test_a_lead_whose_row_is_gone_after_the_upload_is_403(
    client: AsyncClient, lead_auth, lead, monkeypatch
):
    """Round 2 IN-05: the re-read after the upload fails closed; the import never runs as the
    stale user."""
    from src.api.v1 import roadmap as route

    real_read = route._read_import_body

    async def read_then_drop_the_user(request):
        body = await real_read(request)
        async with SessionLocal() as db:
            await db.execute(text("DELETE FROM users WHERE id = :id"), {"id": lead.id})
            await db.commit()
        return body

    monkeypatch.setattr(route, "_read_import_body", read_then_drop_the_user)
    before = await _table_counts()
    r = await _import(client, lead_auth, _doc(), apply=True)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"
    assert await _table_counts() == before


async def test_a_member_is_403_before_the_body_is_read(client: AsyncClient, member_auth):
    big = b"x" * 3_000_000  # oversize and not JSON: neither is looked at
    r = await client.post(
        f"{BASE}/roadmap/import",
        content=big,
        headers={**member_auth, "Content-Type": "application/json"},
    )
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (b"{not json", "The request body is not JSON."),
        (b"\xff\xfe", "The request body is not JSON."),
        (b"[" * 100_000 + b"]" * 100_000, "The request body is not JSON."),
        (
            b'{"document": {"phases": [], "x": ' + b"[" * 40 + b"]" * 40 + b"}}",
            "The JSON nests deeper than 32 levels.",
        ),
    ],
    ids=["malformed", "not-utf8", "recursion", "too-deep"],
)
async def test_a_body_that_is_not_json_is_invalid_roadmap_file(
    client: AsyncClient, lead_auth, body: bytes, message: str
):
    before = await _table_counts()
    r = await client.post(
        f"{BASE}/roadmap/import",
        content=body,
        headers={**lead_auth, "Content-Type": "application/json"},
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_roadmap_file"
    assert r.json()["errors"] == [{"path": "document", "message": message}]
    assert await _table_counts() == before


@pytest.mark.parametrize("body", [{}, {"document": {}, "apply": [1]}])
async def test_a_body_without_document_or_with_a_bad_apply_is_invalid_input(
    client: AsyncClient, lead_auth, body: dict
):
    r = await client.post(f"{BASE}/roadmap/import", json=body, headers=lead_auth)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_input"
    assert r.json()["errors"][0]["loc"][0] == "body"


@pytest.mark.parametrize("apply", ["yes", "true", "on", "1", 1])
async def test_an_apply_that_is_not_a_json_boolean_is_refused_and_writes_nothing(
    client: AsyncClient, lead_auth, apply
):
    """WR-01 (5.3 api-surface): `apply` is strict, so a lax `"yes"` or `1` is 422
    `invalid_input`, never an apply of the real file."""
    before = await _table_counts()
    r = await client.post(
        f"{BASE}/roadmap/import", json={"document": _doc(), "apply": apply}, headers=lead_auth
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_input"
    assert await _table_counts() == before


def test_the_openapi_contract_still_types_the_import_body():
    from src.main import app

    schema = app.openapi()
    body = schema["paths"]["/api/v1/roadmap/import"]["post"]["requestBody"]
    assert body["required"] is True
    ref = body["content"]["application/json"]["schema"]["$ref"]
    assert ref == "#/components/schemas/RoadmapImportRequest"
    component = schema["components"]["schemas"]["RoadmapImportRequest"]
    assert component["required"] == ["document"]
    assert set(component["properties"]) == {"document", "apply"}


async def test_blocks_that_disagree_with_depends_on_are_a_warning(client: AsyncClient, lead_auth):
    doc = _doc()
    phase_6 = doc["phases"][5]
    assert phase_6["num"] == "6" and "11" in phase_6["blocks"]
    phase_6["blocks"] = [b for b in phase_6["blocks"] if b != "11"] + ["9"]
    report = await _ok(client, lead_auth, doc, apply=True)
    assert report["applied"] is True
    assert len(report["warnings"]) == 1
    warning = report["warnings"][0]
    assert warning.startswith("Phase 6: ")
    assert "blocks lists 9" in warning and "11 depend on it" in warning
    assert report["links_add"] == _expected_links(doc)
    assert (await _table_counts())["phase_links"] == _expected_links(doc)
    blocks = [b["num"] for b in (await _phase(client, lead_auth, "6"))["blocks"]]
    assert blocks == ["11", "12", "15"]  # computed from depends_on, never from the file


@pytest.mark.parametrize("document", ["malformed", "oversize"])
async def test_a_member_is_forbidden_before_any_check(
    client: AsyncClient, member_auth, document: str
):
    body = {"phases": 1} if document == "malformed" else {"phases": [], "pad": "x" * 3_000_000}
    before = await _table_counts()
    r = await _import(client, member_auth, body, apply=True)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"
    assert await _table_counts() == before


async def test_the_reporter_must_be_an_active_lead(lead, member):
    from src.core.errors import ForbiddenError
    from src.services import roadmap_service
    from src.services.authz import SYSTEM

    async with SessionLocal() as db:
        from src.models import User

        other = await db.get(User, member.id)
        with pytest.raises(ForbiddenError):
            await roadmap_service.import_roadmap(db, actor=SYSTEM, document=_doc())
        with pytest.raises(ForbiddenError):
            await roadmap_service.import_roadmap(db, actor=SYSTEM, document=_doc(), reporter=other)
        boss = await db.get(User, lead.id)
        boss.is_active = False
        with pytest.raises(ForbiddenError):
            await roadmap_service.import_roadmap(db, actor=SYSTEM, document=_doc(), reporter=boss)


# ── Task 3: the CLI (local and dev; production imports go over REST) ────────


def _cli_db(tmp_path: Path) -> Path:
    from .test_cli import _cli, _run

    r = _run(tmp_path, "-m", "alembic", "upgrade", "head")
    assert r.returncode == 0, r.stdout + r.stderr
    for username, role in (("boss", "lead"), ("exlead", "lead"), ("worker", "member")):
        r = _cli(
            tmp_path, "create-user", "--username", username, "--name", username, "--role", role
        )
        assert r.returncode == 0, r.stdout + r.stderr
    with sqlite3.connect(tmp_path / "cli.db") as conn:
        conn.execute("UPDATE users SET is_active = 0 WHERE username = 'exlead'")
    return tmp_path


def _sql(tmp_path: Path, query: str) -> list[tuple]:
    with sqlite3.connect(tmp_path / "cli.db") as conn:
        return conn.execute(query).fetchall()


def _cli_counts(tmp_path: Path) -> dict[str, int]:
    return {
        table: _sql(tmp_path, f"SELECT COUNT(*) FROM {table}")[0][0]
        for table in ("phases", "phase_links", "tickets", "ticket_imports", "notifications")
    }


def _import_cli(tmp_path: Path, *args: str):
    from .test_cli import _cli

    return _cli(tmp_path, "import-roadmap", *args)


def test_cli_previews_then_applies_as_the_lead(tmp_path: Path):
    db = _cli_db(tmp_path)
    before = _cli_counts(db)

    r = _import_cli(db, "--file", str(FIXTURE), "--as", "boss")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "phases: 15 to create" in r.stdout
    assert "backlog items: 13 to create" in r.stdout
    assert "dependencies: 23 to add" in r.stdout
    assert "tickets: 118 to create (44 TODO, 74 BACKLOG)" in r.stdout
    assert "warnings: 0" in r.stdout
    assert "--apply" in r.stdout
    assert _cli_counts(db) == before

    r = _import_cli(db, "--file", str(FIXTURE), "--as", "BOSS", "--apply")
    assert r.returncode == 0, r.stdout + r.stderr
    first, last = _sql(db, "SELECT MIN(id), MAX(id) FROM tickets")[0]
    assert f"created UL-{first}..UL-{last}" in r.stdout
    assert last - first + 1 == 118
    counts = _cli_counts(db)
    assert (counts["phases"], counts["tickets"], counts["ticket_imports"]) == (28, 118, 118)
    assert counts["notifications"] == 0
    boss_id = _sql(db, "SELECT id FROM users WHERE username = 'boss'")[0][0]
    assert _sql(db, "SELECT DISTINCT reporter_id FROM tickets") == [(boss_id,)]
    assert _sql(db, "SELECT COUNT(*) FROM ticket_assignees") == [(0,)]
    assert _sql(db, "SELECT DISTINCT user_id FROM watchers") == [(boss_id,)]

    r = _import_cli(db, "--file", str(FIXTURE), "--as", "boss", "--apply")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "phases: 0 to create" in r.stdout
    assert "tickets: 0 to create" in r.stdout
    assert "118 exist" in r.stdout
    assert "created UL-" not in r.stdout
    assert _cli_counts(db) == counts


@pytest.mark.parametrize(
    ("username", "code"),
    [
        ("nobody", "not_found"),
        ("exlead", "forbidden"),
        ("worker", "forbidden"),
        ("github", "system_user"),
        ("GitHub", "system_user"),
    ],
)
def test_cli_refuses_anyone_but_an_active_lead(tmp_path: Path, username: str, code: str):
    db = _cli_db(tmp_path)
    before = _cli_counts(db)
    r = _import_cli(db, "--file", str(FIXTURE), "--as", username, "--apply")
    assert r.returncode == 1, r.stdout + r.stderr
    assert re.search(rf"^error: .+ \(code: {code}\)$", r.stderr, re.MULTILINE), r.stderr
    assert "Traceback" not in r.stderr
    assert _cli_counts(db) == before


def test_cli_lists_the_first_ten_problems_of_a_malformed_file(tmp_path: Path):
    db = _cli_db(tmp_path)
    doc = _doc()
    for ticket in [t for p in doc["phases"] for t in p["tickets"]][:60]:
        ticket["area"] = "MOBILE"
    bad = db / "bad.json"
    bad.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    before = _cli_counts(db)
    r = _import_cli(db, "--file", str(bad), "--as", "boss", "--apply")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "(code: invalid_roadmap_file)" in r.stderr
    problems = [line for line in r.stderr.splitlines() if line.startswith("  phases[")]
    assert len(problems) == 10
    assert (
        problems[0]
        == "  phases[0].tickets[0].area: area is one of "
        + ", ".join(
            ["FRONTEND", "BACKEND", "FULLSTACK", "INFRA", "DESIGN", "QA", "DOCS", "TRACKER"]
        )
        + "."
    )
    assert "and 40 more" in r.stderr
    assert _cli_counts(db) == before


def test_cli_refuses_a_missing_or_non_json_file(tmp_path: Path):
    db = _cli_db(tmp_path)
    r = _import_cli(db, "--file", str(db / "missing.json"), "--as", "boss")
    assert r.returncode == 1, r.stdout + r.stderr
    assert r.stderr.startswith("error: ")
    assert "Traceback" not in r.stderr
    junk = db / "junk.json"
    junk.write_text("{not json", encoding="utf-8")
    r = _import_cli(db, "--file", str(junk), "--as", "boss")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "(code: invalid_roadmap_file)" in r.stderr
    assert "{not json" not in r.stderr


def test_cli_accepts_a_file_with_a_utf8_bom(tmp_path: Path):
    """IN-03 (5.3 api-surface): a BOM-prefixed file imports, as it does over REST."""
    db = _cli_db(tmp_path)
    bom = db / "bom.json"
    bom.write_bytes(b"\xef\xbb\xbf" + FIXTURE.read_bytes())
    r = _import_cli(db, "--file", str(bom), "--as", "boss")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Preview only" in r.stdout


def test_cli_refuses_an_oversize_or_too_deep_file_without_a_traceback(tmp_path: Path):
    """IN-05: the size is checked before the file is read; a RecursionError is a clean error."""
    db = _cli_db(tmp_path)
    big = db / "big.json"
    big.write_bytes(b'{"phases": [], "pad": "' + b"x" * 2_097_152 + b'"}')
    deep = db / "deep.json"
    deep.write_bytes(b"[" * 100_000 + b"]" * 100_000)
    for path, code in ((big, "payload_too_large"), (deep, "invalid_roadmap_file")):
        r = _import_cli(db, "--file", str(path), "--as", "boss")
        assert r.returncode == 1, r.stdout + r.stderr
        assert f"(code: {code})" in r.stderr
        assert "Traceback" not in r.stderr
    r = _import_cli(db, "--file", str(big), "--as", "boss")
    assert "The file on disk is over 2 MB" in r.stderr  # IN-02, R2: it says what it measured
