"""The member's Friday report over REST (REP-01, REP-02; D-04..D-12).

Time is pinned with time-machine in every test (ADR 0013) and the login happens inside the travel
block, because a JWT minted at real time is wrong inside it. Friday 2026-11-13 12:00 UTC is in
week 2026-W46 (window 2026-11-08 21:00 UTC → 2026-11-15 21:00 UTC).
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
import time_machine
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from src.core.db import SessionLocal
from src.models import WeeklyReport, WeeklyReportSubmission

FRIDAY_W46 = datetime(2026, 11, 13, 12, tzinfo=UTC)


def _travel(instant: datetime):
    return time_machine.travel(instant, tick=False)


async def _ticket(client, auth: dict, title: str, *, assignees: list[int], status="TODO") -> int:
    r = await client.post(
        "/api/v1/tickets",
        json={"title": title, "area": "BACKEND", "status": status, "assignees": assignees},
        headers=auth,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _move(client, auth: dict, ticket_id: int, status: str) -> None:
    r = await client.patch(f"/api/v1/tickets/UL-{ticket_id}", json={"status": status}, headers=auth)
    assert r.status_code == 200, r.text


async def _submissions(report_id: int) -> list[WeeklyReportSubmission]:
    async with SessionLocal() as db:
        return list(
            (
                await db.execute(
                    select(WeeklyReportSubmission)
                    .where(WeeklyReportSubmission.report_id == report_id)
                    .order_by(WeeklyReportSubmission.version)
                )
            )
            .scalars()
            .all()
        )


def _body(report: dict, **changes) -> dict:
    body = {
        "done": report["done"],
        "planned": report["planned"],
        "problems": report["problems"],
        "revision": report["revision"],
    }
    body.update(changes)
    return body


async def test_open_preview_submit_and_resubmit_over_rest(client, alice, login):
    with _travel(FRIDAY_W46):
        auth = await login(client, alice.username)
        tid = await _ticket(client, auth, "Ship the login page", assignees=[alice.id])
        await _move(client, auth, tid, "IN_PROGRESS")
        await _move(client, auth, tid, "DONE")

        r = await client.get("/api/v1/reports/me", headers=auth)
        assert r.status_code == 200, r.text
        report = r.json()
        assert report["done"] == f"- UL-{tid} Ship the login page"
        assert report["problems"] == ""
        assert report["problems_hint"].startswith("Опишите своими словами")
        assert report["revision"] == 1
        assert report["status"] == "draft"
        assert report["cycle"] == {
            "key": "2026-W46",
            "first_day": "2026-11-09",
            "last_day": "2026-11-13",
        }
        assert report["week"] == "current" and report["editable"] is True

        again = (await client.get("/api/v1/reports/me", headers=auth)).json()
        assert again["id"] == report["id"]
        assert again["revision"] == 1

        rid = report["id"]
        preview = await client.post(
            f"/api/v1/reports/{rid}/submit", json=_body(report, problems="Нет"), headers=auth
        )
        assert preview.status_code == 200, preview.text
        p = preview.json()
        assert p["applied"] is False and p["version"] is None
        assert p["rendered_text"] == (
            "Alice (@alice)\n"
            "Что сделано:\n"
            f"- UL-{tid} Ship the login page\n"
            "Что планируем:\n"
            "—\n"
            "Сложности:\n"
            "Нет"
        )
        assert await _submissions(rid) == []

        first = await client.post(
            f"/api/v1/reports/{rid}/submit",
            json=_body(report, problems="Нет", confirm=True),
            headers=auth,
        )
        assert first.status_code == 200, first.text
        f = first.json()
        assert f["applied"] is True and f["version"] == 1 and f["revision"] == 2
        assert f["submitted_at"] is not None

        second = await client.post(
            f"/api/v1/reports/{rid}/submit",
            json=_body(report, problems="Нет, всё хорошо", revision=2, confirm=True),
            headers=auth,
        )
        assert second.status_code == 200, second.text
        assert (second.json()["version"], second.json()["revision"]) == (2, 3)

    subs = await _submissions(rid)
    assert [(s.version, s.problems_text) for s in subs] == [(1, "Нет"), (2, "Нет, всё хорошо")]
    assert subs[0].rendered_text == p["rendered_text"]
    assert subs[0].submitted_by == alice.id
    async with SessionLocal() as db:
        row = await db.get(WeeklyReport, rid)
        assert row is not None and row.submitted_at is not None
        assert (row.problems_text, row.revision) == ("Нет, всё хорошо", 3)


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE weekly_report_submissions SET problems_text = 'rewritten'",
        "DELETE FROM weekly_report_submissions",
    ],
)
async def test_a_submission_can_never_change(client, alice, login, sql):
    with _travel(FRIDAY_W46):
        auth = await login(client, alice.username)
        report = (await client.get("/api/v1/reports/me", headers=auth)).json()
        r = await client.post(
            f"/api/v1/reports/{report['id']}/submit",
            json=_body(report, problems="Нет", confirm=True),
            headers=auth,
        )
        assert r.status_code == 200, r.text
    async with SessionLocal() as db:
        with pytest.raises(IntegrityError, match="append-only"):
            await db.execute(text(sql))
        await db.rollback()
    assert [s.problems_text for s in await _submissions(report["id"])] == ["Нет"]


async def test_another_member_cannot_submit_my_report(client, alice, bob, login):
    with _travel(FRIDAY_W46):
        alice_auth = await login(client, alice.username)
        report = (await client.get("/api/v1/reports/me", headers=alice_auth)).json()
        bob_auth = await login(client, bob.username)
        r = await client.post(
            f"/api/v1/reports/{report['id']}/submit",
            json=_body(report, problems="Нет", confirm=True),
            headers=bob_auth,
        )
        missing = await client.post(
            "/api/v1/reports/999999/submit",
            json=_body(report, problems="Нет", confirm=True),
            headers=bob_auth,
        )
    assert r.status_code == 404, r.text
    assert r.json()["code"] == "not_found"
    assert missing.json() == r.json()
    assert await _submissions(report["id"]) == []
