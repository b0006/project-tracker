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
    assert preview["phases"] == {"create": 15, "unchanged": 0, "differs": 0}
    assert preview["backlog"] == {"create": 13, "unchanged": 0, "differs": 0}
    assert preview["links_add"] == links == 23
    assert preview["tickets"] == {
        "create": 118,
        "create_todo": 44,
        "create_backlog": 74,
        "exists": 0,
        "deleted_skipped": 0,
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
    for part in ("phases", "backlog", "links_add", "tickets", "warnings"):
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
        assert set(kinds) == {"CREATE"}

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
