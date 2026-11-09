"""ТЗ coverage over REST (Phase 5.3, 05.3-01: D-01..D-08, D-16, D-17; TZ-01, TZ-02, TZ-04).

A lead sets an item's status; every active teammate reads the coverage overall and per section,
the uncovered list and the items with their suggestion from linked tickets. Items reach these
tests by direct inserts (the importer is 05.3-05, the ticket field 05.3-02).
"""

from __future__ import annotations

from httpx import AsyncClient
from sqlalchemy import select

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


async def _item(code: str) -> TzItem:
    async with SessionLocal() as db:
        return (await db.execute(select(TzItem).where(TzItem.code == code))).scalar_one()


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


# ── Task 2: a status write is refused with the right code in the right order ─


# Bodies and paths that fail for a lead, each with the lead's code; a member is 403 on all of them.
INVALID_PATCHES: list[tuple[str, object, int, str]] = [
    ("chat", "DONE", 422, "invalid_tz_code"),
    ("TZ-ZZ-99", "DONE", 404, "not_found"),
    ("TZ-CHAT-03", "VERIFYING", 422, "invalid_input"),
    ("TZ-CHAT-03", 5, 422, "invalid_input"),
    ("TZ-CHAT-03", None, 422, "invalid_input"),
    ("TZ-CHAT-03", ["DONE"], 422, "invalid_input"),
    ("TZ-CHAT-03", "done", 422, "invalid_input"),
]


async def test_a_members_status_write_is_forbidden_before_any_check(
    client: AsyncClient, member_auth
):
    await _seed_items([{"code": "TZ-CHAT-03", "spec_line": 44}])
    for code, status, _, _ in INVALID_PATCHES:
        r = await client.patch(
            f"{BASE}/tz/items/{code}", json={"status": status}, headers=member_auth
        )
        assert r.status_code == 403, (code, status, r.text)
        assert r.json()["code"] == "forbidden"
    item = await _item("TZ-CHAT-03")
    assert item.status == "NOT_STARTED" and item.status_set_by is None


async def test_a_leads_status_write_checks_code_then_existence_then_status(
    client: AsyncClient, lead_auth
):
    await _seed_items([{"code": "TZ-CHAT-03", "spec_line": 44}])
    for code, status, http, err in INVALID_PATCHES:
        r = await client.patch(
            f"{BASE}/tz/items/{code}", json={"status": status}, headers=lead_auth
        )
        assert r.status_code == http, (code, status, r.text)
        assert r.json()["code"] == err
    # A malformed code that is also given a bad status is still a code error first.
    r = await client.patch(f"{BASE}/tz/items/chat", json={"status": 5}, headers=lead_auth)
    assert (r.status_code, r.json()["code"]) == (422, "invalid_tz_code")
    r = await client.patch(f"{BASE}/tz/items/TZ-ZZ-99", json={"status": 5}, headers=lead_auth)
    assert (r.status_code, r.json()["code"]) == (404, "not_found")
    item = await _item("TZ-CHAT-03")
    assert item.status == "NOT_STARTED" and item.status_set_at is None


async def test_a_lead_writes_any_case_of_the_code_and_the_same_status_writes_nothing(
    client: AsyncClient, lead, lead_auth, mk_user
):
    await _seed_items([{"code": "TZ-CHAT-03", "spec_line": 44}])
    r = await client.patch(
        f"{BASE}/tz/items/%20tz-chat-03%20", json={"status": "DONE"}, headers=lead_auth
    )
    assert r.status_code == 200, r.text
    assert r.json()["code"] == "TZ-CHAT-03" and r.json()["status"] == "DONE"
    first = await _item("TZ-CHAT-03")
    assert first.status_set_by == lead.id
    assert first.status_set_at is not None

    r = await client.patch(
        f"{BASE}/tz/items/TZ-CHAT-03", json={"status": "DONE"}, headers=lead_auth
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "DONE"
    again = await _item("TZ-CHAT-03")
    assert (again.status_set_by, again.status_set_at, again.updated_at) == (
        first.status_set_by,
        first.status_set_at,
        first.updated_at,
    )

    # Last write wins: another lead changes it and is recorded.
    other = await mk_user("lead2", "Lead Two", role="lead")
    r = await client.post(
        f"{BASE}/auth/login", json={"username": "lead2", "password": "pw-12345678"}
    )
    other_auth = {"Authorization": f"Bearer {r.json()['access_token']}"}
    r = await client.patch(
        f"{BASE}/tz/items/TZ-CHAT-03", json={"status": "DROPPED"}, headers=other_auth
    )
    assert r.status_code == 200, r.text
    latest = await _item("TZ-CHAT-03")
    assert latest.status == "DROPPED"
    assert latest.status_set_by == other.id
    assert latest.status_set_at >= first.status_set_at
    assert latest.updated_at >= first.updated_at


async def test_the_status_body_must_carry_a_status(client: AsyncClient, lead_auth):
    await _seed_items([{"code": "TZ-CHAT-03"}])
    r = await client.patch(f"{BASE}/tz/items/TZ-CHAT-03", json={}, headers=lead_auth)
    assert r.status_code == 422
    assert r.json()["code"] == "invalid_input"
