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

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text

from src.core.db import SessionLocal
from src.core.tz_codes import code_key
from src.models import ActivityEvent, Ticket, TicketImport, TicketTzLink, TzItem, TzLinkImport
from src.services import roadmap_service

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


# ── Task 2: idempotency, the team's edits win, bad, empty and oversize files ─


async def _both_imported(client: AsyncClient, lead_auth: dict) -> dict:
    """The roadmap, then the ТЗ, both applied; returns the ТЗ apply report."""
    await _import_roadmap(client, lead_auth)
    return await _tz_ok(client, lead_auth, _tz_doc(), apply=True)


async def _imported_tickets() -> list[tuple[int, int, str, list]]:
    """(ticket_imports.id, ticket id, title, stored refs) of every imported ticket, by ticket id."""
    async with SessionLocal() as db:
        rows = (
            await db.execute(
                select(TicketImport.id, Ticket.id, Ticket.title, TicketImport.tz_refs)
                .join(Ticket, Ticket.id == TicketImport.ticket_id)
                .order_by(Ticket.id)
            )
        ).all()
    return [tuple(r) for r in rows]


async def _links_of(ticket_id: int) -> set[str]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(TzItem.code)
            .join(TicketTzLink, TicketTzLink.tz_item_id == TzItem.id)
            .where(TicketTzLink.ticket_id == ticket_id)
        )
        return set(rows.scalars())


async def _tz_events(ticket_id: int) -> list[ActivityEvent]:
    async with SessionLocal() as db:
        return list(
            (
                await db.execute(
                    select(ActivityEvent)
                    .where(ActivityEvent.ticket_id == ticket_id, ActivityEvent.kind == "TZ_CHANGE")
                    .order_by(ActivityEvent.id)
                )
            ).scalars()
        )


async def test_a_second_preview_and_apply_change_nothing(client: AsyncClient, lead_auth):
    doc = _tz_doc()
    await _both_imported(client, lead_auth)
    pairs = len(_expected_pairs(doc))
    counts = await _counts()
    tickets = await _ticket_snapshot()
    for apply in (False, True):
        report = await _tz_ok(client, lead_auth, doc, apply=apply)
        assert report["applied"] is apply
        assert report["items"] == {"create": 0, "unchanged": 191, "differs": 0}
        assert {r["action"] for r in report["item_rows"]} == {"unchanged"}
        assert report["links"] == {"add": 0, "already": pairs, "skipped_removed": 0}
        assert report["tickets_touched"] == 0
        assert report["warnings"] == []
        assert await _counts() == counts  # no new row in any table, no new event
        assert await _ticket_snapshot() == tickets


async def test_a_link_a_teammate_removed_is_never_put_back(
    client: AsyncClient, lead_auth, member_auth
):
    doc = _tz_doc()
    await _both_imported(client, lead_auth)
    pairs = len(_expected_pairs(doc))
    _, ticket_id, _, refs = next(r for r in await _imported_tickets() if len(r[3]) >= 2)
    key = f"UL-{ticket_id}"
    removed, kept = refs[0], refs[1:]
    r = await client.patch(f"{BASE}/tickets/{key}", json={"tz_refs": kept}, headers=member_auth)
    assert r.status_code == 200, r.text
    assert removed not in await _links_of(ticket_id)

    for apply in (False, True):
        report = await _tz_ok(client, lead_auth, doc, apply=apply)
        assert report["links"] == {"add": 0, "already": pairs - 1, "skipped_removed": 1}
        assert report["link_skips"] == [{"ticket_key": key, "code": removed}]
        assert report["tickets_touched"] == 0
        assert removed not in await _links_of(ticket_id)
    assert await _links_of(ticket_id) == set(kept)


async def test_a_status_the_lead_set_survives_a_reimport(client: AsyncClient, lead, lead_auth):
    await _both_imported(client, lead_auth)
    r = await client.patch(
        f"{BASE}/tz/items/TZ-CHAT-03", json={"status": "DONE"}, headers=lead_auth
    )
    assert r.status_code == 200, r.text
    async with SessionLocal() as db:
        item = (await db.execute(select(TzItem).where(TzItem.code == "TZ-CHAT-03"))).scalar_one()
        set_by, set_at, text_before = item.status_set_by, item.status_set_at, item.text
    assert set_by == lead.id and set_at is not None

    report = await _tz_ok(client, lead_auth, _tz_doc(), apply=True)
    assert report["items"]["unchanged"] == 191
    async with SessionLocal() as db:
        item = (await db.execute(select(TzItem).where(TzItem.code == "TZ-CHAT-03"))).scalar_one()
    assert (item.status, item.status_set_by, item.status_set_at, item.text) == (
        "DONE",
        set_by,
        set_at,
        text_before,
    )


async def test_the_tz_can_come_first_and_a_later_import_adds_the_links(
    client: AsyncClient, lead_auth
):
    doc = _tz_doc()
    first = await _tz_ok(client, lead_auth, doc, apply=True)
    assert first["items"] == {"create": 191, "unchanged": 0, "differs": 0}
    assert first["links"] == {"add": 0, "already": 0, "skipped_removed": 0}
    assert first["tickets_touched"] == 0
    assert (await _counts())["ticket_tz_links"] == 0

    await _import_roadmap(client, lead_auth)
    again = await _tz_ok(client, lead_auth, doc, apply=True)
    assert again["items"] == {"create": 0, "unchanged": 191, "differs": 0}
    assert again["links"] == {"add": len(_expected_pairs(doc)), "already": 0, "skipped_removed": 0}
    assert again["tickets_touched"] == _tickets_with_refs(doc)
    assert (await _counts())["ticket_tz_links"] == len(_expected_pairs(doc))


