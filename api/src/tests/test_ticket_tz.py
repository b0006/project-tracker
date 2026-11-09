"""Tickets linked to ТЗ items (Phase 5.3, 05.3-02: D-03, D-06, D-10, D-16, D-17; TZ-03).

Any active member who may edit a ticket sets its ТЗ items as a whole list (`tz_refs`), over REST
and MCP alike. Every real change writes one `TZ_CHANGE` event `{added, removed}` with the codes
sorted by `code_key`, every ticket answer carries the links, and the ТЗ item lists the ticket at
once. Items reach these tests by direct inserts (the importer is 05.3-05).
"""

from __future__ import annotations

from httpx import AsyncClient
from sqlalchemy import select

from src.core.db import SessionLocal
from src.models import TicketTzLink, TzItem

BASE = "/api/v1"


async def _seed_items(rows: list[dict]) -> None:
    """Insert `TzItem` rows. Each row needs `code`; `section` defaults to the code's middle
    segment, `text` to a Russian sentence naming the code."""
    async with SessionLocal() as db:
        for row in rows:
            code = row["code"]
            db.add(
                TzItem(
                    code=code,
                    section=row.get("section", code.split("-")[1]),
                    text=row.get("text", f"Требование {code}"),
                    optional=row.get("optional", False),
                    spec_line=row.get("spec_line"),
                    status=row.get("status", "NOT_STARTED"),
                )
            )
        await db.commit()


async def _item(code: str) -> TzItem:
    async with SessionLocal() as db:
        return (await db.execute(select(TzItem).where(TzItem.code == code))).scalar_one()


async def _ticket(client: AsyncClient, auth: dict, **body) -> dict:
    payload = {"title": "ТЗ probe", "area": "BACKEND", **body}
    r = await client.post(f"{BASE}/tickets", json=payload, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


async def _events(client: AsyncClient, auth: dict, key: str, kind: str = "TZ_CHANGE") -> list:
    r = await client.get(f"{BASE}/tickets/{key}/events", headers=auth)
    assert r.status_code == 200, r.text
    return [e for e in r.json() if kind is None or e["kind"] == kind]


async def _link(client: AsyncClient, auth: dict, key: str, refs: object, **extra):
    return await client.patch(
        f"{BASE}/tickets/{key}", json={"tz_refs": refs, **extra}, headers=auth
    )


CHAT_AND_FE = [
    {"code": "TZ-CHAT-03", "spec_line": 44, "text": "Создание каналов"},
    {"code": "TZ-CHAT-04", "spec_line": 45, "text": "Личные сообщения"},
    {"code": "TZ-FE-01", "spec_line": 190, "text": "Вёрстка по макету"},
]


# ── Task 1: the tracer ───────────────────────────────────────────────────────


async def test_tracer_member_links_a_ticket_and_the_item_lists_it(
    client: AsyncClient, member, member_auth
):
    await _seed_items(CHAT_AND_FE)
    t = await _ticket(client, member_auth)
    assert t["tz_refs"] == [] and t["tz_items"] == []

    r = await _link(client, member_auth, t["key"], ["TZ-CHAT-03", "tz-chat-04"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["tz_refs"] == ["TZ-CHAT-03", "TZ-CHAT-04"]
    assert body["tz_items"] == [
        {
            "code": "TZ-CHAT-03",
            "section": "CHAT",
            "text": "Создание каналов",
            "status": "NOT_STARTED",
        },
        {
            "code": "TZ-CHAT-04",
            "section": "CHAT",
            "text": "Личные сообщения",
            "status": "NOT_STARTED",
        },
    ]

    events = await _events(client, member_auth, t["key"])
    assert len(events) == 1
    assert events[0]["payload_json"] == {"added": ["TZ-CHAT-03", "TZ-CHAT-04"], "removed": []}
    assert events[0]["actor_id"] == member.id

    r = await client.get(f"{BASE}/tickets/{t['key']}", headers=member_auth)
    assert r.json()["tz_refs"] == ["TZ-CHAT-03", "TZ-CHAT-04"]
    assert [i["code"] for i in r.json()["tz_items"]] == ["TZ-CHAT-03", "TZ-CHAT-04"]

    r = await client.get(f"{BASE}/tickets", headers=member_auth)
    row = r.json()["items"][0]
    assert row["tz_refs"] == ["TZ-CHAT-03", "TZ-CHAT-04"]
    assert row["tz_items"] == []  # list rows carry the codes only

    r = await client.get(f"{BASE}/tz/items/TZ-CHAT-03", headers=member_auth)
    assert r.status_code == 200, r.text
    item = r.json()
    assert [x["key"] for x in item["tickets"]] == [t["key"]]
    assert item["suggested_status"] == "NOT_STARTED"  # a TODO ticket has not started (D-06)

    r = await client.patch(
        f"{BASE}/tickets/{t['key']}", json={"status": "IN_PROGRESS"}, headers=member_auth
    )
    assert r.status_code == 200, r.text
    r = await client.get(f"{BASE}/tz/items/TZ-CHAT-03", headers=member_auth)
    assert r.json()["suggested_status"] == "IN_PROGRESS"
    assert r.json()["status"] == "NOT_STARTED"  # the lead's status is untouched

    async with SessionLocal() as db:
        links = (await db.execute(select(TicketTzLink))).scalars().all()
    assert {link.created_by for link in links} == {member.id}
