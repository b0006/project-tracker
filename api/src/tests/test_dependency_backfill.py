"""The dependency backfill (Phase 9 D-11, D-13, D-14): the plan over many tickets and the
`backfill-dependencies` command. The JSON preview runs as a subprocess against a temp settings
file, the way the operator runs it; it must never open a database."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from src import cli
from src.core.db import SessionLocal
from src.core.dep_graph import MAX_DEPENDENCIES
from src.core.dependency_backfill import (
    BackfillRow,
    mark_failed,
    plan_backfill,
    render_markdown,
    summary_lines,
    to_json,
)
from src.core.errors import AppError
from src.models import ActivityEvent, Notification, Ticket, User
from src.services import ticket_service, user_service

API_ROOT = Path(__file__).resolve().parents[2]


def _env(tmp_path: Path) -> dict[str, str]:
    return {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(tmp_path),
        "ENVIRONMENT": "development",
        "JWT_SECRET": "cli-test-secret-" + "x" * 40,
        "DATABASE_URL": f"sqlite+aiosqlite:///{tmp_path / 'cli.db'}",
        "ATTACHMENTS_DIR": str(tmp_path / "attachments"),
        "GITHUB_TOKEN": "",
        "TELEGRAM_BOT_TOKEN": "",
    }


def _cli(tmp_path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "src.cli", *args],
        cwd=API_ROOT,
        env=_env(tmp_path),
        capture_output=True,
        text=True,
        timeout=120,
    )


_EXPORT = [
    {"id": 7, "key": "UL-7", "status": "DONE", "body_md": "**Зависимости.** Ничего не ждёт."},
    {"id": 8, "key": "UL-8", "status": "TODO", "body_md": "Без строки зависимостей."},
    {
        "id": 12,
        "key": "UL-12",
        "status": "TODO",
        "body_md": "Сделать.\n\n**Зависимости.** Нужны: UL-7, UL-8 (база). Разблокирует: UL-13.",
    },
]


def test_plan_over_three_tickets_adds_two_links_on_one():
    rows = [BackfillRow(id=t["id"], status=t["status"], body_md=t["body_md"]) for t in _EXPORT]
    plan = plan_backfill(rows, {})
    assert plan.links == {12: [7, 8]}
    assert plan.links_count == 2


def test_tracer_dry_run_over_a_json_export_writes_nothing(tmp_path: Path):
    export = tmp_path / "export.json"
    export.write_text(json.dumps(_EXPORT, ensure_ascii=False), encoding="utf-8")

    r = _cli(tmp_path, "backfill-dependencies", "--from-json", str(export))

    assert r.returncode == 0, r.stdout + r.stderr
    assert "links: 2 to add on 1 ticket" in r.stdout, r.stdout
    assert "source export.json" in r.stdout
    assert str(tmp_path) not in r.stdout
    assert r.stdout.rstrip().endswith(
        "Preview only: nothing was written. Run again with --apply to write the links."
    )
    assert not (tmp_path / "cli.db").exists()


def _row(ticket_id: int, line: str, status: str = "TODO", depends_on=()) -> BackfillRow:
    return BackfillRow(
        id=ticket_id,
        status=status,
        body_md=f"Тело.\n\n**Зависимости.** {line}" if line else "Без строки.",
        depends_on=tuple(depends_on),
    )


def _skips(plan) -> list[tuple[str, int, int, tuple[int, ...]]]:
    return [(s.reason, s.ticket, s.target, s.path) for s in plan.skipped]


def test_self_missing_and_stored_needs_are_skipped():
    rows = [_row(1, "Нужны: UL-1, UL-2, UL-99, UL-3."), _row(2, ""), _row(3, "")]
    plan = plan_backfill(rows, {1: [2]})
    assert plan.links == {1: [3]}
    assert _skips(plan) == [
        ("self_link", 1, 1, ()),
        ("already_linked", 1, 2, ()),
        ("missing_target", 1, 99, ()),
    ]


def test_a_row_depends_on_counts_as_stored():
    plan = plan_backfill([_row(1, "Нужны: UL-2.", depends_on=[2]), _row(2, "")], {})
    assert plan.links == {}
    assert _skips(plan) == [("already_linked", 1, 2, ())]


def test_a_loop_is_skipped_on_the_second_ticket_in_id_order_with_its_path():
    plan = plan_backfill([_row(4, "Нужен UL-9."), _row(9, "Нужен UL-4.")], {})
    assert plan.links == {4: [9]}
    assert _skips(plan) == [("would_loop", 9, 4, (9, 4, 9))]


def test_a_loop_through_stored_links_is_skipped():
    plan = plan_backfill([_row(1, "Нужен UL-3."), _row(2, ""), _row(3, "")], {2: [1], 3: [2]})
    assert plan.links == {}
    assert _skips(plan) == [("would_loop", 1, 3, (1, 3, 2, 1))]


def test_needs_over_the_cap_are_skipped_as_too_many():
    targets = list(range(100, 100 + MAX_DEPENDENCIES + 2))
    line = "Нужны: " + ", ".join(f"UL-{t}" for t in targets) + "."
    plan = plan_backfill([_row(1, line), *(_row(t, "") for t in targets)], {})
    assert plan.links[1] == targets[:MAX_DEPENDENCIES]
    assert [s.target for s in plan.skipped if s.reason == "too_many"] == targets[MAX_DEPENDENCIES:]


def test_the_unblocks_cross_check_is_informational():
    rows = [
        _row(1, "Ничего не ждёт. Разблокирует: UL-2, UL-3, UL-77, UL-4…UL-6."),
        _row(2, "Нужен UL-1."),  # mirrored
        _row(3, ""),  # claimed by UL-1, does not need it
        _row(5, "Нужны: UL-1, UL-3."),  # UL-1's range covers UL-5; UL-3 claims nothing
    ]
    plan = plan_backfill(rows, {})
    notes = [(c.reason, c.ticket, c.other, c.text) for c in plan.cross_check]
    assert notes == [
        ("unblocks_not_mirrored", 1, 3, ""),
        ("unblocks_missing_target", 1, 77, ""),
        ("unblocks_range", 1, None, "UL-4…UL-6"),
        ("need_not_claimed", 5, 3, ""),
    ]
    assert plan.links == {2: [1], 5: [1, 3]}  # the claims never become links


FIXTURE = Path(__file__).parent / "fixtures" / "dependency_lines.json"


def _fixture_rows() -> list[BackfillRow]:
    return [
        BackfillRow(id=t["id"], status=t["status"], body_md=t["body_md"])
        for t in json.loads(FIXTURE.read_text(encoding="utf-8"))
    ]


def test_fixture_totals_match_the_measured_taxonomy():
    """The 2026-11-12 copy of the live tickets (dependency lines only), RESEARCH's taxonomy."""
    rows = _fixture_rows()
    assert len(rows) == 169
    plan = plan_backfill(rows, {})
    assert (plan.links_count, len(plan.links)) == (423, 163)
    assert plan.with_line == 167
    assert plan.skipped == []  # 0 self links, 0 missing targets, 0 loops
    assert dict(plan.finding_counts(plan.ambiguous)) == {
        "no_needs_clause": 1,
        "keys_after_semicolon": 9,
        "prose_item": 3,
        "no_key_item": 2,
        "hedged_item": 1,
    }
    assert dict(plan.finding_counts(plan.info)) == {
        "no_dependency_line": 2,
        "explicit_none": 2,
        "key_in_parentheses": 1,
        "mentioned_elsewhere": 39,
    }
    assert dict(plan.cross_counts()) == {
        "unblocks_not_mirrored": 84,
        "unblocks_missing_target": 1,
        "unblocks_range": 2,
        "need_not_claimed": 176,
    }
    # The ambiguous tickets RESEARCH names, never linked.
    assert 183 not in plan.links[186]
    assert 101 not in plan.links.get(102, [])
    assert plan.links[197] == [207, 156]