async def test_a_link_made_by_hand_counts_as_already_and_is_recorded(
    client: AsyncClient, lead_auth, member, member_auth
):
    doc = _tz_doc()
    await _tz_ok(client, lead_auth, doc, apply=True)  # the items, no links yet
    await _import_roadmap(client, lead_auth)
    import_id, ticket_id, _, refs = next(r for r in await _imported_tickets() if len(r[3]) == 1)
    r = await client.patch(
        f"{BASE}/tickets/UL-{ticket_id}", json={"tz_refs": refs}, headers=member_auth
    )
    assert r.status_code == 200, r.text
    assert len(await _tz_events(ticket_id)) == 1

    report = await _tz_ok(client, lead_auth, doc, apply=True)
    assert report["links"] == {
        "add": len(_expected_pairs(doc)) - 1,
        "already": 1,
        "skipped_removed": 0,
    }
    assert report["tickets_touched"] == _tickets_with_refs(doc) - 1
    events = await _tz_events(ticket_id)
    assert len(events) == 1 and events[0].actor_id == member.id  # no second TZ_CHANGE
    async with SessionLocal() as db:
        recorded = (
            await db.execute(
                select(TzItem.code)
                .join(TzLinkImport, TzLinkImport.tz_item_id == TzItem.id)
                .where(TzLinkImport.ticket_import_id == import_id)
            )
        ).scalars()
        assert list(recorded) == refs
    # Recorded, so removing it now makes it a removed link a re-import leaves alone.
    r = await client.patch(
        f"{BASE}/tickets/UL-{ticket_id}", json={"tz_refs": []}, headers=member_auth
    )
    assert r.status_code == 200, r.text
    report = await _tz_ok(client, lead_auth, doc)
    assert report["link_skips"] == [{"ticket_key": f"UL-{ticket_id}", "code": refs[0]}]


async def test_an_item_that_differs_is_reported_and_kept(client: AsyncClient, lead_auth):
    doc = _tz_doc()
    await _tz_ok(client, lead_auth, doc, apply=True)
    changed = _tz_doc()
    by_code = {i["id"]: i for i in changed["tz_requirements"]}
    by_code["TZ-CHAT-03"]["text"] += " (v2)"
    by_code["TZ-CHAT-04"]["optional"] = not by_code["TZ-CHAT-04"]["optional"]
    by_code["TZ-CHAT-05"]["spec_line"] += 1000
    by_code["TZ-CHAT-06"]["text"] = " " + by_code["TZ-CHAT-06"]["text"]  # never trimmed
    async with SessionLocal() as db:
        stored_before = {
            i.code: (i.text, i.optional, i.spec_line, i.updated_at)
            for i in (await db.execute(select(TzItem))).scalars()
        }

    for apply in (False, True):
        report = await _tz_ok(client, lead_auth, changed, apply=apply)
        assert report["items"] == {"create": 0, "unchanged": 187, "differs": 4}
        rows = {r["code"]: r for r in report["item_rows"]}
        assert rows["TZ-CHAT-03"] == {"code": "TZ-CHAT-03", "action": "differs", "fields": ["text"]}
        assert rows["TZ-CHAT-04"]["fields"] == ["optional"]
        assert rows["TZ-CHAT-05"]["fields"] == ["spec_line"]
        assert rows["TZ-CHAT-06"]["fields"] == ["text"]
    async with SessionLocal() as db:
        stored_after = {
            i.code: (i.text, i.optional, i.spec_line, i.updated_at)
            for i in (await db.execute(select(TzItem))).scalars()
        }
    assert stored_after == stored_before


async def test_malformed_and_unknown_stored_refs_are_warnings(client: AsyncClient, lead_auth):
    doc = _tz_doc()
    await _import_roadmap(client, lead_auth)
    rows = await _imported_tickets()
    bad_import, bad_ticket, _, bad_refs = next(r for r in rows if r[3])
    unknown_import, unknown_ticket, _, unknown_refs = next(
        r for r in rows if r[3] and r[1] != bad_ticket
    )
    async with SessionLocal() as db:
        for import_id, refs in (
            (bad_import, [*bad_refs, "chat"]),
            (unknown_import, [*unknown_refs, "TZ-ZZ-01"]),
        ):
            await db.execute(
                text("UPDATE ticket_imports SET tz_refs = :refs WHERE id = :id"),
                {"refs": json.dumps(refs), "id": import_id},
            )
        await db.commit()

    report = await _tz_ok(client, lead_auth, doc, apply=True)
    assert report["links"]["add"] == len(_expected_pairs(doc))  # the import went on
    assert len(report["warnings"]) == 2
    malformed = next(w for w in report["warnings"] if w.startswith(f"UL-{bad_ticket}:"))
    unknown = next(w for w in report["warnings"] if w.startswith(f"UL-{unknown_ticket}:"))
    assert "chat" not in malformed  # the ref is not echoed
    assert "TZ-ZZ-01" in unknown
    assert await _links_of(bad_ticket) == set(bad_refs)


