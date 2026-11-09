"""ТЗ coverage over REST (Phase 5.3, 05.3-01: D-01..D-08, D-16, D-17; TZ-01, TZ-02, TZ-04).

A lead sets an item's status; every active teammate reads the coverage overall and per section,
the uncovered list and the items with their suggestion from linked tickets. Items reach these
tests by direct inserts (the importer is 05.3-05, the ticket field 05.3-02).
"""

from __future__ import annotations

from httpx import AsyncClient

from src.core.db import SessionLocal
from src.models import TzItem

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


# ── Task 1: the tracer ───────────────────────────────────────────────────────


async def test_tracer_lead_sets_a_status_and_a_member_reads_the_coverage(
    client: AsyncClient, lead_auth, member_auth
):
    await _seed_items(
        [
            {"code": "TZ-CHAT-03", "spec_line": 44, "text": "Создание каналов"},
            {"code": "TZ-CHAT-04", "spec_line": 45},
            {"code": "TZ-FE-01", "spec_line": 190},
        ]
    )

    r = await client.patch(
        f"{BASE}/tz/items/TZ-CHAT-03", json={"status": "IN_PROGRESS"}, headers=lead_auth
    )
    assert r.status_code == 200, r.text
    row = r.json()
    assert row["code"] == "TZ-CHAT-03"
    assert row["status"] == "IN_PROGRESS"
    assert row["status_set_at"] is not None
    assert row["section"] == "CHAT"
    assert row["section_title"] == "Командное общение"
    assert row["text"] == "Создание каналов"
    assert row["required"] is True and row["optional"] is False
    assert row["suggested_status"] == "NOT_STARTED"
    assert row["suggestion_differs"] is True
    assert row["tickets"] == []

    r = await client.get(f"{BASE}/tz/items/TZ-CHAT-03", headers=member_auth)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "IN_PROGRESS"

    r = await client.get(f"{BASE}/tz/items", headers=member_auth)
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert [i["code"] for i in items] == ["TZ-CHAT-03", "TZ-CHAT-04", "TZ-FE-01"]
    assert items[0]["status"] == "IN_PROGRESS"

    r = await client.get(f"{BASE}/tz", headers=member_auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["scope"] == "required"
    assert body["overall"]["total"] == 3
    assert body["overall"]["by_status"] == {
        "NOT_STARTED": 2,
        "IN_PROGRESS": 1,
        "DONE": 0,
        "DROPPED": 0,
    }
    assert [s["code"] for s in body["sections"]] == ["CHAT", "FE"]
    assert body["sections"][0]["by_status"]["IN_PROGRESS"] == 1
    assert body["differs_count"] == 1

    r = await client.patch(
        f"{BASE}/tz/items/TZ-CHAT-03", json={"status": "DONE"}, headers=member_auth
    )
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"