def test_the_report_has_every_section_and_no_path():
    rows = [
        _row(1, "Нужны: UL-2, контракт из UL-3 | x. Разблокирует: UL-9."),
        _row(2, ""),
        _row(3, ""),
    ]
    plan = plan_backfill(rows, {})
    md = render_markdown(plan, source="tickets.json", applied=False, actor="nobody")
    for section in (
        "## Summary",
        "## Will link",
        "## Skipped",
        "## Ambiguous (not linked)",
        "## Info",
        "## Разблокирует cross-check (informational)",
        "## How to apply",
    ):
        assert section in md
    assert "- links: 1 to add on 1 ticket" in md
    assert (
        "0 self_link, 0 missing_target, 0 already_linked, 0 previously_removed, 0 would_loop" in md
    )
    assert "| UL-1 | TODO | UL-2 | UL-2 |" in md
    assert "контракт из UL-3 \\| x" in md  # a pipe in an excerpt never breaks the table
    data = to_json(plan, source="tickets.json", applied=False, actor="nobody")
    assert data["will_link"] == [
        {"ticket": "UL-1", "status": "TODO", "needs": ["UL-2"], "as_written": ["UL-2"]}
    ]
    assert data["ambiguous"][0]["keys"] == ["UL-3"]
    assert json.dumps(data, ensure_ascii=False)