async def test_a_ticket_near_the_30_link_cap_gets_what_fits(client: AsyncClient, lead_auth):
    doc = _tz_doc()
    await _tz_ok(client, lead_auth, doc, apply=True)
    await _import_roadmap(client, lead_auth)
    import_id, ticket_id, _, refs = next(r for r in await _imported_tickets() if len(r[3]) == 10)
    others = [i["id"] for i in doc["tz_requirements"] if i["id"] not in refs][:25]
    r = await client.patch(
        f"{BASE}/tickets/UL-{ticket_id}", json={"tz_refs": others}, headers=lead_auth
    )
    assert r.status_code == 200, r.text

    report = await _tz_ok(client, lead_auth, doc, apply=True)
    assert report["links"]["add"] == len(_expected_pairs(doc)) - 5
    linked = await _links_of(ticket_id)
    assert len(linked) == 30
    added, left_out = refs[:5], refs[5:]
    assert linked == set(others) | set(added)
    warning = next(w for w in report["warnings"] if w.startswith(f"UL-{ticket_id}:"))
    assert all(code in warning for code in left_out)
    assert not any(code in warning for code in added)
    async with SessionLocal() as db:
        recorded = set(
            (
                await db.execute(
                    select(TzItem.code)
                    .join(TzLinkImport, TzLinkImport.tz_item_id == TzItem.id)
                    .where(TzLinkImport.ticket_import_id == import_id)
                )
            ).scalars()
        )
    assert recorded == set(added)  # the left-out ones can be added once there is room


async def _second_import_row(ticket_id: int, refs: list[str], n: int = 2) -> int:
    """A second (or `n`-th) `ticket_imports` row on a ticket that already has one (nothing makes
    `ticket_imports.ticket_id` unique); returns its id."""
    async with SessionLocal() as db:
        row = TicketImport(
            ticket_id=ticket_id,
            source=roadmap_service.IMPORT_SOURCE,
            source_key=f"row-{n}-{ticket_id}",
            tz_refs=refs,
        )
        db.add(row)
        await db.commit()
        return row.id


async def _recorded_for(import_id: int) -> set[str]:
    async with SessionLocal() as db:
        return set(
            (
                await db.execute(
                    select(TzItem.code)
                    .join(TzLinkImport, TzLinkImport.tz_item_id == TzItem.id)
                    .where(TzLinkImport.ticket_import_id == import_id)
                )
            ).scalars()
        )


async def test_two_import_rows_on_one_ticket_merge_their_links(client: AsyncClient, lead_auth):
    """WR-01: the adds of two `ticket_imports` rows on one ticket merge into one write (one
    `TZ_CHANGE`); neither row's links are lost or later reported as removed."""
    doc = _tz_doc()
    await _tz_ok(client, lead_auth, doc, apply=True)  # the items, no links yet
    await _import_roadmap(client, lead_auth)
    first_import, ticket_id, _, refs = next(
        r for r in await _imported_tickets() if 2 <= len(r[3]) <= 5
    )
    extra = [i["id"] for i in doc["tz_requirements"] if i["id"] not in refs][:3]
    second_import = await _second_import_row(ticket_id, [refs[0], *extra])
    pairs = len(_expected_pairs(doc))

    report = await _tz_ok(client, lead_auth, doc, apply=True)
    # refs[0] is added by the first row and is already there for the second.
    assert report["links"] == {"add": pairs + len(extra), "already": 1, "skipped_removed": 0}
    assert report["tickets_touched"] == _tickets_with_refs(doc)
    assert await _links_of(ticket_id) == set(refs) | set(extra)
    assert len(await _tz_events(ticket_id)) == 1
    assert await _recorded_for(first_import) == set(refs)
    assert await _recorded_for(second_import) == {refs[0], *extra}

    again = await _tz_ok(client, lead_auth, doc, apply=True)
    assert again["links"] == {"add": 0, "already": pairs + len(extra) + 1, "skipped_removed": 0}
    assert again["tickets_touched"] == 0
    assert again["link_skips"] == []
    assert await _links_of(ticket_id) == set(refs) | set(extra)


async def test_two_import_rows_on_one_ticket_share_the_30_link_room(client: AsyncClient, lead_auth):
    """WR-01: the first row's adds count against the second row's room, so the merged write never
    goes over 30 links (it would abort the whole apply with `invalid_tz_refs`)."""
    doc = _tz_doc()
    await _tz_ok(client, lead_auth, doc, apply=True)
    await _import_roadmap(client, lead_auth)
    _, ticket_id, _, refs = next(r for r in await _imported_tickets() if len(r[3]) == 10)
    extra = [i["id"] for i in doc["tz_requirements"] if i["id"] not in refs][:25]
    second_import = await _second_import_row(ticket_id, extra)

    report = await _tz_ok(client, lead_auth, doc, apply=True)
    linked = await _links_of(ticket_id)
    assert len(linked) == 30
    assert linked == set(refs) | set(extra[:20])
    warning = next(w for w in report["warnings"] if w.startswith(f"UL-{ticket_id}:"))
    assert all(code in warning for code in extra[20:])
    assert await _recorded_for(second_import) == set(extra[:20])


