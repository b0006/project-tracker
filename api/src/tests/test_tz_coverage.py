"""ТЗ coverage over REST (Phase 5.3, 05.3-01: D-01..D-08, D-16, D-17; TZ-01, TZ-02, TZ-04).

A lead sets an item's status; every active teammate reads the coverage overall and per section,
the uncovered list and the items with their suggestion from linked tickets. Items reach these
tests by direct inserts (the importer is 05.3-05, the ticket field 05.3-02).
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy import event, select

from src.core.db import SessionLocal, engine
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


@pytest.mark.parametrize(
    "body", [{}, [], "DONE", {"state": "DONE"}], ids=["empty", "list", "str", "no-status"]
)
async def test_a_members_status_write_is_forbidden_before_the_body_is_checked(
    client: AsyncClient, member_auth, lead_auth, body
):
    """IN-01: a body with no `status` (or no object at all) is 403 for a member, as ADR 0010
    orders it; a lead gets 422 `invalid_input` for the same body."""
    await _seed_items([{"code": "TZ-CHAT-03", "spec_line": 44}])
    r = await client.patch(f"{BASE}/tz/items/TZ-CHAT-03", json=body, headers=member_auth)
    assert (r.status_code, r.json()["code"]) == (403, "forbidden"), r.text
    r = await client.patch(f"{BASE}/tz/items/TZ-CHAT-03", json=body, headers=lead_auth)
    assert (r.status_code, r.json()["code"]) == (422, "invalid_input"), r.text
    item = await _item("TZ-CHAT-03")
    assert item.status == "NOT_STARTED" and item.status_set_by is None


async def test_a_status_body_that_is_not_json_is_422_for_anyone(
    client: AsyncClient, member_auth, lead_auth
):
    """R2 IN-02: FastAPI parses the JSON before any dependency runs, so bytes that are not JSON
    are 422 `invalid_input` for a member too (as on every route); any JSON body is 403 first."""
    await _seed_items([{"code": "TZ-CHAT-03", "spec_line": 44}])
    for auth in (member_auth, lead_auth):
        r = await client.patch(
            f"{BASE}/tz/items/TZ-CHAT-03",
            content=b'{"status": ',
            headers={**auth, "Content-Type": "application/json"},
        )
        assert (r.status_code, r.json()["code"]) == (422, "invalid_input"), r.text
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


# ── Task 3: counts, percentages, order, filters and the query count ─────────


async def _ticket(client: AsyncClient, auth: dict, title: str, status: str = "TODO") -> dict:
    r = await client.post(
        f"{BASE}/tickets",
        json={"title": title, "area": "BACKEND", "status": status},
        headers=auth,
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == status
    return body


async def _link(ticket_id: int, code: str) -> None:
    async with SessionLocal() as db:
        item = (await db.execute(select(TzItem).where(TzItem.code == code))).scalar_one()
        db.add(TicketTzLink(ticket_id=ticket_id, tz_item_id=item.id))
        await db.commit()


async def _overview(client: AsyncClient, auth: dict, **params) -> dict:
    r = await client.get(f"{BASE}/tz", params=params, headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


async def _items(client: AsyncClient, auth: dict, **params) -> list[dict]:
    r = await client.get(f"{BASE}/tz/items", params=params, headers=auth)
    assert r.status_code == 200, r.text
    return r.json()["items"]


def _section(body: dict, code: str) -> dict:
    return next(s for s in body["sections"] if s["code"] == code)


CHAT_STATUSES = ["DONE", "DONE", "DONE", "IN_PROGRESS", "NOT_STARTED", "NOT_STARTED", "DROPPED"]


async def _seed_chat_and_voice() -> None:
    await _seed_items(
        [
            {"code": f"TZ-CHAT-{i + 1:02d}", "spec_line": 44 + i, "status": s}
            for i, s in enumerate(CHAT_STATUSES)
        ]
        + [{"code": f"TZ-VOICE-{i:02d}", "spec_line": 160 + i, "optional": True} for i in (1, 2)]
    )


async def test_counts_leave_dropped_and_optional_items_out_of_the_total(
    client: AsyncClient, member_auth
):
    await _seed_chat_and_voice()

    body = await _overview(client, member_auth)
    assert body["scope"] == "required"
    chat = _section(body, "CHAT")
    assert chat["title"] == "Командное общение"
    assert chat["total"] == 6
    assert chat["by_status"] == {"DONE": 3, "IN_PROGRESS": 1, "NOT_STARTED": 2, "DROPPED": 1}
    assert chat["dropped"] == 1
    assert chat["done_pct"] == 50
    assert (chat["item_count"], chat["optional_count"]) == (7, 0)
    voice = _section(body, "VOICE")
    assert voice["total"] == 0 and voice["done_pct"] == 0 and voice["linked_pct"] == 0
    assert (voice["item_count"], voice["optional_count"]) == (2, 2)
    assert voice["by_status"] == {"DONE": 0, "IN_PROGRESS": 0, "NOT_STARTED": 0, "DROPPED": 0}
    assert body["overall"]["total"] == 6
    assert body["overall"]["by_status"]["DROPPED"] == 1
    assert [s["code"] for s in body["sections"]] == ["CHAT", "VOICE"]

    everything = await _overview(client, member_auth, scope="all")
    assert everything["scope"] == "all"
    assert everything["overall"]["total"] == 8
    assert everything["overall"]["done_pct"] == 37  # 3 of 8
    assert _section(everything, "VOICE")["total"] == 2
    assert _section(everything, "VOICE")["by_status"]["NOT_STARTED"] == 2

    # The item list follows the same scope.
    assert len(await _items(client, member_auth)) == 7
    assert len(await _items(client, member_auth, scope="all")) == 9


async def test_percentages_are_floored_in_integer_arithmetic(client: AsyncClient, member_auth):
    def rows(section: str, done: int, total: int, line: int, width: int = 2) -> list[dict]:
        return [
            {
                "code": f"TZ-{section}-{i + 1:0{width}d}",
                "spec_line": line,
                "status": "DONE" if i < done else "NOT_STARTED",
            }
            for i in range(total)
        ]

    await _seed_items(
        rows("AA", 1, 3, 1)
        + rows("BB", 2, 3, 2)
        + rows("CC", 199, 200, 3, width=3)
        + rows("DD", 7, 7, 4)
        + rows("EE", 3, 7, 5)
        + [{"code": "TZ-FF-01", "spec_line": 6, "status": "DROPPED"}]
    )
    body = await _overview(client, member_auth)
    pct = {s["code"]: s["done_pct"] for s in body["sections"]}
    assert pct == {"AA": 33, "BB": 66, "CC": 99, "DD": 100, "EE": 42, "FF": 0}
    ff = _section(body, "FF")
    assert (ff["total"], ff["dropped"], ff["linked_pct"]) == (0, 1, 0)
    # 1 + 2 + 199 + 7 + 3 DONE of 3 + 3 + 200 + 7 + 7 non-dropped items.
    assert body["overall"]["total"] == 220
    assert body["overall"]["done_pct"] == (100 * 212) // 220


async def test_only_a_ticket_that_is_not_wontfix_links_an_item(
    client: AsyncClient, lead_auth, member_auth
):
    await _seed_items(
        [
            {"code": "TZ-CHAT-01", "spec_line": 44},
            {"code": "TZ-CHAT-02", "spec_line": 45},
            {"code": "TZ-CHAT-03", "spec_line": 46, "status": "DROPPED"},
        ]
    )
    wontfix = await _ticket(client, lead_auth, "Отложено навсегда", status="WONTFIX")
    await _link(wontfix["id"], "TZ-CHAT-01")

    body = await _overview(client, member_auth)
    assert [u["code"] for u in body["uncovered"]] == ["TZ-CHAT-01", "TZ-CHAT-02"]
    assert body["uncovered"][0] == {
        "code": "TZ-CHAT-01",
        "section": "CHAT",
        "text": "Требование TZ-CHAT-01",
        "optional": False,
        "status": "NOT_STARTED",
    }
    assert body["overall"]["linked"] == 0 and body["overall"]["linked_pct"] == 0

    todo = await _ticket(client, lead_auth, "Сделать каналы", status="TODO")
    await _link(todo["id"], "TZ-CHAT-01")
    body = await _overview(client, member_auth)
    assert [u["code"] for u in body["uncovered"]] == ["TZ-CHAT-02"]
    assert body["overall"]["linked"] == 1 and body["overall"]["linked_pct"] == 50
    assert _section(body, "CHAT")["linked"] == 1

    r = await client.get(f"{BASE}/tz/items/TZ-CHAT-01", headers=member_auth)
    tickets = r.json()["tickets"]
    assert tickets == [
        {
            "id": wontfix["id"],
            "key": wontfix["key"],
            "title": "Отложено навсегда",
            "status": "WONTFIX",
        },
        {"id": todo["id"], "key": todo["key"], "title": "Сделать каналы", "status": "TODO"},
    ]
    assert r.json()["suggested_status"] == "NOT_STARTED"
    assert [i["code"] for i in await _items(client, member_auth, uncovered="true")] == [
        "TZ-CHAT-02"
    ]


async def test_the_suggestion_comes_from_linked_tickets_and_differs_count_matches_the_filter(
    client: AsyncClient, lead_auth, member_auth
):
    await _seed_items(
        [
            {"code": "TZ-CHAT-01", "spec_line": 44},
            {"code": "TZ-CHAT-02", "spec_line": 45, "status": "DONE"},
            {"code": "TZ-CHAT-03", "spec_line": 46, "status": "DROPPED"},
            {"code": "TZ-CHAT-04", "spec_line": 47, "status": "IN_PROGRESS"},
            {"code": "TZ-VOICE-01", "spec_line": 160, "optional": True},
        ]
    )
    wip = await _ticket(client, lead_auth, "Делаем сейчас", status="IN_PROGRESS")
    for code in ("TZ-CHAT-01", "TZ-CHAT-02", "TZ-CHAT-03", "TZ-CHAT-04", "TZ-VOICE-01"):
        await _link(wip["id"], code)

    rows = {i["code"]: i for i in await _items(client, member_auth, scope="all")}
    assert rows["TZ-CHAT-01"]["suggested_status"] == "IN_PROGRESS"
    assert rows["TZ-CHAT-01"]["suggestion_differs"] is True
    assert rows["TZ-CHAT-02"]["suggestion_differs"] is True
    assert rows["TZ-CHAT-03"]["suggested_status"] == "IN_PROGRESS"
    assert rows["TZ-CHAT-03"]["suggestion_differs"] is False  # DROPPED never differs
    assert rows["TZ-CHAT-04"]["suggestion_differs"] is False  # equal to the suggestion
    # The suggestion is never written into the status.
    assert rows["TZ-CHAT-01"]["status"] == "NOT_STARTED"

    for scope in ("required", "all"):
        body = await _overview(client, member_auth, scope=scope)
        differs = await _items(client, member_auth, scope=scope, differs="true")
        assert body["differs_count"] == len(differs)
    assert [i["code"] for i in await _items(client, member_auth, differs="true")] == [
        "TZ-CHAT-01",
        "TZ-CHAT-02",
    ]
    assert len(await _items(client, member_auth, scope="all", differs="true")) == 3
    item = await _item("TZ-CHAT-01")
    assert item.status == "NOT_STARTED" and item.status_set_at is None


async def test_items_and_sections_come_in_spec_order_never_by_id(client: AsyncClient, member_auth):
    await _seed_items(
        [
            {"code": "TZ-FE-01", "spec_line": 190},
            {"code": "TZ-CHAT-10", "spec_line": 52},
            {"code": "TZ-CHAT-02", "spec_line": 44},
            {"code": "TZ-NOLINE-01"},
            {"code": "TZ-WS-01", "spec_line": 31},
        ]
    )
    assert [i["code"] for i in await _items(client, member_auth)] == [
        "TZ-WS-01",
        "TZ-CHAT-02",
        "TZ-CHAT-10",
        "TZ-FE-01",
        "TZ-NOLINE-01",
    ]
    body = await _overview(client, member_auth)
    assert [s["code"] for s in body["sections"]] == ["WS", "CHAT", "FE", "NOLINE"]
    noline = _section(body, "NOLINE")
    assert noline["title"] == "NOLINE"  # an unknown section shows its code
    assert [u["code"] for u in body["uncovered"]] == [
        "TZ-WS-01",
        "TZ-CHAT-02",
        "TZ-CHAT-10",
        "TZ-FE-01",
        "TZ-NOLINE-01",
    ]
    # An item inserted later with a smaller spec line moves its section first.
    await _seed_items([{"code": "TZ-FE-02", "spec_line": 10}])
    body = await _overview(client, member_auth)
    assert [s["code"] for s in body["sections"]] == ["FE", "WS", "CHAT", "NOLINE"]
    assert [i["code"] for i in await _items(client, member_auth, section="FE")] == [
        "TZ-FE-01",
        "TZ-FE-02",
    ]
    rows = await _items(client, member_auth, section="noline")
    assert rows[0]["section_title"] == "NOLINE" and rows[0]["spec_line"] is None


async def test_the_item_list_filters(client: AsyncClient, lead_auth, member_auth):
    await _seed_items(
        [
            {"code": "TZ-CHAT-01", "spec_line": 44, "text": "Создание КАНАЛОВ", "status": "DONE"},
            {"code": "TZ-CHAT-02", "spec_line": 45, "text": "Личные сообщения"},
            {"code": "TZ-CHAT-10", "spec_line": 46, "text": "Треды в канале"},
            {"code": "TZ-WS-01", "spec_line": 31, "text": "Рабочие пространства"},
        ]
    )
    todo = await _ticket(client, lead_auth, "Личка")
    await _link(todo["id"], "TZ-CHAT-02")

    async def codes(**params) -> list[str]:
        return [i["code"] for i in await _items(client, member_auth, **params)]

    assert (
        await codes(section="chat")
        == await codes(section="CHAT")
        == [
            "TZ-CHAT-01",
            "TZ-CHAT-02",
            "TZ-CHAT-10",
        ]
    )
    assert await codes(section=" Ws ") == ["TZ-WS-01"]
    assert await codes(section="ZZ") == []
    assert await codes(status="DONE") == ["TZ-CHAT-01"]
    assert await codes(status="DONE", section="WS") == []
    assert await codes(uncovered="true") == ["TZ-WS-01", "TZ-CHAT-01", "TZ-CHAT-10"]
    assert await codes(differs="true") == ["TZ-CHAT-01"]
    assert await codes(q="канал") == await codes(q="КАНАЛ") == ["TZ-CHAT-01", "TZ-CHAT-10"]
    assert await codes(q="TZ-CHAT-0") == ["TZ-CHAT-01", "TZ-CHAT-02"]
    assert await codes(q="tz-ws") == ["TZ-WS-01"]
    assert await codes(q="   ") == ["TZ-WS-01", "TZ-CHAT-01", "TZ-CHAT-02", "TZ-CHAT-10"]
    assert await codes(q="x" * 200) == []

    for params in (
        {"section": "ЧАТ"},
        {"section": "ch at"},
        {"section": "C1"},
        {"status": "VERIFYING"},
        {"scope": "optional"},
        {"q": "x" * 201},
    ):
        r = await client.get(f"{BASE}/tz/items", params=params, headers=member_auth)
        assert r.status_code == 422, (params, r.text)
        assert r.json()["code"] == "invalid_input"
    r = await client.get(f"{BASE}/tz", params={"scope": "everything"}, headers=member_auth)
    assert (r.status_code, r.json()["code"]) == (422, "invalid_input")


async def test_an_empty_tracker_answers_zeros(client: AsyncClient, member_auth):
    zeros = {"NOT_STARTED": 0, "IN_PROGRESS": 0, "DONE": 0, "DROPPED": 0}
    for scope in ("required", "all"):
        body = await _overview(client, member_auth, scope=scope)
        assert body == {
            "scope": scope,
            "overall": {
                "total": 0,
                "by_status": zeros,
                "dropped": 0,
                "linked": 0,
                "done_pct": 0,
                "linked_pct": 0,
            },
            "sections": [],
            "uncovered": [],
            "differs_count": 0,
        }
    r = await client.get(f"{BASE}/tz/items", headers=member_auth)
    assert r.status_code == 200 and r.json() == {"items": []}


async def test_reads_are_open_to_members_and_one_item_is_parsed_then_looked_up(
    client: AsyncClient, lead_auth, member_auth
):
    await _seed_items([{"code": "TZ-CHAT-03", "spec_line": 44}])
    for auth in (member_auth, lead_auth):
        for path in ("/tz", "/tz/items", "/tz/items/TZ-CHAT-03", "/tz/items/%20tz-chat-03"):
            r = await client.get(f"{BASE}{path}", headers=auth)
            assert r.status_code == 200, (path, r.text)
        r = await client.get(f"{BASE}/tz/items/chat", headers=auth)
        assert (r.status_code, r.json()["code"]) == (422, "invalid_tz_code")
        assert "chat" not in r.json()["detail"]
        r = await client.get(f"{BASE}/tz/items/TZ-ZZ-99", headers=auth)
        assert (r.status_code, r.json()["code"]) == (404, "not_found")
    row = (await client.get(f"{BASE}/tz/items/TZ-CHAT-03", headers=member_auth)).json()
    assert set(row) == {
        "code",
        "section",
        "section_title",
        "text",
        "optional",
        "required",
        "spec_line",
        "status",
        "suggested_status",
        "suggestion_differs",
        "status_set_at",
        "tickets",
    }
    r = await client.get(f"{BASE}/tz")
    assert r.status_code == 401


async def test_the_item_list_runs_a_handful_of_statements(
    client: AsyncClient, lead_auth, member_auth
):
    await _seed_items(
        [
            {
                "code": f"TZ-S{chr(65 + i // 10)}-{i % 10 + 1:02d}",
                "spec_line": i,
                "optional": i % 7 == 0,
            }
            for i in range(40)
        ]
    )
    async with SessionLocal() as db:
        items = list((await db.execute(select(TzItem.id).order_by(TzItem.id))).scalars())
    tickets = [await _ticket(client, lead_auth, f"Ticket {n}") for n in range(15)]
    async with SessionLocal() as db:
        for n in range(60):
            db.add(TicketTzLink(ticket_id=tickets[n % 15]["id"], tz_item_id=items[n % 40]))
        await db.commit()

    async def count(path: str) -> tuple[int, dict]:
        statements: list[str] = []

        def _count(conn, cursor, statement, *args):
            statements.append(statement)

        event.listen(engine.sync_engine, "before_cursor_execute", _count)
        try:
            r = await client.get(f"{BASE}{path}", headers=member_auth)
        finally:
            event.remove(engine.sync_engine, "before_cursor_execute", _count)
        assert r.status_code == 200, r.text
        return len(statements), r.json()

    baseline, _ = await count("/auth/me")
    used, body = await count("/tz/items?scope=all")
    assert len(body["items"]) == 40
    assert sum(len(i["tickets"]) for i in body["items"]) == 60
    assert used - baseline <= 4, (baseline, used)
    used, _ = await count("/tz?scope=all")
    assert used - baseline <= 4, (baseline, used)
