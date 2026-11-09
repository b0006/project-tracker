"""The ТЗ importer (Phase 5.3, 05.3-05: TZ-01, TZ-03, D-04, D-11, D-12).

Runs on the byte-for-byte copy of the real `slack-analog-roadmap.json` (`fixtures/`): its 191
`tz_requirements` become ТЗ items and the `tz_refs` the roadmap importer stored on
`ticket_imports` become ticket links. Every count is recounted from the file (RESEARCH "Recount
these in tests"), never only hard-coded.

D-11: one function previews (nothing written) and applies (one transaction), create-only: an
existing item is never changed, a second import creates and links nothing, and a link someone
removed is never put back (D-04: `tz_link_imports` remembers every link the importer made).
Nobody is notified, assigned or watched, no cycle moves and no ticket field but its ТЗ links
changes. D-12: the lead imports over REST or with the CLI `import-tz`, from a file or stdin.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from httpx import AsyncClient
from sqlalchemy import select, text

from src.core.db import SessionLocal
from src.models import ActivityEvent, Ticket, TicketTzLink, TzItem, TzLinkImport

from .test_roadmap_import import _ok as _roadmap_ok

BASE = "/api/v1"
FIXTURE = Path(__file__).parent / "fixtures" / "slack-analog-roadmap.json"


def _tz_doc() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _file_tickets(doc: dict) -> list[dict]:
    return [t for p in doc["phases"] for t in p["tickets"]]


def _expected_pairs(doc: dict) -> set[tuple[int, str]]:
    """The distinct (ticket, ref) pairs of the file, the ticket by its position."""
    return {(i, r) for i, t in enumerate(_file_tickets(doc)) for r in set(t["tz_refs"])}


def _tickets_with_refs(doc: dict) -> int:
    return sum(1 for t in _file_tickets(doc) if t["tz_refs"])


async def _import_roadmap(client: AsyncClient, lead_auth: dict) -> dict:
    return await _roadmap_ok(client, lead_auth, _tz_doc(), apply=True)


async def _import_tz(client: AsyncClient, auth: dict, document, *, apply: bool = False):
    return await client.post(
        f"{BASE}/tz/import", json={"document": document, "apply": apply}, headers=auth
    )


async def _tz_ok(client: AsyncClient, auth: dict, document, *, apply: bool = False) -> dict:
    r = await _import_tz(client, auth, document, apply=apply)
    assert r.status_code == 200, r.text
    return r.json()


async def _counts() -> dict[str, int]:
    async with SessionLocal() as db:
        out = {}
        for table in (
            "tz_items",
            "ticket_tz_links",
            "tz_link_imports",
            "activity_events",
            "notifications",
            "watchers",
            "ticket_assignees",
            "cycle_tickets",
        ):
            out[table] = (await db.execute(text(f"SELECT COUNT(*) FROM {table}"))).scalar_one()
        return out


async def _ticket_snapshot() -> dict[int, tuple]:
    async with SessionLocal() as db:
        rows = (
            await db.execute(
                text(
                    "SELECT id, status, cycle_id, phase_id, updated_at, title, body_md, labels "
                    "FROM tickets"
                )
            )
        ).all()
    return {r[0]: tuple(r[1:]) for r in rows}


# ── Task 1: the tracer ───────────────────────────────────────────────────────


def test_the_fixture_counts():
    doc = _tz_doc()
    items = doc["tz_requirements"]
    assert len(items) == 191
    assert sum(1 for i in items if i["optional"]) == 8
    assert {i["section"] for i in items if i["optional"]} == {"VOICE"}
    assert len({i["section"] for i in items}) == 16
    assert len(_expected_pairs(doc)) == 283
    assert _tickets_with_refs(doc) == 110


async def test_tracer_lead_previews_then_applies_the_real_tz(client: AsyncClient, lead, lead_auth):
    doc = _tz_doc()
    await _import_roadmap(client, lead_auth)
    pairs = len(_expected_pairs(doc))
    touched = _tickets_with_refs(doc)
    before = await _counts()
    tickets_before = await _ticket_snapshot()
    assert (before["tz_items"], before["ticket_tz_links"], before["tz_link_imports"]) == (0, 0, 0)

    preview = await _tz_ok(client, lead_auth, doc)
    assert preview["applied"] is False
    assert preview["items"] == {"create": 191, "unchanged": 0, "differs": 0}
    assert preview["links"] == {"add": pairs, "already": 0, "skipped_removed": 0}
    assert preview["tickets_touched"] == touched
    assert preview["warnings"] == []
    assert preview["link_skips"] == []
    assert len(preview["item_rows"]) == 191
    assert {r["action"] for r in preview["item_rows"]} == {"create"}
    assert all(r["fields"] == [] for r in preview["item_rows"])
    # Spec order: WS first (spec line 31), PRODUCT last, never the file's order.
    assert preview["item_rows"][0]["code"].startswith("TZ-WS-")
    assert preview["item_rows"][-1]["code"].startswith("TZ-PRODUCT-")
    assert await _counts() == before  # a preview writes nothing

    started = time.monotonic()
    applied = await _tz_ok(client, lead_auth, doc, apply=True)
    assert time.monotonic() - started < 5  # inside the 5 s busy_timeout (RESEARCH A1)
    assert applied["applied"] is True
    for part in ("items", "item_rows", "links", "link_skips", "tickets_touched", "warnings"):
        assert applied[part] == preview[part], part

    after = await _counts()
    assert after["tz_items"] == 191
    assert after["ticket_tz_links"] == pairs
    assert after["tz_link_imports"] == pairs
    assert after["notifications"] == before["notifications"] == 0
    assert after["watchers"] == before["watchers"]
    assert after["ticket_assignees"] == before["ticket_assignees"] == 0
    assert after["cycle_tickets"] == before["cycle_tickets"] == 0
    assert after["activity_events"] == before["activity_events"] + touched
    # No ticket field but its ТЗ links changed (status, cycle, phase, updated_at, text).
    assert await _ticket_snapshot() == tickets_before

    by_code = {i["id"]: i for i in doc["tz_requirements"]}
    async with SessionLocal() as db:
        items = list((await db.execute(select(TzItem))).scalars())
        links = list((await db.execute(select(TicketTzLink))).scalars())
        events = list(
            (
                await db.execute(select(ActivityEvent).where(ActivityEvent.kind == "TZ_CHANGE"))
            ).scalars()
        )
        provenance = list((await db.execute(select(TzLinkImport))).scalars())
        tickets = list((await db.execute(select(Ticket))).scalars())
    assert {i.code for i in items} == set(by_code)
    assert len({i.section for i in items}) == 16
    assert {i.code for i in items if i.optional} == {c for c, i in by_code.items() if i["optional"]}
    assert all(i.section == "VOICE" for i in items if i.optional)
    for item in items:
        f = by_code[item.code]
        assert item.text.encode() == f["text"].encode()  # byte for byte, never rewritten
        assert (item.section, item.optional, item.spec_line) == (
            f["section"],
            f["optional"],
            f["spec_line"],
        )
        assert item.status == "NOT_STARTED"
        assert item.status_set_by is None and item.status_set_at is None
    assert all(link.created_by == lead.id for link in links)
    assert len(provenance) == pairs
    assert len(events) == touched
    assert all(e.actor_id == lead.id for e in events)
    assert all(e.payload_json["removed"] == [] for e in events)
    assert sum(len(e.payload_json["added"]) for e in events) == pairs

    # The links are exactly the file's pairs: ticket by its title, as the roadmap import made it.
    code_of = {i.id: i.code for i in items}
    title_of = {t.id: t.title for t in tickets}
    got = {(title_of[link.ticket_id], code_of[link.tz_item_id]) for link in links}
    want = {(t["title"], r) for t in _file_tickets(doc) for r in t["tz_refs"]}
    assert got == want

    # Coverage right after: every required item linked, nothing done, nothing differs.
    r = await client.get(f"{BASE}/tz", headers=lead_auth)
    assert r.status_code == 200, r.text
    ov = r.json()
    required = sum(1 for i in doc["tz_requirements"] if not i["optional"])
    assert required == 183
    assert ov["overall"]["total"] == required
    assert ov["overall"]["by_status"]["NOT_STARTED"] == required
    assert ov["overall"]["linked"] == required
    assert (ov["overall"]["done_pct"], ov["overall"]["linked_pct"]) == (0, 100)
    assert ov["overall"]["dropped"] == 0
    assert ov["uncovered"] == []
    assert ov["differs_count"] == 0
    voice = next(s for s in ov["sections"] if s["code"] == "VOICE")
    assert (voice["total"], voice["optional_count"]) == (0, 8)
    r = await client.get(f"{BASE}/tz", params={"scope": "all"}, headers=lead_auth)
    assert r.status_code == 200, r.text
    assert (r.json()["overall"]["total"], r.json()["overall"]["linked"]) == (191, 191)