async def test_a_link_removed_after_one_row_recorded_it_is_not_put_back_by_another(
    client: AsyncClient, lead_auth, member_auth
):
    """WR-01: a link the first row recorded and a teammate removed stays removed, even when a
    second row on the same ticket names the same code."""
    doc = _tz_doc()
    await _both_imported(client, lead_auth)
    _, ticket_id, _, refs = next(r for r in await _imported_tickets() if len(r[3]) >= 2)
    key = f"UL-{ticket_id}"
    removed, kept = refs[0], refs[1:]
    r = await client.patch(f"{BASE}/tickets/{key}", json={"tz_refs": kept}, headers=member_auth)
    assert r.status_code == 200, r.text
    await _second_import_row(ticket_id, [removed])

    report = await _tz_ok(client, lead_auth, doc, apply=True)
    # One skip per ticket and code, but each row's pair is counted (R2 IN-03): every (import row,
    # code) pair is counted once, under add, already or skipped_removed.
    assert report["link_skips"] == [{"ticket_key": key, "code": removed}]
    pairs = len(_expected_pairs(doc)) + 1  # the second row's one pair
    assert report["links"] == {"add": 0, "already": pairs - 2, "skipped_removed": 2}
    assert sum(report["links"].values()) == pairs
    assert await _links_of(ticket_id) == set(kept)


async def test_two_rows_on_one_ticket_give_each_warning_once(client: AsyncClient, lead_auth):
    """R2 IN-03: rows on one ticket that name the same unknown code and the same malformed ref,
    or that both run out of room, give one warning line each, not one per row."""
    doc = _tz_doc()
    await _tz_ok(client, lead_auth, doc, apply=True)
    await _import_roadmap(client, lead_auth)
    _, ticket_id, _, refs = next(r for r in await _imported_tickets() if len(r[3]) == 10)
    key = f"UL-{ticket_id}"
    extra = [i["id"] for i in doc["tz_requirements"] if i["id"] not in refs][:25]
    for n in (2, 3):
        await _second_import_row(ticket_id, ["TZ-ZZ-99", "nope", *extra], n)

    report = await _tz_ok(client, lead_auth, doc)
    mine = [w for w in report["warnings"] if w.startswith(f"{key}:")]
    assert mine == [
        f"{key}: a ТЗ ref that is not a ТЗ code; skipped.",
        f"{key}: no ТЗ item has the code TZ-ZZ-99; not linked.",
        f"{key}: would go over 30 ТЗ links; "
        f"{', '.join(sorted(extra[20:], key=code_key))} not linked.",
    ]
    # The second extra row adds nothing: the first one's 20 adds are already counted for it.
    pairs = len(_expected_pairs(doc)) + 2 * len(extra)
    links = report["links"]
    assert links["add"] == len(_expected_pairs(doc)) + 20
    assert links["already"] == 20 and links["skipped_removed"] == 0
    assert sum(links.values()) == pairs - 2 * 5  # the 5 left out on each row are not counted


def _one(**fields) -> dict:
    item = {
        "id": "TZ-CHAT-03",
        "section": "CHAT",
        "text": "Текст",
        "optional": False,
        "spec_line": 46,
    }
    item.update(fields)
    return item


def _items(*items: dict) -> dict:
    return {"tz_requirements": list(items)}


async def _invalid(client: AsyncClient, auth: dict, document) -> list[dict]:
    before = await _counts()
    r = await _import_tz(client, auth, document, apply=True)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_tz_file"
    assert r.json()["detail"] == "This file doesn't match the ТЗ format."
    assert await _counts() == before
    return r.json()["errors"]


@pytest.mark.parametrize(
    ("document", "path"),
    [
        ({"tz_requirements": {"a": 1}}, "tz_requirements"),
        ({"tz_requirements": None}, "tz_requirements"),
        ({"tz_requirements": ["TZ-CHAT-03"]}, "tz_requirements[0]"),
        (_items(_one(colour="red")), "tz_requirements[0].colour"),
        (
            _items(
                _one(id="TZ-CHAT-01"),
                _one(id="TZ-CHAT-02"),
                _one(id="TZ-CHAT-04"),
                _one(id="CHAT-03"),
            ),
            "tz_requirements[3].id",
        ),
        (_items(_one(id=3)), "tz_requirements[0].id"),
        (_items(_one(id="tz-chaſ-03")), "tz_requirements[0].id"),  # noqa: RUF001
        (_items(_one(section="WS")), "tz_requirements[0].section"),
        (_items(_one(), _one(id=" tz-chat-03 ")), "tz_requirements[1].id"),
        (_items(_one(text="")), "tz_requirements[0].text"),
        (_items(_one(text="   ")), "tz_requirements[0].text"),
        (_items(_one(text="x" * 2001)), "tz_requirements[0].text"),
        (_items(_one(optional=1)), "tz_requirements[0].optional"),
        (_items(_one(optional="true")), "tz_requirements[0].optional"),
        (_items(_one(spec_line=46.0)), "tz_requirements[0].spec_line"),
        (_items(_one(spec_line="46")), "tz_requirements[0].spec_line"),
        (_items(_one(spec_line=0)), "tz_requirements[0].spec_line"),
        (_items(_one(spec_line=1_000_001)), "tz_requirements[0].spec_line"),
        (_items(_one(spec_line=True)), "tz_requirements[0].spec_line"),
        ([_one()], "document"),
        ("tz", "document"),
    ],
    ids=[
        "not-a-list",
        "null",
        "item-not-an-object",
        "unknown-key",
        "bad-id",
        "id-a-number",
        "id-not-ascii",
        "wrong-section",
        "duplicate-code",
        "empty-text",
        "blank-text",
        "text-too-long",
        "optional-int",
        "optional-str",
        "spec-line-float",
        "spec-line-str",
        "spec-line-zero",
        "spec-line-huge",
        "spec-line-bool",
        "document-a-list",
        "document-a-string",
    ],
)
async def test_an_invalid_document_names_the_path(
    client: AsyncClient, lead_auth, document, path: str
):
    errors = await _invalid(client, lead_auth, document)
    assert path in [e["path"] for e in errors], errors
    assert all(set(e) == {"path", "message"} for e in errors)


