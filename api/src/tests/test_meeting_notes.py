"""Meeting notes in Docs (CAL-03; D-08, D-11, D-19, D-31, D-35, A2, A3, A15, A20).

A lead presses Create notes on an occurrence: the Docs page `meetings/<date>-<kind>` is made from
`meetings/template` through `docs_service` (version 1, attributed to the lead), its first line
links back to the occurrence, and the occurrence's `notes_path` points at it. The `meetings-doc-
note` command points the «Созвоны» page at `/meetings` and makes sure the template exists.

Time is pinned with time-machine (ADR 0013) and every login happens inside the travel block.
Moscow is UTC+3 all year, so a weekly Thursday 20:00 Moscow sync is 17:00Z every week.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, date, datetime

import pytest
import time_machine
from sqlalchemy import func, select

from src.core import doc_outline
from src.core.db import SessionLocal
from src.models import DocPage, DocPageVersion, Meeting, MeetingChange, MeetingOccurrenceNote, User
from src.services import docs_service, meeting_service

NOV_9 = datetime(2026, 11, 9, 9, 0, tzinfo=UTC)  # a Monday, 12:00 Moscow
API = "/api/v1"
DAY = "2026-11-12"  # a Thursday
TEMPLATE = "meetings/template"
TEMPLATE_BODY = "# Meeting\n\n## Agenda\n\n-\n\n## Decisions\n\n-\n"

THURSDAY_SYNC = {
    "title": "Thursday sync",
    "kind": "sync",
    "tz": "Europe/Moscow",
    "start_local": "2026-11-05T20:00",
    "duration_min": 60,
    "recurrence": "weekly",
    "audience": "team",
}


def _travel(instant: datetime = NOV_9):
    return time_machine.travel(instant, tick=False)


async def _auths(client, login, *users) -> list[dict]:
    with _travel():
        return [await login(client, u.username) for u in users]


async def _call(client, method: str, auth, path: str, **kwargs):
    with _travel():
        return await client.request(method, f"{API}{path}", headers=auth, **kwargs)


async def _make(client, auth, body=THURSDAY_SYNC) -> dict:
    r = await _call(client, "POST", auth, "/meetings", json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def _page(lead: User, path: str, body: str, *, title: str = "Page", visibility="team"):
    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        page = await docs_service.create_page(
            db, actor=actor, path=path, title=title, body_md=body, visibility=visibility
        )
        await db.commit()
        return page.id


async def _template(lead: User, body: str = TEMPLATE_BODY) -> None:
    await _page(lead, TEMPLATE, body, title="Template")


def _notes(meeting: dict | int, day: str = DAY) -> str:
    meeting_id = meeting if isinstance(meeting, int) else meeting["id"]
    return f"/meetings/{meeting_id}/occurrences/{day}/notes"


async def _doc(client, auth, path: str):
    return await _call(client, "GET", auth, f"/docs/pages/by-path/{path}")


async def test_tracer_lead_creates_notes_and_both_link(client, lead, alice, login):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    await _template(lead)
    meeting = await _make(client, lead_auth)

    r = await _call(client, "POST", lead_auth, _notes(meeting))
    assert r.status_code == 200, r.text
    assert r.json() == {"notes_path": "meetings/2026-11-12-sync", "created": True}

    r = await _doc(client, alice_auth, "meetings/2026-11-12-sync")
    assert r.status_code == 200, r.text
    page = r.json()
    assert page["version"] == 1
    assert page["visibility"] == "team"
    assert page["author"]["id"] == lead.id
    assert page["title"] == f"Thursday sync · {DAY}"
    lines = page["body_md"].splitlines()
    assert lines[0] == (
        f"[Thursday sync on {DAY} in the tracker](/meetings?occ={meeting['id']}:{DAY})"
    )
    assert lines[1] == ""
    assert lines[2] == f"# Thursday sync · {DAY}"
    assert "## Agenda" in lines

    r = await _call(client, "GET", alice_auth, f"/meetings/{meeting['id']}/occurrences/{DAY}")
    assert r.status_code == 200, r.text
    assert r.json()["notes_path"] == "meetings/2026-11-12-sync"


# ── Idempotency, refusals, the path rule and 1:1 privacy (D-08, D-19, D-35, A2, A3) ──────────


async def _count(model, *where) -> int:
    async with SessionLocal() as db:
        return (
            await db.execute(select(func.count()).select_from(model).where(*where))
        ).scalar_one()


async def _notes_changes(meeting_id: int) -> list[MeetingChange]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(MeetingChange)
            .where(MeetingChange.meeting_id == meeting_id, MeetingChange.kind == "notes")
            .order_by(MeetingChange.id)
        )
        return list(rows.scalars())


async def _versions(path: str) -> int:
    async with SessionLocal() as db:
        page_id = (await db.execute(select(DocPage.id).where(DocPage.path == path))).scalar_one()
        return (
            await db.execute(
                select(func.count())
                .select_from(DocPageVersion)
                .where(DocPageVersion.page_id == page_id)
            )
        ).scalar_one()


async def test_a_second_press_answers_the_same_page_and_changes_nothing(client, lead, login):
    (lead_auth,) = await _auths(client, login, lead)
    await _template(lead)
    meeting = await _make(client, lead_auth)
    first = await _call(client, "POST", lead_auth, _notes(meeting))
    assert first.status_code == 200, first.text

    again = await _call(client, "POST", lead_auth, _notes(meeting))
    assert again.status_code == 200, again.text
    assert again.json() == {"notes_path": "meetings/2026-11-12-sync", "created": False}
    assert await _versions("meetings/2026-11-12-sync") == 1
    assert (
        await _count(MeetingOccurrenceNote, MeetingOccurrenceNote.meeting_id == meeting["id"]) == 1
    )
    changes = await _notes_changes(meeting["id"])
    assert [(c.occurrence_date.isoformat(), c.payload_json, c.actor_id) for c in changes] == [
        (DAY, {"doc_path": "meetings/2026-11-12-sync", "created": True}, lead.id)
    ]


async def test_a_page_already_at_the_path_is_linked_not_overwritten(client, lead, login):
    (lead_auth,) = await _auths(client, login, lead)
    await _template(lead)
    hand_made = "# My own notes\n\nWritten by hand.\n"
    await _page(lead, "meetings/2026-11-19-sync", hand_made, title="Hand-made")
    meeting = await _make(client, lead_auth)

    r = await _call(client, "POST", lead_auth, _notes(meeting, "2026-11-19"))
    assert r.status_code == 200, r.text
    assert r.json() == {"notes_path": "meetings/2026-11-19-sync", "created": False}
    page = (await _doc(client, lead_auth, "meetings/2026-11-19-sync")).json()
    assert (page["body_md"], page["title"], page["version"]) == (hand_made, "Hand-made", 1)
    r = await _call(client, "GET", lead_auth, f"/meetings/{meeting['id']}/occurrences/2026-11-19")
    assert r.json()["notes_path"] == "meetings/2026-11-19-sync"
    changes = await _notes_changes(meeting["id"])
    assert [c.payload_json for c in changes] == [
        {"doc_path": "meetings/2026-11-19-sync", "created": False}
    ]


async def test_no_template_is_notes_template_missing_and_writes_nothing(client, lead, login):
    (lead_auth,) = await _auths(client, login, lead)
    meeting = await _make(client, lead_auth)

    r = await _call(client, "POST", lead_auth, _notes(meeting))
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "notes_template_missing"
    assert await _count(DocPage) == 0
    assert await _count(MeetingOccurrenceNote) == 0
    assert await _notes_changes(meeting["id"]) == []


async def test_a_member_is_refused_before_any_lookup(client, lead, alice, login):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    await _template(lead)
    meeting = await _make(client, lead_auth)
    for path in (_notes(meeting), _notes(999_999), _notes(meeting, "not-a-date")):
        r = await _call(client, "POST", alice_auth, path)
        assert r.status_code == 403, r.text
        assert r.json()["code"] == "forbidden"
    assert await _count(DocPage) == 1  # the template only
    assert await _count(MeetingOccurrenceNote) == 0

    r = await _call(client, "POST", lead_auth, _notes(999_999))
    assert r.status_code == 404, r.text
    assert r.json()["code"] == "not_found"


@pytest.mark.parametrize("day", ["2026-11-13", "2026-11-05x", "2026-02-30", "2026-10-29"])
async def test_only_a_date_of_the_series_takes_notes(client, lead, login, day):
    (lead_auth,) = await _auths(client, login, lead)
    await _template(lead)
    meeting = await _make(client, lead_auth)
    r = await _call(client, "POST", lead_auth, _notes(meeting, day))
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "unknown_occurrence"
    assert await _count(MeetingOccurrenceNote) == 0


async def test_a_cancelled_series_takes_no_notes(client, lead, login):
    """R1 WR-06, D-35: every write on a cancelled series but a restore is 409
    `meeting_cancelled`, notes included; nothing is written."""
    (lead_auth,) = await _auths(client, login, lead)
    await _template(lead)
    meeting = await _make(client, lead_auth)
    r = await _call(client, "POST", lead_auth, f"/meetings/{meeting['id']}/cancel", json={})
    assert r.status_code == 200, r.text
    r = await _call(client, "POST", lead_auth, _notes(meeting, "2026-11-05"))
    assert (r.status_code, r.json()["code"]) == (409, "meeting_cancelled")
    assert await _count(MeetingOccurrenceNote) == 0
    assert await _notes_changes(meeting["id"]) == []


def _one_on_one(*ids: int) -> dict:
    return dict(
        THURSDAY_SYNC,
        title="1:1",
        kind="one_on_one",
        audience="selected",
        attendee_ids=list(ids),
    )


async def test_1_1_notes_name_the_attendee_and_stay_the_leads(client, mk_user, bob, login):
    andrew = await mk_user("andrew", "Andrew", role="lead")
    olya = await mk_user("Olya.K_2", "Olya")
    andrew_auth, olya_auth, bob_auth = await _auths(client, login, andrew, olya, bob)
    await _template(andrew)
    with_olya = await _make(client, andrew_auth, _one_on_one(andrew.id, olya.id))
    with_bob = await _make(client, andrew_auth, _one_on_one(andrew.id, bob.id))

    r = await _call(client, "POST", andrew_auth, _notes(with_olya))
    assert r.status_code == 200, r.text
    assert r.json() == {"notes_path": "meetings/2026-11-12-one-on-one-olya-k-2", "created": True}
    r = await _call(client, "POST", andrew_auth, _notes(with_bob))
    assert r.json()["notes_path"] == "meetings/2026-11-12-one-on-one-bob"

    for meeting, path, member_auth in (
        (with_olya, "meetings/2026-11-12-one-on-one-olya-k-2", olya_auth),
        (with_bob, "meetings/2026-11-12-one-on-one-bob", bob_auth),
    ):
        page = await _doc(client, andrew_auth, path)
        assert page.json()["visibility"] == "lead"
        occ = f"/meetings/{meeting['id']}/occurrences/{DAY}"
        r = await _call(client, "GET", member_auth, occ)
        assert r.status_code == 200, r.text
        assert r.json()["notes_path"] is None
        r = await _doc(client, member_auth, path)
        assert r.status_code == 404, r.text
        assert r.json()["code"] == "not_found"
        r = await _call(client, "GET", andrew_auth, occ)
        assert r.json()["notes_path"] == path


async def test_two_meetings_on_one_date_get_two_pages(client, lead, login):
    (lead_auth,) = await _auths(client, login, lead)
    await _template(lead)
    first = await _make(client, lead_auth)
    second = await _make(client, lead_auth, dict(THURSDAY_SYNC, start_local="2026-11-05T10:00"))

    r = await _call(client, "POST", lead_auth, _notes(first))
    assert r.json() == {"notes_path": "meetings/2026-11-12-sync", "created": True}
    r = await _call(client, "POST", lead_auth, _notes(second))
    assert r.status_code == 200, r.text
    assert r.json() == {"notes_path": f"meetings/2026-11-12-sync-{second['id']}", "created": True}
    page = (await _doc(client, lead_auth, f"meetings/2026-11-12-sync-{second['id']}")).json()
    assert page["body_md"].splitlines()[0].endswith(f"(/meetings?occ={second['id']}:{DAY})")
    assert (await _doc(client, lead_auth, "meetings/2026-11-12-sync")).json()["version"] == 1


async def test_a_long_1_1_path_is_cut_to_a_valid_path(client, lead, mk_user, login):
    people = [await mk_user(f"{c}" * 32, c.upper()) for c in "abcdefg"]
    (lead_auth,) = await _auths(client, login, lead)
    await _template(lead)
    meeting = await _make(client, lead_auth, _one_on_one(lead.id, *(p.id for p in people)))

    r = await _call(client, "POST", lead_auth, _notes(meeting))
    assert r.status_code == 200, r.text
    path = r.json()["notes_path"]
    assert len(path) <= doc_outline.PATH_MAX
    assert path.startswith(f"meetings/{DAY}-one-on-one-{'a' * 32}-{'b' * 32}")
    assert not path.endswith("-")
    assert doc_outline.is_valid_path(path)
    assert (await _doc(client, lead_auth, path)).status_code == 200


def test_the_collision_suffix_survives_the_cut():
    meeting = Meeting(id=4242, kind="one_on_one", organizer_id=1)
    names = [c * 32 for c in "abcdefg"]
    base = meeting_service.notes_path_for(meeting, date(2026, 11, 12), names, set())
    assert len(base) == doc_outline.PATH_MAX
    taken = meeting_service.notes_path_for(meeting, date(2026, 11, 12), names, {base})
    assert taken.endswith("-4242")
    assert len(taken) <= doc_outline.PATH_MAX
    assert doc_outline.is_valid_path(taken)
    assert taken != base


def test_a_taken_suffixed_path_tries_the_next_suffix():
    """R1 IN-03: `-<id>` may itself be taken (a 1:1 with someone whose name slugs to it)."""
    meeting = Meeting(id=7, kind="one_on_one", organizer_id=1)
    day = date(2026, 11, 12)
    taken = {
        "meetings/2026-11-12-one-on-one-olya",
        "meetings/2026-11-12-one-on-one-olya-7",
        "meetings/2026-11-12-one-on-one-olya-7-2",
    }
    path = meeting_service.notes_path_for(meeting, day, ["olya"], taken)
    assert path == "meetings/2026-11-12-one-on-one-olya-7-3"


async def test_a_1_1_whose_suffix_is_another_persons_path_gets_its_own_page(
    client, lead, mk_user, login
):
    """R1 IN-03: before the fix the second suffix clash ended in an IntegrityError (500)."""
    (lead_auth,) = await _auths(client, login, lead)
    await _template(lead)
    olya = await mk_user("olya", "Olya")
    late = await _make(client, lead_auth, _one_on_one(lead.id, olya.id))
    namesake = await mk_user(f"olya_{late['id']}", "Olya Too")
    other = await _make(client, lead_auth, _one_on_one(lead.id, namesake.id))
    first = await _make(client, lead_auth, _one_on_one(lead.id, olya.id))
    for meeting, expected in (
        (other, f"meetings/{DAY}-one-on-one-olya-{late['id']}"),
        (first, f"meetings/{DAY}-one-on-one-olya"),
        (late, f"meetings/{DAY}-one-on-one-olya-{late['id']}-2"),
    ):
        r = await _call(client, "POST", lead_auth, _notes(meeting))
        assert r.status_code == 200, r.text
        assert r.json() == {"notes_path": expected, "created": True}


@pytest.mark.parametrize(
    ("kind", "names", "expected"),
    [
        ("sync", ["ignored"], "meetings/2026-11-12-sync"),
        ("retro", [], "meetings/2026-11-12-retro"),
        ("one_on_one", [], "meetings/2026-11-12-one-on-one"),
        (
            "one_on_one",
            ["Zed", "__", "Olya.K_2", "anna--B"],
            "meetings/2026-11-12-one-on-one-anna-b-olya-k-2-zed",
        ),
    ],
)
def test_the_path_rule(kind, names, expected):
    meeting = Meeting(id=7, kind=kind, organizer_id=1)
    assert meeting_service.notes_path_for(meeting, date(2026, 11, 12), names, set()) == expected


def test_a_cut_never_leaves_a_trailing_dash():
    meeting = Meeting(id=7, kind="one_on_one", organizer_id=1)
    names = [c * 32 for c in "abcde"] + ["zzz", "zzzz"]  # the cut at 200 lands on a '-'
    path = meeting_service.notes_path_for(meeting, date(2026, 11, 12), names, set())
    assert path.endswith("-zzz")
    assert len(path) == doc_outline.PATH_MAX - 1


@pytest.mark.parametrize(
    ("template", "expected"),
    [
        ("# Meeting\n\n## Agenda\n", "# Sync · 2026-11-12\n\n## Agenda\n"),
        ("Intro\n# Meeting\n# Second\n", "Intro\n# Sync · 2026-11-12\n# Second\n"),
        ("## Agenda\n\n-\n", "# Sync · 2026-11-12\n\n## Agenda\n\n-\n"),
        ("", "# Sync · 2026-11-12\n"),
    ],
)
def test_the_template_heading_carries_the_title_and_date(template, expected):
    meeting = Meeting(id=3, title="Sync", kind="sync")
    body = meeting_service.notes_body(meeting, date(2026, 11, 12), template)
    backlink, blank, rest = body.split("\n", 2)
    assert backlink == "[Sync on 2026-11-12 in the tracker](/meetings?occ=3:2026-11-12)"
    assert blank == ""
    assert rest == expected


def test_a_title_with_brackets_keeps_the_backlink_a_link():
    meeting = Meeting(id=3, title="Demo [beta] \\ v2", kind="demo")
    body = meeting_service.notes_body(meeting, date(2026, 11, 12), "")
    assert body.splitlines()[0] == (
        "[Demo \\[beta\\] \\\\ v2 on 2026-11-12 in the tracker](/meetings?occ=3:2026-11-12)"
    )


# ── The «Созвоны» note and the template (D-31, A15, A21) ─────────────────────────────────────

NOTE = (
    "Расписание созвонов теперь в трекере: [/meetings](/meetings) — время показывается в вашем "
    "часовом поясе."
)
SCHEDULE_BODY = "# Созвоны\n\nПн 20:00 — синк.\n"
MISSING_PAGE = "The Docs page 'meetings' does not exist. Create it first, then run this again."


async def _page_state(path: str) -> tuple[DocPage, list[DocPageVersion]] | None:
    async with SessionLocal() as db:
        page = (await db.execute(select(DocPage).where(DocPage.path == path))).scalar_one_or_none()
        if page is None:
            return None
        versions = await db.execute(
            select(DocPageVersion)
            .where(DocPageVersion.page_id == page.id)
            .order_by(DocPageVersion.version)
        )
        return page, list(versions.scalars())


async def test_the_command_adds_the_note_and_the_template_once(lead):
    from src import cli

    await _page(lead, "meetings", SCHEDULE_BODY, title="Созвоны")

    lines = await cli._meetings_doc_note("LEAD")
    assert lines == [
        "Added the note to the Docs page 'meetings' (version 2, by lead).",
        "Created the Docs page 'meetings/template'.",
    ]
    _, versions = await _page_state("meetings")
    assert [v.version for v in versions] == [1, 2]
    assert versions[-1].author_id == lead.id
    assert versions[-1].body_md == NOTE + "\n\n" + SCHEDULE_BODY
    template, template_versions = await _page_state("meetings/template")
    assert (template.visibility, template.created_by) == ("team", lead.id)
    assert template_versions[0].author_id == lead.id
    assert template_versions[0].body_md.startswith("# Встреча\n")
    for heading in ("## Повестка", "## Решения", "## Задачи"):
        assert heading in template_versions[0].body_md

    lines = await cli._meetings_doc_note("lead")
    assert lines == [
        "The note is already present on the Docs page 'meetings'.",
        "The Docs page 'meetings/template' already exists.",
    ]
    _, versions = await _page_state("meetings")
    assert len(versions) == 2
    _, template_versions = await _page_state("meetings/template")
    assert len(template_versions) == 1


async def test_the_command_keeps_a_note_the_lead_moved_and_an_existing_template(lead):
    from src import cli

    await _page(lead, "meetings", f"# Созвоны\n\n{NOTE}\n", title="Созвоны")
    await _page(lead, "meetings/template", "# Своя\n", title="Template", visibility="lead")
    assert await cli._meetings_doc_note("lead") == [
        "The note is already present on the Docs page 'meetings'.",
        "The Docs page 'meetings/template' already exists.",
    ]
    _, versions = await _page_state("meetings")
    assert len(versions) == 1


async def test_a_missing_schedule_page_creates_nothing(lead):
    from src import cli

    with pytest.raises(cli.CommandRefusedError) as refused:
        await cli._meetings_doc_note("lead")
    assert str(refused.value) == MISSING_PAGE
    assert await _count(DocPage) == 0


async def test_the_service_refuses_a_member(alice, lead):
    from src.core.errors import ForbiddenError

    async with SessionLocal() as db:  # refused before the page is looked up
        actor = await db.get(User, alice.id)
        with pytest.raises(ForbiddenError):
            await meeting_service.ensure_docs_pages(db, actor=actor)
    await _page(lead, "meetings", SCHEDULE_BODY)
    async with SessionLocal() as db:
        actor = await db.get(User, alice.id)
        with pytest.raises(ForbiddenError):
            await meeting_service.ensure_docs_pages(db, actor=actor)
    assert await _page_state("meetings/template") is None


async def test_the_seed_pages_make_create_notes_work(client, lead, login):
    from src.services.authz import SYSTEM

    for _ in range(2):
        async with SessionLocal() as db:
            await meeting_service.ensure_docs_pages(db, actor=SYSTEM, create_schedule_page=True)
            await db.commit()
    page, versions = await _page_state("meetings")
    assert len(versions) == 1
    assert NOTE in versions[0].body_md
    assert page.visibility == "team"
    assert (await _page_state("meetings/template"))[0].visibility == "team"

    (lead_auth,) = await _auths(client, login, lead)
    meeting = await _make(client, lead_auth)
    r = await _call(client, "POST", lead_auth, _notes(meeting))
    assert r.json() == {"notes_path": "meetings/2026-11-12-sync", "created": True}
    body = (await _doc(client, lead_auth, "meetings/2026-11-12-sync")).json()["body_md"]
    assert f"# Thursday sync · {DAY}" in body.splitlines()
    assert "## Повестка" in body


# The command as the operator runs it: a subprocess on a fresh migrated file DB (test_cli.py).


def _doc_rows(tmp_path) -> dict[str, tuple]:
    with sqlite3.connect(tmp_path / "cli.db") as conn:
        rows = conn.execute(
            "SELECT p.path, p.visibility, p.current_version, v.body_md FROM doc_pages p "
            "JOIN doc_page_versions v ON v.page_id = p.id AND v.version = p.current_version"
        ).fetchall()
    return {path: (visibility, version, body) for path, visibility, version, body in rows}


def test_the_command_after_the_seed_changes_nothing(tmp_path):
    from .test_cli import _cli, _run

    assert _run(tmp_path, "-m", "alembic", "upgrade", "head").returncode == 0
    for _ in range(2):
        r = _cli(tmp_path, "seed")
        assert r.returncode == 0, r.stdout + r.stderr
    rows = _doc_rows(tmp_path)
    assert rows["meetings"][:2] == ("team", 1)
    assert NOTE in rows["meetings"][2]
    assert rows["meetings/template"][:2] == ("team", 1)

    r = _cli(tmp_path, "create-user", "--username", "Andrew", "--name", "Andrew", "--role", "lead")
    assert r.returncode == 0, r.stdout + r.stderr
    r = _cli(tmp_path, "meetings-doc-note", "--as", "andrew")
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.splitlines() == [
        "The note is already present on the Docs page 'meetings'.",
        "The Docs page 'meetings/template' already exists.",
    ]
    assert _doc_rows(tmp_path) == rows


def test_the_command_refuses_plainly(tmp_path):
    from .test_cli import _cli, _run

    assert _run(tmp_path, "-m", "alembic", "upgrade", "head").returncode == 0
    assert (
        _cli(tmp_path, "create-user", "-u", "andrew", "-n", "A", "--role", "lead").returncode == 0
    )
    assert _cli(tmp_path, "create-user", "-u", "mira", "-n", "Mira").returncode == 0

    r = _cli(tmp_path, "meetings-doc-note", "--as", "andrew")
    assert r.returncode == 1, r.stdout + r.stderr
    assert r.stderr.strip() == MISSING_PAGE
    assert "Traceback" not in r.stderr
    assert _doc_rows(tmp_path) == {}

    for who, code in (("mira", "forbidden"), ("github", "system_user"), ("nobody", "not_found")):
        r = _cli(tmp_path, "meetings-doc-note", "--as", who)
        assert r.returncode == 1, (who, r.stdout + r.stderr)
        assert f"(code: {code})" in r.stderr, (who, r.stderr)
        assert "Traceback" not in r.stderr
    assert _doc_rows(tmp_path) == {}