def test_will_link_shows_each_item_as_written_with_its_note():
    """CR-01: the lead reviews what each link rests on, the note in parentheses included."""
    rows = [
        _row(1, "Нужны: UL-2 (лента), UL-3 и UL-4 (готовы), UL-5 (опционально)."),
        *(_row(i, "") for i in (2, 3, 4, 5)),
    ]
    plan = plan_backfill(rows, {})
    assert plan.links[1] == [2, 3, 4]
    md = render_markdown(plan, source="tickets.json", applied=False, actor="nobody")
    assert "| UL-1 | TODO | UL-2, UL-3, UL-4 | UL-2 (лента) · UL-3 и UL-4 (готовы) |" in md
    data = to_json(plan, source="tickets.json", applied=False, actor="nobody")
    assert data["will_link"][0]["as_written"] == ["UL-2 (лента)", "UL-3 и UL-4 (готовы)"]
    assert [(f["reason"], f["keys"]) for f in data["ambiguous"]] == [("hedged_item", ["UL-5"])]


def test_a_refused_ticket_moves_to_skipped_under_the_code():
    plan = plan_backfill([_row(1, "Нужны: UL-2."), _row(2, "")], {})
    failed = mark_failed(plan, 1, "dependency_cycle")
    assert failed.links == {}
    assert _skips(failed) == [("dependency_cycle", 1, 2, ())]
    assert "links: 0 added on 0 tickets" in "\n".join(
        summary_lines(failed, source="x", applied=True, actor="SYSTEM")
    )


# --- the command over the database (in process, on the test DB) -------------------------------

BASE = "/api/v1"