async def test_errors_are_capped_at_50(client: AsyncClient, lead_auth):
    doc = _items(*(_one(id=f"bad-{n}") for n in range(60)))
    errors = await _invalid(client, lead_auth, doc)
    assert len(errors) == 50


async def test_errors_never_echo_the_document(client: AsyncClient, lead_auth):
    doc = _items(
        _one(id="<script>alert(1)</script>", text="<script>alert(1)</script>"),
        {**_one(id="TZ-CHAT-04"), "<script>": "x"},
    )
    r = await _import_tz(client, lead_auth, doc)
    assert r.status_code == 422, r.text
    assert "<script>" not in r.text
    assert "alert" not in r.text
    assert "tz_requirements[1].?" in [e["path"] for e in r.json()["errors"]]


async def test_text_length_counts_code_points(client: AsyncClient, lead_auth):
    text_2000 = "Ж" * 2000
    assert len(text_2000.encode()) == 4000
    report = await _tz_ok(client, lead_auth, _items(_one(text=text_2000)), apply=True)
    assert report["items"]["create"] == 1
    async with SessionLocal() as db:
        item = (await db.execute(select(TzItem))).scalar_one()
    assert item.text == text_2000
    errors = await _invalid(client, lead_auth, _items(_one(id="TZ-CHAT-04", text="Ж" * 2001)))
    assert [e["path"] for e in errors] == ["tz_requirements[0].text"]


@pytest.mark.parametrize(
    ("document", "message"),
    [
        ({}, "Field required"),
        ({"name": "tracker-ui", "version": "1.0.0"}, "Field required"),  # a package.json
        ({"phases": [], "backlog": []}, "Field required"),  # a roadmap file without the ТЗ
        ({"tz_requirements": []}, "List should have at least 1 item after validation, not 0"),
    ],
    ids=["no-key", "another-file", "roadmap-only", "empty-list"],
)
async def test_a_file_without_the_tz_list_is_invalid(
    client: AsyncClient, lead_auth, document, message
):
    """WR-02 (api-surface): the wrong file is refused, never imported as an empty ТЗ (which would
    still run the link phase and commit)."""
    await _import_roadmap(client, lead_auth)
    errors = await _invalid(client, lead_auth, document)
    assert errors == [{"path": "tz_requirements", "message": message}]


async def test_other_top_level_keys_are_ignored(client: AsyncClient, lead_auth):
    doc = {"phases": "not even a list", "version": 3, **_items(_one())}
    report = await _tz_ok(client, lead_auth, doc)
    assert report["items"]["create"] == 1


async def _lead_user(lead_id: int):
    from src.models import User

    async with SessionLocal() as db:
        return await db.get(User, lead_id)


async def test_the_size_cap_is_two_megabytes(lead):
    from src.core.errors import PayloadTooLargeError
    from src.services import tz_service

    user = await _lead_user(lead.id)
    async with SessionLocal() as db:
        with pytest.raises(PayloadTooLargeError) as exc:
            await tz_service.import_tz(db, actor=user, document=_tz_doc(), document_bytes=2_097_153)
        assert exc.value.code == "payload_too_large"
        report = await tz_service.import_tz(
            db, actor=user, document=_tz_doc(), document_bytes=2_097_152
        )
        assert report.items.create == 191
        with pytest.raises(PayloadTooLargeError, match="as compact JSON"):
            await tz_service.import_tz(
                db, actor=user, document={"tz_requirements": [], "pad": "x" * 2_100_000}
            )


def _doc_of_size(size: int) -> dict:
    """A document whose compact JSON (the service's measure) is exactly `size` bytes."""
    doc = {**_items(_one()), "pad": ""}
    base = len(json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode())
    doc["pad"] = "x" * (size - base)
    return doc


async def test_the_rest_cap_counts_the_document_not_the_request(client: AsyncClient, lead_auth):
    report = await _tz_ok(client, lead_auth, _doc_of_size(2_097_152))
    assert report["items"]["create"] == 1
    r = await _import_tz(client, lead_auth, _doc_of_size(2_097_153))
    assert r.status_code == 413, r.text
    assert r.json()["code"] == "payload_too_large"


