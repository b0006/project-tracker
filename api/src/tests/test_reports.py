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


# ── Task 2: save, regenerate, validation, cycles, status ─────────────────────

MONDAY_W47 = datetime(2026, 11, 16, 7, tzinfo=UTC)  # 10:00 Moscow time
WEDNESDAY_W45 = datetime(2026, 11, 4, 12, tzinfo=UTC)
NO = "Нет"


async def _open(client, auth: dict, cycle: str = "current") -> dict:
    r = await client.get("/api/v1/reports/me", params={"cycle": cycle}, headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


async def _report_rows() -> int:
    async with SessionLocal() as db:
        return len((await db.execute(select(WeeklyReport.id))).all())


async def test_save_with_revision_and_stale_second_save(client, alice, login):
    with _travel(FRIDAY_W46):
        auth = await login(client, alice.username)
        report = await _open(client, auth)
        rid = report["id"]
        first = await client.put(
            f"/api/v1/reports/{rid}", json=_body(report, problems="Первое"), headers=auth
        )
        assert first.status_code == 200, first.text
        assert first.json()["revision"] == report["revision"] + 1
        assert first.json()["problems"] == "Первое"

        stale = await client.put(
            f"/api/v1/reports/{rid}", json=_body(report, problems="Второе"), headers=auth
        )
        assert stale.status_code == 409, stale.text
        assert stale.json()["code"] == "stale_draft"
        assert (await _open(client, auth))["problems"] == "Первое"


async def test_regenerate_rebuilds_and_keeps_submissions(client, alice, login):
    with _travel(FRIDAY_W46):
        auth = await login(client, alice.username)
        report = await _open(client, auth)
        rid = report["id"]
        sub = await client.post(
            f"/api/v1/reports/{rid}/submit",
            json=_body(report, done="- руками", problems=NO, confirm=True),
            headers=auth,
        )
        assert sub.status_code == 200, sub.text
        tid = await _ticket(client, auth, "Late fix", assignees=[alice.id])
        await _move(client, auth, tid, "DONE")

        r = await client.post(
            f"/api/v1/reports/{rid}/regenerate",
            json={"revision": sub.json()["revision"]},
            headers=auth,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["done"] == f"- UL-{tid} Late fix"
        assert body["problems"] == ""
        assert body["revision"] == sub.json()["revision"] + 1
        assert body["status"] == "edited_after_submit"
    subs = await _submissions(rid)
    assert [(s.version, s.done_text, s.problems_text) for s in subs] == [(1, "- руками", NO)]


async def test_regenerate_checks_revision(client, alice, login):
    """API-WR-02: a regenerate confirmed against an older version must not throw away an edit
    (and a «Сложности») saved elsewhere in the meantime."""
    with _travel(FRIDAY_W46):
        auth = await login(client, alice.username)
        report = await _open(client, auth)
        rid = report["id"]
        saved = await client.put(
            f"/api/v1/reports/{rid}", json=_body(report, problems="Мешал CI"), headers=auth
        )
        assert saved.status_code == 200, saved.text

        stale = await client.post(
            f"/api/v1/reports/{rid}/regenerate",
            json={"revision": report["revision"]},
            headers=auth,
        )
        assert (stale.status_code, stale.json()["code"]) == (409, "stale_draft")
        missing = await client.post(f"/api/v1/reports/{rid}/regenerate", headers=auth)
        assert missing.status_code == 422, missing.text
        kept = await _open(client, auth)
        assert (kept["problems"], kept["revision"]) == ("Мешал CI", saved.json()["revision"])

        fresh = await client.post(
            f"/api/v1/reports/{rid}/regenerate",
            json={"revision": saved.json()["revision"]},
            headers=auth,
        )
        assert fresh.status_code == 200, fresh.text
        assert (fresh.json()["problems"], fresh.json()["revision"]) == (
            "",
            saved.json()["revision"] + 1,
        )


async def test_submit_validation(client, alice, login):
    with _travel(FRIDAY_W46):
        auth = await login(client, alice.username)
        t12 = await _ticket(client, auth, "Known", assignees=[alice.id])
        report = await _open(client, auth)
        rid = report["id"]

        async def submit(**changes):
            return await client.post(
                f"/api/v1/reports/{rid}/submit", json=_body(report, **changes), headers=auth
            )

        unknown = await submit(
            done=f"- UL-999998 a\n- ul-{t12} known", planned="- UL-999997 b, UL-999998", problems=NO
        )
        assert unknown.status_code == 422, unknown.text
        u = unknown.json()
        assert u["code"] == "unknown_ticket_keys"
        assert u["keys"] == ["UL-999998", "UL-999997"]
        assert "UL-999998" in u["detail"] and "UL-999997" in u["detail"]

        # IN-05: a key padded with thousands of zeros names its ticket; an absurdly long number
        # is one unknown key (never a 500 from int()'s digit limit).
        padded = await submit(done="- UL-" + "0" * 3900 + f"{t12} known", problems=NO)
        assert padded.status_code == 200, padded.text
        huge = await submit(done="- UL-" + "9" * 3990, problems=NO)
        assert (huge.status_code, huge.json()["code"]) == (422, "unknown_ticket_keys")
        assert huge.json()["keys"] == ["UL-1000000000"]

        blank = await submit(problems="  \n\t ")
        assert (blank.status_code, blank.json()["code"]) == (422, "problems_required")

        section = await submit(done="x" * 4001, problems=NO)
        assert (section.status_code, section.json()["code"]) == (422, "report_too_long")
        total = await submit(done="x" * 3400, planned="y" * 3400, problems="z" * 3300)
        assert (total.status_code, total.json()["code"]) == (422, "report_too_long")
        huge = await submit(planned="y" * 60_000, problems=NO)
        assert (huge.status_code, huge.json()["code"]) == (422, "report_too_long")

        stale = await submit(problems=NO, revision=report["revision"] + 5, confirm=True)
        assert (stale.status_code, stale.json()["code"]) == (409, "stale_draft")
        assert await _submissions(rid) == []

        empty = await submit(done="", planned="", problems=NO)
        assert empty.status_code == 200, empty.text
        assert empty.json()["rendered_text"].split("\n") == [
            "Alice (@alice)",
            "Что сделано:",
            "—",
            "Что планируем:",
            "—",
            "Сложности:",
            NO,
        ]
        assert empty.json()["ticket_refs"] == []

        ok = await submit(
            done=f"- UL-{t12} Known", planned=f"ul-{t12} again", problems=NO, confirm=True
        )
        assert ok.status_code == 200, ok.text
        assert ok.json()["ticket_refs"] == [{"key": f"UL-{t12}", "title": "Known"}]
    subs = await _submissions(rid)
    assert [s.ticket_refs_json for s in subs] == [[{"key": f"UL-{t12}", "title": "Known"}]]


async def test_previous_week_is_editable_and_older_weeks_are_read_only(client, alice, bob, login):
    with _travel(WEDNESDAY_W45):
        auth = await login(client, alice.username)
        w45 = await _open(client, auth)
        assert w45["cycle"]["key"] == "2026-W45"
        sub = await client.post(
            f"/api/v1/reports/{w45['id']}/submit",
            json=_body(w45, problems=NO, confirm=True),
            headers=auth,
        )
        assert sub.status_code == 200, sub.text
    with _travel(FRIDAY_W46):
        auth = await login(client, alice.username)
        w46 = await _open(client, auth)
        assert w46["cycle"]["key"] == "2026-W46"

    with _travel(MONDAY_W47):
        auth = await login(client, alice.username)
        previous = await _open(client, auth, "previous")
        assert (previous["id"], previous["week"], previous["editable"]) == (
            w46["id"],
            "previous",
            True,
        )
        assert (await _open(client, auth, "2026-W46"))["id"] == w46["id"]
        assert (await _open(client, auth, "2026-w46"))["week"] == "previous"
        current = await _open(client, auth)
        assert (current["cycle"]["key"], current["week"]) == ("2026-W47", "current")

        saved = await client.put(
            f"/api/v1/reports/{w46['id']}", json=_body(previous, problems=NO), headers=auth
        )
        assert saved.status_code == 200, saved.text

        rows = await _report_rows()
        past = await _open(client, auth, "2026-W45")
        assert (past["id"], past["week"], past["editable"]) == (w45["id"], "past", False)
        assert past["status"] == "submitted"
        assert past["latest_submission"]["version"] == 1
        assert past["latest_submission"]["problems"] == NO
        for method, path in (
            ("PUT", f"/api/v1/reports/{w45['id']}"),
            ("POST", f"/api/v1/reports/{w45['id']}/regenerate"),
            ("POST", f"/api/v1/reports/{w45['id']}/submit"),
        ):
            r = await client.request(
                method, path, json=_body(past, problems=NO, confirm=True), headers=auth
            )
            assert (r.status_code, r.json()["code"]) == (409, "cycle_read_only"), path

        bob_auth = await login(client, bob.username)
        never = await _open(client, bob_auth, "2026-W45")
        assert (never["id"], never["status"], never["latest_submission"]) == (
            None,
            "not_started",
            None,
        )
        assert never["revision"] == 0
        assert await _report_rows() == rows

        for bad in ("next", "abc", "2026-W99"):
            r = await client.get("/api/v1/reports/me", params={"cycle": bad}, headers=auth)
            assert (r.status_code, r.json()["code"]) == (422, "invalid_cycle_key"), bad
        missing = await client.get("/api/v1/reports/me", params={"cycle": "2026-W30"}, headers=auth)
        assert (missing.status_code, missing.json()["code"]) == (404, "not_found")


async def test_a_week_after_the_active_one_is_never_a_report_week(client, alice, lead, login):
    """API-WR-03: a planned next week (it has a row) or any later key is refused, never shown as
    a read-only `past` week."""
    with _travel(FRIDAY_W46):
        lead_auth = await login(client, lead.username)
        planned = await client.get("/api/v1/cycles/next", headers=lead_auth)
        assert planned.status_code == 200, planned.text
        assert (planned.json()["cycle"]["key"], planned.json()["cycle"]["status"]) == (
            "2026-W47",
            "planned",
        )
        auth = await login(client, alice.username)
        for key in ("2026-W47", "2026-w48", "2027-W10"):
            for path, a in (("/api/v1/reports/me", auth), ("/api/v1/reports/team", lead_auth)):
                r = await client.get(path, params={"cycle": key}, headers=a)
                assert (r.status_code, r.json()["code"]) == (422, "invalid_cycle_key"), (path, key)
                assert r.json()["detail"] == "Reports exist only for this week and earlier."
            r = await client.post(
                "/api/v1/reports/team/drafts", json={"cycle": key}, headers=lead_auth
            )
            assert (r.status_code, r.json()["code"]) == (422, "invalid_cycle_key"), key
    assert await _report_rows() == 0


async def test_previous_week_that_never_existed_is_not_found(client, alice, login):
    with _travel(FRIDAY_W46):
        auth = await login(client, alice.username)
        r = await client.get("/api/v1/reports/me", params={"cycle": "previous"}, headers=auth)
    assert (r.status_code, r.json()["code"]) == (404, "not_found")
    assert await _report_rows() == 0


async def test_status_moves_through_the_lifecycle(client, alice, login):
    with _travel(FRIDAY_W46):
        auth = await login(client, alice.username)
        report = await _open(client, auth)
        assert report["status"] == "draft" and report["latest_submission"] is None
        rid = report["id"]
        sub = await client.post(
            f"/api/v1/reports/{rid}/submit",
            json=_body(report, problems=NO, confirm=True),
            headers=auth,
        )
        assert (await _open(client, auth))["status"] == "submitted"

        same = await client.put(
            f"/api/v1/reports/{rid}",
            json=_body(report, problems=NO, revision=sub.json()["revision"]),
            headers=auth,
        )
        assert same.json()["status"] == "submitted"  # a save with the same text changes nothing
        edited = await client.put(
            f"/api/v1/reports/{rid}",
            json=_body(report, problems="Нет, но", revision=same.json()["revision"]),
            headers=auth,
        )
        assert edited.json()["status"] == "edited_after_submit"
        again = await client.post(
            f"/api/v1/reports/{rid}/submit",
            json=_body(edited.json(), confirm=True),
            headers=auth,
        )
        assert again.json()["version"] == 2
        latest = await _open(client, auth)
        assert latest["status"] == "submitted"
        assert latest["latest_submission"]["version"] == 2


async def test_foreign_report_is_not_found_on_every_write(client, alice, bob, login):
    with _travel(FRIDAY_W46):
        alice_auth = await login(client, alice.username)
        report = await _open(client, alice_auth)
        bob_auth = await login(client, bob.username)
        for method, path in (
            ("PUT", f"/api/v1/reports/{report['id']}"),
            ("POST", f"/api/v1/reports/{report['id']}/regenerate"),
            ("POST", f"/api/v1/reports/{report['id']}/submit"),
        ):
            r = await client.request(
                method, path, json=_body(report, problems=NO, confirm=True), headers=bob_auth
            )
            assert (r.status_code, r.json()["code"]) == (404, "not_found"), path
    async with SessionLocal() as db:
        row = await db.get(WeeklyReport, report["id"])
        assert row is not None and (row.problems_text, row.revision) == ("", 1)


async def test_two_concurrent_submits_serialize(file_db):
    """Backstop (T-03-07): two sessions submit the same draft with the same revision at once;
    BEGIN IMMEDIATE serialises them, so one appends version 1 and the other is stale."""
    import asyncio

    from src.core.errors import ConflictError
    from src.core.security import hash_password
    from src.models import User
    from src.services import cycle_service, report_service

    first, second = file_db
    async with first() as db:
        ann = User(username="ann", name="Ann", password_hash=hash_password("x"))
        db.add(ann)
        await db.flush()
        await cycle_service.ensure_current(db, FRIDAY_W46)
        view = await report_service.open_report(db, actor=ann, now=FRIDAY_W46)
        await db.commit()
        report_id, revision = view.id, view.revision

    async def _submit(maker) -> str:
        async with maker() as db:
            try:
                result = await report_service.submit_report(
                    db,
                    actor=ann,
                    report_id=report_id,
                    done="",
                    planned="",
                    problems=NO,
                    revision=revision,
                    confirm=True,
                    now=FRIDAY_W46,
                )
                await db.commit()
                return f"v{result.version}"
            except ConflictError as e:
                await db.rollback()
                return e.code

    results = await asyncio.gather(_submit(first), _submit(second))
    assert sorted(results) == ["stale_draft", "v1"]
    async with first() as db:
        versions = (
            (
                await db.execute(
                    select(WeeklyReportSubmission.version).where(
                        WeeklyReportSubmission.report_id == report_id
                    )
                )
            )
            .scalars()
            .all()
        )
    assert versions == [1]