async def _ticket(client: AsyncClient, auth: dict, body: str = "") -> int:
    r = await client.post(
        f"{BASE}/tickets",
        json={"title": "Backfill probe", "area": "BACKEND", "body_md": body},
        headers=auth,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _set_body(client: AsyncClient, auth: dict, ticket_id: int, line: str) -> str:
    body = f"Сделать.\n\n**Зависимости.** {line}\n\nКонец."  # noqa: RUF001
    r = await client.patch(f"{BASE}/tickets/{ticket_id}", json={"body_md": body}, headers=auth)
    assert r.status_code == 200, r.text
    return body


async def _counts() -> tuple[int, int]:
    async with SessionLocal() as db:
        events = (
            await db.execute(
                select(func.count())
                .select_from(ActivityEvent)
                .where(ActivityEvent.kind == "DEPENDENCY_CHANGE")
            )
        ).scalar_one()
        notes = (await db.execute(select(func.count()).select_from(Notification))).scalar_one()
    return events, notes


async def _edges() -> dict[int, list[int]]:
    async with SessionLocal() as db:
        return await ticket_service.dependency_edges(db)


async def _dep_events() -> list[ActivityEvent]:
    async with SessionLocal() as db:
        return list(
            (
                await db.execute(
                    select(ActivityEvent)
                    .where(ActivityEvent.kind == "DEPENDENCY_CHANGE")
                    .order_by(ActivityEvent.id)
                )
            ).scalars()
        )


async def _bodies() -> dict[int, str]:
    async with SessionLocal() as db:
        return dict((await db.execute(select(Ticket.id, Ticket.body_md))).tuples().all())


@pytest.fixture
async def three(client: AsyncClient, lead: User, lead_auth: dict) -> tuple[int, int, int]:
    """UL-a needs nothing; UL-b needs UL-a; UL-c needs UL-a and UL-b (and a prose item)."""
    a = await _ticket(client, lead_auth)
    b = await _ticket(client, lead_auth)
    c = await _ticket(client, lead_auth)
    await _set_body(client, lead_auth, a, f"Ничего не ждёт. Разблокирует: UL-{b}, UL-{c}.")
    await _set_body(client, lead_auth, b, f"Нужен UL-{a}.")
    await _set_body(client, lead_auth, c, f"Нужны: UL-{a}, UL-{b}, контракт из UL-{b}.")
    return a, b, c


async def test_preview_writes_nothing(three):
    a, b, c = three
    before = await _counts()
    plan, actor = await cli._backfill_dependencies("lead", apply=False)
    assert actor == "lead"
    assert plan.links == {b: [a], c: [a, b]}
    assert await _edges() == {}
    assert await _counts() == before


async def test_apply_is_silent_lead_credited_never_edits_bodies_and_is_idempotent(three, lead):
    a, b, c = three
    bodies = await _bodies()
    events_before, notes_before = await _counts()

    plan, _ = await cli._backfill_dependencies("lead", apply=True)

    assert plan.links_count == 3
    assert await _edges() == {b: [a], c: [a, b]}
    events = await _dep_events()
    assert [(e.ticket_id, e.actor_id) for e in events] == [(b, lead.id), (c, lead.id)]
    assert await _counts() == (events_before + 2, notes_before)  # no notification row
    assert await _bodies() == bodies

    again, _ = await cli._backfill_dependencies("lead", apply=True)
    assert again.links == {}
    assert sorted(s.reason for s in again.skipped) == ["already_linked"] * 3
    assert await _counts() == (events_before + 2, notes_before)


async def test_apply_keeps_a_link_added_by_hand(client, lead_auth, three):
    a, b, c = three
    extra = await _ticket(client, lead_auth)
    r = await client.put(f"{BASE}/tickets/{c}/dependencies/{extra}", headers=lead_auth)
    assert r.status_code == 200, r.text

    await cli._backfill_dependencies("lead", apply=True)

    assert await _edges() == {b: [a], c: sorted([a, b, extra])}


async def test_a_rerun_never_brings_back_a_link_someone_removed(client, lead_auth, three):
    """WR-03: a pair a DEPENDENCY_CHANGE on the ticket ever listed as removed is skipped as
    `previously_removed`, in the preview and on --apply; the other links are untouched."""
    a, b, c = three
    await cli._backfill_dependencies("lead", apply=True)
    r = await client.delete(f"{BASE}/tickets/{c}/dependencies/{a}", headers=lead_auth)
    assert r.status_code == 204, r.text
    assert await _edges() == {b: [a], c: [b]}

    preview, _ = await cli._backfill_dependencies("lead", apply=False)
    assert preview.links == {}
    assert ("previously_removed", c, a) in [(s.reason, s.ticket, s.target) for s in preview.skipped]
    events_before = await _counts()

    again, _ = await cli._backfill_dependencies("lead", apply=True)
    assert again.links == {}
    assert sorted(s.reason for s in again.skipped) == [
        "already_linked",
        "already_linked",
        "previously_removed",
    ]
    assert await _edges() == {b: [a], c: [b]}
    assert await _counts() == events_before


def test_the_plan_skips_a_removed_pair_but_keeps_a_stored_one():
    rows = [_row(1, "Нужны: UL-2, UL-3."), _row(2, ""), _row(3, "")]
    plan = plan_backfill(rows, {1: [3]}, {1: {2, 3}})
    assert plan.links == {}
    assert sorted((s.reason, s.target) for s in plan.skipped) == [
        ("already_linked", 3),
        ("previously_removed", 2),
    ]
    md = render_markdown(plan, source="tickets.json", applied=False, actor="nobody")
    assert "1 already_linked, 1 previously_removed" in md


async def test_apply_without_as_is_credited_to_system(three):
    await cli._backfill_dependencies(None, apply=True)
    events = await _dep_events()
    assert len(events) == 2
    assert {e.actor_id for e in events} == {None}


async def test_as_must_be_an_active_lead(three, member):
    async with SessionLocal() as db:
        await user_service.github_system_user(db)
        await db.commit()
    for username, code in (
        ("member", "forbidden"),
        ("github", "system_user"),
        ("ghost", "not_found"),
    ):
        with pytest.raises(AppError) as err:
            await cli._backfill_dependencies(username, apply=True)
        assert err.value.code == code, username
    assert await _edges() == {}
    assert (await _counts())[0] == 0


async def test_a_ticket_the_service_refuses_is_reported_and_the_rest_apply(monkeypatch, three):
    a, b, c = three
    real = ticket_service.update_ticket

    async def refuse_c(db, *, actor, ticket, patch, **kw):
        if ticket.id == c:
            from src.core.errors import UnprocessableError

            raise UnprocessableError("dependency_cycle", "loop")
        return await real(db, actor=actor, ticket=ticket, patch=patch, **kw)

    monkeypatch.setattr(ticket_service, "update_ticket", refuse_c)
    plan, _ = await cli._backfill_dependencies("lead", apply=True)
    assert plan.links == {b: [a]}
    assert [(s.reason, s.ticket) for s in plan.skipped] == [("dependency_cycle", c)] * 2
    assert await _edges() == {b: [a]}


# --- refusals and reports (subprocess) ----------------------------------------------------------


@pytest.mark.parametrize("extra", [["--apply"], ["--as", "lead"], ["--apply", "--as", "lead"]])
def test_from_json_refuses_apply_and_as(tmp_path: Path, extra: list[str]):
    export = tmp_path / "export.json"
    export.write_text(json.dumps(_EXPORT, ensure_ascii=False), encoding="utf-8")
    r = _cli(tmp_path, "backfill-dependencies", "--from-json", str(export), *extra)
    assert r.returncode == 1
    assert r.stderr.strip() == "--from-json is preview only: it reads a file, not the database."
    assert r.stdout == ""
    assert not (tmp_path / "cli.db").exists()


@pytest.mark.parametrize(
    ("content", "says"),
    [
        (b"{not json", "is not a JSON document"),
        (b'{"rows": []}', "is not a list of tickets"),
        (b'[{"status": "TODO"}]', "has no ticket id"),
    ],
)
def test_from_json_refuses_a_bad_file(tmp_path: Path, content: bytes, says: str):
    export = tmp_path / "bad.json"
    export.write_bytes(content)
    r = _cli(tmp_path, "backfill-dependencies", "--from-json", str(export))
    assert r.returncode == 1
    assert says in r.stderr
    assert str(tmp_path) not in r.stderr


def test_from_json_writes_markdown_json_and_stdout_reports(tmp_path: Path):
    export = tmp_path / "export.json"
    rows = [*_EXPORT, {"key": "UL-13", "status": "TODO", "body_md": "x", "depends_on": ["UL-12"]}]
    rows[2] = {**rows[2], "depends_on": [{"id": 7, "key": "UL-7"}]}
    export.write_text(json.dumps({"items": rows}, ensure_ascii=False), encoding="utf-8")

    r = _cli(
        tmp_path,
        "backfill-dependencies",
        "--from-json",
        str(export),
        "--report",
        str(tmp_path / "r.md"),
    )
    assert r.returncode == 0, r.stderr
    assert "links: 1 to add on 1 ticket" in r.stdout  # UL-12 → UL-7 is stored in the export
    md = (tmp_path / "r.md").read_text(encoding="utf-8")
    assert "## Will link" in md and "Source: `export.json`" in md and str(tmp_path) not in md

    r = _cli(
        tmp_path,
        "backfill-dependencies",
        "--from-json",
        str(export),
        "--report",
        str(tmp_path / "r.json"),
    )
    data = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert data["will_link"] == [
        {"ticket": "UL-12", "status": "TODO", "needs": ["UL-8"], "as_written": ["UL-8 (база)"]}
    ]
    assert data["skipped"] == [
        {"reason": "already_linked", "ticket": "UL-12", "key": "UL-7", "path": []}
    ]

    r = _cli(tmp_path, "backfill-dependencies", "--from-json", str(export), "--report", "-")
    assert r.returncode == 0 and "## Ambiguous (not linked)" in r.stdout
    assert not (tmp_path / "cli.db").exists()