async def test_an_oversize_body_is_413_before_it_is_parsed(client: AsyncClient, lead_auth):
    big = b'{"document": {"tz_requirements": [], "pad": "' + b"x" * (2_097_152 + 8192) + b'"}}'
    r = await client.post(
        f"{BASE}/tz/import", content=big, headers={**lead_auth, "Content-Type": "application/json"}
    )
    assert r.status_code == 413, r.text
    assert r.json()["code"] == "payload_too_large"
    assert r.json()["detail"].startswith("The request is over 2,101,248 bytes")

    async def chunks():  # no Content-Length: the running count stops the read
        for _ in range(40):
            yield b"x" * 100_000

    r = await client.post(
        f"{BASE}/tz/import",
        content=chunks(),
        headers={**lead_auth, "Content-Type": "application/json"},
    )
    assert r.status_code == 413, r.text


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (b"{not json", "The request body is not JSON."),
        (b"\xff\xfe", "The request body is not JSON."),
        (
            b'{"document": {"tz_requirements": [], "x": ' + b"[" * 40 + b"]" * 40 + b"}}",
            "The JSON nests deeper than 32 levels.",
        ),
    ],
    ids=["malformed", "not-utf8", "too-deep"],
)
async def test_a_body_that_is_not_json_is_invalid_tz_file(
    client: AsyncClient, lead_auth, body: bytes, message: str
):
    r = await client.post(
        f"{BASE}/tz/import", content=body, headers={**lead_auth, "Content-Type": "application/json"}
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_tz_file"
    assert r.json()["errors"] == [{"path": "document", "message": message}]


@pytest.mark.parametrize("body", [{}, {"document": {}, "apply": [1]}])
async def test_a_body_without_document_or_with_a_bad_apply_is_invalid_input(
    client: AsyncClient, lead_auth, body: dict
):
    r = await client.post(f"{BASE}/tz/import", json=body, headers=lead_auth)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_input"


@pytest.mark.parametrize("apply", ["yes", "true", "on", "1", 1])
async def test_an_apply_that_is_not_a_json_boolean_is_refused_and_writes_nothing(
    client: AsyncClient, lead_auth, apply
):
    """WR-01 (api-surface): the one flag that turns a preview into a write is strict, so a lax
    `"yes"` or `1` is 422 `invalid_input`, never an apply of the real file."""
    await _import_roadmap(client, lead_auth)
    before = await _counts()
    r = await client.post(
        f"{BASE}/tz/import", json={"document": _tz_doc(), "apply": apply}, headers=lead_auth
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_input"
    assert await _counts() == before


@pytest.mark.parametrize(
    "body",
    [b"{not json", b'{"document": {"tz_requirements": [{"id": 1}]}}', b"x" * 3_000_000],
    ids=["not-json", "malformed", "oversize"],
)
async def test_a_member_is_403_before_the_body_is_read(client: AsyncClient, member_auth, body):
    before = await _counts()
    r = await client.post(
        f"{BASE}/tz/import",
        content=body,
        headers={**member_auth, "Content-Type": "application/json"},
    )
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"
    assert await _counts() == before


async def test_a_lead_whose_row_is_gone_after_the_upload_is_403(
    client: AsyncClient, lead_auth, lead, monkeypatch
):
    from src.api.v1 import import_body

    real_read = import_body.read_capped_body

    async def read_then_drop_the_user(request, **kwargs):
        body = await real_read(request, **kwargs)
        async with SessionLocal() as db:
            await db.execute(text("DELETE FROM users WHERE id = :id"), {"id": lead.id})
            await db.commit()
        return body

    monkeypatch.setattr(import_body, "read_capped_body", read_then_drop_the_user)
    r = await _import_tz(client, lead_auth, _tz_doc(), apply=True)
    assert r.status_code == 403, r.text
    assert (await _counts())["tz_items"] == 0


async def test_the_crediting_lead_must_be_an_active_non_system_lead(lead, member):
    from src.core.errors import ForbiddenError
    from src.services import tz_service
    from src.services.authz import SYSTEM

    one = _items(_one())
    async with SessionLocal() as db:
        with pytest.raises(ForbiddenError):
            await tz_service.import_tz(db, actor=member, document=one)
        with pytest.raises(ForbiddenError):  # SYSTEM with no lead to credit
            await tz_service.import_tz(db, actor=SYSTEM, document=one)
        with pytest.raises(ForbiddenError):
            await tz_service.import_tz(db, actor=SYSTEM, document=one, lead=member)
        boss = await db.get(type(lead), lead.id)
        boss.is_system = True
        with pytest.raises(ForbiddenError):
            await tz_service.import_tz(db, actor=SYSTEM, document=one, lead=boss)
        boss.is_system = False
        boss.is_active = False
        with pytest.raises(ForbiddenError):
            await tz_service.import_tz(db, actor=SYSTEM, document=one, lead=boss)
        boss.is_active = True
        report = await tz_service.import_tz(db, actor=SYSTEM, document=one, lead=boss)
        assert report.items.create == 1


async def test_nobody_is_told_assigned_or_moved_even_with_watchers(
    client: AsyncClient, lead_auth, member, member_auth
):
    """T-05.3-19: with a teammate watching and assigned to every touched ticket, the import still
    writes no Notification row (`notify=False`), and adds no watcher or assignee."""
    doc = _tz_doc()
    await _import_roadmap(client, lead_auth)
    touched = [r for r in await _imported_tickets() if r[3]]
    for _, ticket_id, _, _ in touched[:20]:
        r = await client.post(f"{BASE}/tickets/UL-{ticket_id}/watch", headers=member_auth)
        assert r.status_code == 204, r.text
    _, assigned_id, _, _ = touched[20]
    r = await client.patch(
        f"{BASE}/tickets/UL-{assigned_id}", json={"assignees": [member.id]}, headers=lead_auth
    )
    assert r.status_code == 200, r.text
    before = await _counts()
    tickets = await _ticket_snapshot()

    report = await _tz_ok(client, lead_auth, doc, apply=True)
    assert report["tickets_touched"] == _tickets_with_refs(doc)
    after = await _counts()
    assert after["notifications"] == before["notifications"]
    assert after["watchers"] == before["watchers"]
    assert after["ticket_assignees"] == before["ticket_assignees"]
    assert after["cycle_tickets"] == before["cycle_tickets"]
    assert await _ticket_snapshot() == tickets


# ── Task 3: the CLI `import-tz` (a file or stdin, as an active lead) ─────────


def _tz_cli_db(tmp_path: Path) -> Path:
    """A CLI DB with boss (lead), exlead (deactivated lead) and worker (member), and the roadmap
    imported by boss."""
    from .test_cli import _cli
    from .test_roadmap_import import _cli_db

    db = _cli_db(tmp_path)
    r = _cli(db, "import-roadmap", "--file", str(FIXTURE), "--as", "boss", "--apply")
    assert r.returncode == 0, r.stdout + r.stderr
    return db


def _tz_cli(tmp_path: Path, *args: str, input: str | None = None):
    from .test_cli import _cli

    return _cli(tmp_path, "import-tz", *args, input=input)


def _tz_cli_counts(tmp_path: Path) -> dict[str, int]:
    from .test_roadmap_import import _sql

    return {
        table: _sql(tmp_path, f"SELECT COUNT(*) FROM {table}")[0][0]
        for table in (
            "tz_items",
            "ticket_tz_links",
            "tz_link_imports",
            "activity_events",
            "notifications",
        )
    }


def test_cli_previews_then_applies_as_the_lead(tmp_path: Path):
    doc = _tz_doc()
    pairs, touched = len(_expected_pairs(doc)), _tickets_with_refs(doc)
    db = _tz_cli_db(tmp_path)
    before = _tz_cli_counts(db)

    r = _tz_cli(db, "--file", str(FIXTURE), "--as", "boss")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "items: 191 to create, 0 unchanged, 0 differ" in r.stdout
    assert f"links: {pairs} to add, 0 already linked, 0 removed since (skipped)" in r.stdout
    assert f"tickets: {touched} get links" in r.stdout
    assert "warnings: 0" in r.stdout
    assert "--apply" in r.stdout
    assert _tz_cli_counts(db) == before

    r = _tz_cli(db, "--file", str(FIXTURE), "--as", "BOSS", "--apply")  # any letter case
    assert r.returncode == 0, r.stdout + r.stderr
    assert "import-tz (applied, lead boss)" in r.stdout
    counts = _tz_cli_counts(db)
    assert (counts["tz_items"], counts["ticket_tz_links"], counts["tz_link_imports"]) == (
        191,
        pairs,
        pairs,
    )
    assert counts["activity_events"] == before["activity_events"] + touched
    assert counts["notifications"] == before["notifications"]

    r = _tz_cli(db, "--file", str(FIXTURE), "--as", "boss", "--apply")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "items: 0 to create, 191 unchanged" in r.stdout
    assert f"links: 0 to add, {pairs} already linked" in r.stdout
    assert "tickets: 0 get links" in r.stdout
    assert _tz_cli_counts(db) == counts


def test_cli_reads_the_file_from_stdin(tmp_path: Path):
    from .test_cli import _cli, _run

    doc = _tz_doc()
    db = _tz_cli_db(tmp_path)
    before = _tz_cli_counts(db)
    r = _tz_cli(db, "--file", "-", "--as", "boss", input=FIXTURE.read_text(encoding="utf-8"))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "items: 191 to create" in r.stdout
    assert f"links: {len(_expected_pairs(doc))} to add" in r.stdout
    assert f"tickets: {_tickets_with_refs(doc)} get links" in r.stdout
    assert _tz_cli_counts(db) == before

    r = _tz_cli(db, "--file", "-", "--as", "boss", "--apply", input="x" * 2_097_153)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "(code: payload_too_large)" in r.stderr
    assert "Traceback" not in r.stderr
    assert _tz_cli_counts(db) == before
    # The helpers still run without stdin for every other caller.
    assert _run(db, "-c", "print('ok')").stdout.strip() == "ok"
    assert _cli(db, "import-tz", "--help").returncode == 0


def test_cli_refuses_anyone_but_an_active_lead(tmp_path: Path):
    import re

    db = _tz_cli_db(tmp_path)
    before = _tz_cli_counts(db)
    for username, code in (
        ("nobody", "not_found"),
        ("exlead", "forbidden"),
        ("worker", "forbidden"),
        ("github", "system_user"),
        ("GitHub", "system_user"),
    ):
        r = _tz_cli(db, "--file", str(FIXTURE), "--as", username, "--apply")
        assert r.returncode == 1, username + r.stdout + r.stderr
        assert re.search(rf"^error: .+ \(code: {code}\)$", r.stderr, re.MULTILINE), r.stderr
        assert "Traceback" not in r.stderr
        assert _tz_cli_counts(db) == before


def test_cli_lists_the_first_ten_problems_of_a_malformed_file(tmp_path: Path):
    db = _tz_cli_db(tmp_path)
    doc = _tz_doc()
    for item in doc["tz_requirements"][:60]:
        item["id"] = "chat"
    bad = db / "bad.json"
    bad.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    before = _tz_cli_counts(db)
    r = _tz_cli(db, "--file", str(bad), "--as", "boss", "--apply")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "(code: invalid_tz_file)" in r.stderr
    problems = [line for line in r.stderr.splitlines() if line.startswith("  tz_requirements[")]
    assert len(problems) == 10
    assert problems[0] == "  tz_requirements[0].id: ТЗ codes look like TZ-CHAT-03."
    assert "… and 40 more" in r.stderr
    assert _tz_cli_counts(db) == before


class _Stdin:
    def __init__(self, data: bytes, *, tty: bool):
        import io

        self.buffer = io.BytesIO(data)
        self._tty = tty

    def isatty(self) -> bool:
        return self._tty


@pytest.mark.parametrize("tty", [True, False])
def test_cli_stdin_from_a_terminal_prints_a_hint_first(monkeypatch, capsys, tty: bool):
    """IN-04 (api-surface): `--file -` with stdin on a terminal says what it waits for on stderr
    before it reads; a redirected stdin reads silently, so the piped production form is clean."""
    import sys

    from src import cli

    monkeypatch.setattr(sys, "stdin", _Stdin(FIXTURE.read_bytes(), tty=tty))
    document, size = cli._read_tz_file(Path("-"))
    assert size == FIXTURE.stat().st_size
    assert len(document["tz_requirements"]) == 191
    captured = capsys.readouterr()
    assert captured.out == ""
    if tty:
        assert "redirect it in" in captured.err and "< slack-analog-roadmap.json" in captured.err
        # R3 IN-03: the same advice as deploy/README.md; Ctrl-D would end an empty input.
        assert "press Ctrl-C and run it again" in captured.err and "Ctrl-D" not in captured.err
    else:
        assert captured.err == ""


class _PipeStdin:
    """A real pipe as stdin (not a terminal), as under `docker compose exec -T`."""

    def __init__(self) -> None:
        import os

        self._read, self._write = os.pipe()
        self.buffer = os.fdopen(self._read, "rb")

    def fileno(self) -> int:
        return self._read

    def isatty(self) -> bool:
        return False

    def send_later(self, data: bytes, delay: float) -> None:
        import os
        import threading
        import time

        def write() -> None:
            time.sleep(delay)
            with os.fdopen(self._write, "wb") as w:
                w.write(data)

        threading.Thread(target=write, daemon=True).start()


@pytest.mark.parametrize("delay", [0.0, 0.3])
def test_cli_stdin_pipe_that_stays_silent_prints_the_hint(monkeypatch, capsys, delay: float):
    """R2 IN-01: under `exec -T` stdin is a pipe, also when the lead forgot `< file`. A pipe with
    the file in it reads silently; one that stays silent past the wait gets the hint on stderr,
    then still reads what comes."""
    import sys

    from src import cli

    stdin = _PipeStdin()
    stdin.send_later(FIXTURE.read_bytes(), delay)
    monkeypatch.setattr(sys, "stdin", stdin)
    # The file arrives well inside a 1 s wait; the late one after a 0.1 s wait has run out.
    monkeypatch.setattr(cli, "_STDIN_HINT_AFTER_SECONDS", 0.1 if delay else 1.0)
    document, size = cli._read_tz_file(Path("-"))
    assert size == FIXTURE.stat().st_size
    assert len(document["tz_requirements"]) == 191
    captured = capsys.readouterr()
    assert captured.out == ""
    if delay:
        assert "redirect it in" in captured.err and "< slack-analog-roadmap.json" in captured.err
        # R3 IN-03: the same advice as deploy/README.md; Ctrl-D would end an empty input.
        assert "press Ctrl-C and run it again" in captured.err and "Ctrl-D" not in captured.err
    else:
        assert captured.err == ""
    stdin.buffer.close()


def test_cli_accepts_a_file_with_a_utf8_bom_as_rest_does(tmp_path: Path):
    """IN-03 (api-surface): a BOM-prefixed file (from a Windows editor) imports from a file and
    from stdin, as it does over REST."""
    db = _tz_cli_db(tmp_path)
    text = FIXTURE.read_text(encoding="utf-8")
    bom = db / "bom.json"
    bom.write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
    r = _tz_cli(db, "--file", str(bom), "--as", "boss")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "items: 191 to create" in r.stdout
    r = _tz_cli(db, "--file", "-", "--as", "boss", input="\ufeff" + text)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "items: 191 to create" in r.stdout


def test_cli_refuses_a_missing_non_json_or_oversize_file(tmp_path: Path):
    db = _tz_cli_db(tmp_path)
    r = _tz_cli(db, "--file", str(db / "missing.json"), "--as", "boss")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "(code: not_found)" in r.stderr
    junk = db / "junk.json"
    junk.write_text("{not json", encoding="utf-8")
    r = _tz_cli(db, "--file", str(junk), "--as", "boss")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "(code: invalid_tz_file)" in r.stderr
    assert "{not json" not in r.stderr
    big = db / "big.json"
    big.write_bytes(b'{"tz_requirements": [], "pad": "' + b"x" * 2_097_152 + b'"}')
    r = _tz_cli(db, "--file", str(big), "--as", "boss")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "(code: payload_too_large)" in r.stderr
    assert "Traceback" not in r.stderr
