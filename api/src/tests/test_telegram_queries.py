"""The query answers at the service level (Phase 10, BOTQ-03, BOTQ-04; D-04, D-08, D-09, D-10,
D-11, D-24).

`/t`: the card is built from the read models the ticket page uses (cycle info, dependencies, PR
summary, phase, stuck), up to three tickets with "not found" and "up to 3" notes, the usage line
for a malformed ref, and no people-written text that pings or turns into a command.

The team answers (`/who`, `/stuck`, `/review`, `/daily`, `/week`, `/free`, `/blocked`) read the
Team, Cycles and Daily pages' read models, are capped with "…and N more → <link>", stay within
the budget and show no per-person count. `/who` also has a tracer through the real worker tick.

Tickets are seeded through `ticket_service` inside a frozen clock; `telegram_query_service.answer`
runs on a hand-built `QueryIntent`. No Bot API is involved.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from httpx import AsyncClient
from sqlalchemy import select

from src.core.bot_commands import QUERY_COMMANDS
from src.core.config import settings
from src.core.db import SessionLocal
from src.models import Ticket, TicketGitLink, TicketTzLink, TzItem, User
from src.services import (
    cycle_service,
    docs_service,
    meeting_service,
    roadmap_service,
    team_query_service,
    telegram_query_service,
    ticket_service,
)
from src.services.telegram_service import QueryIntent

from .telegram_helpers import FakeBotApi, private_text
from .telegram_query_helpers import (
    NOW,
    TEAM_CHAT,
    ask,
    bind_team_chat,
    fresh_process_state,
    link,
    tick,
)
from .test_reports import _travel

AT = "\N{FULLWIDTH COMMERCIAL AT}"
SLASH = "\N{FULLWIDTH SOLIDUS}"
TIMES = "\N{MULTIPLICATION SIGN}"
LAST_WEEK = datetime(2026, 11, 5, 9, tzinfo=UTC)  # Thursday of 2026-W45
USAGE = "Usage: /t UL-123 (up to 3 tickets, e.g. /t UL-12 UL-15)"


def _key(ticket_id: int) -> str:
    return f"UL-{ticket_id}"


def _link(ticket_id: int) -> str:
    return f"{settings.PUBLIC_UI_URL.rstrip('/')}/tickets/{_key(ticket_id)}"


async def _ticket(
    actor: User,
    title: str,
    *,
    at: datetime = NOW,
    status: str = "TODO",
    assignees: tuple[User, ...] = (),
    labels: list[str] | None = None,
    depends_on: list[int] | None = None,
    phase_id: int | None = None,
) -> int:
    with _travel(at):
        async with SessionLocal() as db:
            t = await ticket_service.create_ticket(
                db,
                actor=actor,
                title=title,
                body_md="the body is never shown",
                area="BACKEND",
                status=status,
                priority="MEDIUM",
                type="TASK",
                assignees=[u.id for u in assignees],
                labels=labels or [],
                due_date=None,
                phase_id=phase_id,
                depends_on=depends_on,
            )
            await db.commit()
            return t.id


async def _set_status(actor: User, ticket_id: int, status: str, *, at: datetime = NOW) -> None:
    with _travel(at):
        async with SessionLocal() as db:
            t = await db.get(Ticket, ticket_id)
            await ticket_service.update_ticket(db, actor=actor, ticket=t, patch={"status": status})
            await db.commit()


async def _phase(actor: User) -> int:
    async with SessionLocal() as db:
        phase = await roadmap_service.create_phase(
            db, actor=actor, data={"num": "9", "title": "Bot — queries, cards", "area": "BACKEND"}
        )
        await db.commit()
        return phase.id


async def _pr(ticket_id: int, **fields: Any) -> None:
    values: dict[str, Any] = {
        "ticket_id": ticket_id,
        "repo_full_name": "ulbi/tracker",
        "kind": "pr",
        "pr_number": 7,
        "ref": "feat/pr-7",
        "title": "PR 7",
        "url": "https://github.com/ulbi/tracker/pull/7",
        "state": "open",
        "draft": False,
        "base_ref": "main",
        "default_branch": "main",
        "drives": True,
        "review_state": "review_required",
        "ci_state": "success",
        "gh_updated_at": NOW,
        **fields,
    }
    async with SessionLocal() as db:
        db.add(TicketGitLink(**values))
        await db.commit()


async def _ask(*args: str) -> str | None:
    return await _query("t", *args)


async def _query(command: str, *args: str, at: datetime = NOW) -> str | None:
    """The answer to `/<command> <args>` asked in the team chat at `at`, as the worker's answers'
    session computes it."""
    intent = QueryIntent(
        chat_id=TEAM_CHAT,
        thread_id=None,
        reply_to=1,
        scope="team",
        asker=4242,
        user_id=None,
        command=command,
        args=tuple(args),
        raw=" ".join(args),
    )
    with _travel(at):
        async with SessionLocal() as db:
            await cycle_service.ensure_current(db, at)  # as the worker's answers' session
            batch = await telegram_query_service.open_batch(db, now=at)
            text = await telegram_query_service.answer(db, intent, batch=batch)
            await db.commit()
            return text


async def _stuck_days(key: str) -> int:
    with _travel(NOW):
        async with SessionLocal() as db:
            status = await team_query_service.team_status(db, now=NOW)
            await db.commit()
    (row,) = [r for r in status.stuck if r.key == key]
    return row.stuck_days


async def test_a_card_with_every_line(client: AsyncClient, lead: User, member: User, login):
    phase_id = await _phase(lead)
    review = await _ticket(lead, "Review me", at=LAST_WEEK, status="IN_REVIEW")
    todo = await _ticket(lead, "Do me first", at=LAST_WEEK)
    card = await _ticket(
        lead,
        "Bot   card\nfor tickets",
        at=LAST_WEEK,
        status="IN_PROGRESS",  # joins 2026-W45 and is carried into 2026-W46 at NOW
        assignees=(member, lead),
        labels=["spec:bot", "size:m"],
        depends_on=[review, todo],
        phase_id=phase_id,
    )
    await _ticket(lead, "Waits for the card", at=LAST_WEEK, depends_on=[card])
    done = await _ticket(lead, "Also waited", at=LAST_WEEK, depends_on=[card])
    await _set_status(lead, done, "DONE", at=LAST_WEEK)
    await _pr(card)
    with _travel(NOW):
        auth = await login(client, member.username)
        r = await client.put(
            "/api/v1/daily/me", json={"blocker": f"{_key(card)} waits on review"}, headers=auth
        )
        assert r.status_code == 200, r.text

    text = await _ask(_key(card))

    days = await _stuck_days(_key(card))
    assert days >= 3
    assert text is not None
    assert text.split("\n") == [
        f"{_key(card)} · Bot card for tickets",
        "IN_PROGRESS · BACKEND · size M",
        "Assignees: Lead, Member",
        f"Phase 9 · Week 2026-W46 (carried {TIMES}1)",
        f"✗ Waiting for {_key(review)} (IN_REVIEW), {_key(todo)} (TODO)",
        "Blocks 1 open ticket",
        "PR: open · review needed · CI passing",
        f"⚠ Stuck {days} days · named in a daily blocker",
        _link(card),
    ]
    assert "the body is never shown" not in text


async def test_a_ready_ticket_and_a_closed_one(lead: User):
    ready = await _ticket(lead, "Nothing needed")
    needed = await _ticket(lead, "Needed")
    await _set_status(lead, needed, "DONE")
    closed = await _ticket(lead, "Closed with an open need", depends_on=[ready])
    await _set_status(lead, closed, "WONTFIX")

    text = await _ask(_key(ready), _key(closed))

    assert text is not None
    first, second = text.split("\n\n")
    assert first.split("\n") == [
        f"{_key(ready)} · Nothing needed",
        "TODO · BACKEND",
        "Unassigned",
        "✓ Ready",
        _link(ready),
    ]
    assert second.split("\n") == [
        f"{_key(closed)} · Closed with an open need",
        "WONTFIX · BACKEND",
        "Unassigned",
        _link(closed),
    ]


async def test_up_to_three_tickets_with_not_found_and_the_note(lead: User):
    a = await _ticket(lead, "First")
    b = await _ticket(lead, "Second")
    c = await _ticket(lead, "Fourth, left out")

    text = await _ask(_key(a), "UL-999", _key(b), _key(c))

    assert text is not None
    blocks = text.split("\n\n")
    assert [blk.split("\n")[0] for blk in blocks[:2]] == [
        f"{_key(a)} · First",
        f"{_key(b)} · Second",
    ]
    assert blocks[2] == "UL-999: not found\nUp to 3 tickets at a time."
    assert "Fourth" not in text


async def test_every_spelling_of_a_key_works(lead: User):
    a = await _ticket(lead, "Spelled")
    for ref in (str(a), f"#{a}", f"ul-{a}", f"UL-{a}"):
        text = await _ask(ref)
        assert text is not None and text.startswith(f"{_key(a)} · Spelled"), ref


async def test_only_missing_tickets_answer_not_found_lines(lead: User):
    assert await _ask("UL-999") == "UL-999: not found"


async def test_a_malformed_ref_or_none_answers_the_usage_line(lead: User):
    a = await _ticket(lead, "Real")
    assert await _ask("abc") == USAGE
    assert await _ask(_key(a), "abc") == USAGE
    assert await _ask() == USAGE
    assert await _ask("UL-0") == USAGE


async def test_people_written_text_never_pings(lead: User, mk_user):
    boss = await mk_user("boss", "@boss /stop")
    a = await _ticket(lead, "ping @ivan", assignees=(boss,))

    text = await _ask(_key(a))

    assert text is not None
    assert text.startswith(f"{_key(a)} · ping {AT}ivan\n")
    assert f"Assignees: {AT}boss \N{FULLWIDTH SOLIDUS}stop" in text
    assert "@" not in text


# ── Team answers (BOTQ-04) ───────────────────────────────────────────────────

BASE = settings.PUBLIC_UI_URL.rstrip("/")
WEEK = "2026-W46"  # the week of NOW


async def _plan(lead: User, *ticket_ids: int) -> None:
    """The lead plans the tickets into the current week."""
    with _travel(NOW):
        async with SessionLocal() as db:
            await cycle_service.plan_cycle(
                db,
                actor=lead,
                cycle_ref="current",
                add=[_key(t) for t in ticket_ids],
                remove=None,
                apply=True,
                now=NOW,
            )
            await db.commit()


async def test_tracer_who_answers_from_team_status(
    client: AsyncClient, lead: User, mk_user, login, tmp_path, monkeypatch
):
    fresh_process_state(monkeypatch, tmp_path)
    alice = await mk_user("alice", "Alice")
    await mk_user("bob", "Bob")
    with _travel(NOW):
        auth = await login(client, lead.username)
        ids = []
        for title, status, who in (
            ("Login form", "IN_PROGRESS", [alice.id]),
            ("Signup page", "IN_PROGRESS", [alice.id]),
            ("Docs pass", "TODO", []),
        ):
            r = await client.post(
                "/api/v1/tickets",
                json={"title": title, "area": "BACKEND", "status": status, "assignees": who},
                headers=auth,
            )
            assert r.status_code == 201, r.text
            ids.append(r.json()["id"])
        r = await client.post(
            "/api/v1/cycles/current/plan",
            json={"add": [_key(i) for i in ids], "apply": True},
            headers=auth,
        )
        assert r.status_code == 200, r.text
        r = await client.patch(
            f"/api/v1/tickets/{_key(ids[1])}", json={"status": "IN_REVIEW"}, headers=auth
        )
        assert r.status_code == 200, r.text
    one, two, three = (_key(i) for i in ids)
    await bind_team_chat()
    api = FakeBotApi()
    api.updates = [ask(51, "/who@ulbi_test_bot", from_id=4242)]

    result = await tick(api)

    assert result.ok is True
    (body,) = api.sent_to(TEAM_CHAT)
    lines = body["text"].split("\n")
    assert lines[0] == f"Who's on what · Week {WEEK}"
    assert f"Alice: {one} Login form (IN_PROGRESS); in review {two} Signup page" in lines
    assert f"Bob: free · next {three} Docs pass" in lines
    # The Team page's order: people by name.
    names = [line.split(":")[0] for line in lines[1:-1]]
    assert names == ["Alice", "Bob", "Lead"]
    assert lines[-1] == f"{BASE}/team"
    assert body["reply_parameters"]["message_id"] == 51


async def test_who_shows_no_wip_number_and_neutralises_names(lead: User, mk_user):
    boss = await mk_user("boss", "Ivan @boss")
    busy = await _ticket(lead, "Busy /stop work", status="IN_PROGRESS", assignees=(boss,))
    blocked = await _ticket(lead, "Held", status="IN_PROGRESS", assignees=(boss,))
    await _set_status(lead, blocked, "BLOCKED")
    await _plan(lead, busy, blocked)

    text = await _query("who")

    assert text is not None
    row = next(line for line in text.split("\n") if line.startswith("Ivan"))
    assert row == (
        f"Ivan {AT}boss: {_key(busy)} Busy \N{FULLWIDTH SOLIDUS}stop work (IN_PROGRESS); "
        f"blocked {_key(blocked)} Held"
    )
    # Digits only inside ticket keys: no WIP count, limit or score next to anyone.
    for line in text.split("\n")[1:-1]:
        stripped = line
        for key in (_key(busy), _key(blocked)):
            stripped = stripped.replace(key, "")
        assert not any(ch.isdigit() for ch in stripped), line
    assert "@" not in text
    assert "WIP" not in text and "limit" not in text


async def _daily(client: AsyncClient, login, user: User, **sections: str) -> None:
    with _travel(NOW):
        auth = await login(client, user.username)
        r = await client.put("/api/v1/daily/me", json=sections, headers=auth)
        assert r.status_code == 200, r.text


FOUR_DAYS_AGO = datetime(2026, 11, 7, 9, tzinfo=UTC)


async def test_stuck_lists_age_and_daily_blocker_rows(
    client: AsyncClient, lead: User, mk_user, login
):
    alice = await mk_user("alice", "Alice")
    bob = await mk_user("bob", "Bob")
    aged = await _ticket(
        lead, "Old @ops work", at=FOUR_DAYS_AGO, status="IN_PROGRESS", assignees=(alice,)
    )
    named = await _ticket(lead, "Flaky deploy")
    await _daily(client, login, bob, blocker=f"{_key(named)} keeps failing")

    text = await _query("stuck")

    assert text is not None
    assert text.split("\n") == [
        "Stuck tickets",
        f"{_key(aged)} Old {AT}ops work · IN_PROGRESS · stuck 4 days · Alice",
        f"{_key(named)} Flaky deploy · TODO · daily blocker (Bob, 2026-11-11) · Unassigned",
        f"{BASE}/team",
    ]


async def test_stuck_empty_is_one_sentence_and_the_link(lead: User):
    await _ticket(lead, "Fresh", status="IN_PROGRESS", assignees=(lead,))
    assert await _query("stuck") == f"Nothing is stuck.\n{BASE}/team"


async def _gh_pr(ticket_id: int, number: int, **fields: Any) -> None:
    await _pr(
        ticket_id,
        pr_number=number,
        ref=f"feat/pr-{number}",
        url=f"https://github.com/ulbi/tracker/pull/{number}",
        **fields,
    )


async def test_review_shows_the_queue_and_the_waiting_prs(lead: User, mk_user):
    alice = await mk_user("alice", "Alice")
    async with SessionLocal() as db:
        (await db.get(User, alice.id)).github_login = "alice-gh"
        await db.commit()
    tickets = [await _ticket(lead, f"Review {i}", status="IN_REVIEW") for i in range(5)]
    await _gh_pr(
        tickets[0], 701, title="Fix @ops /deploy", author_login="alice-gh", ci_state="failure"
    )
    await _gh_pr(tickets[1], 702, title=None, author_login="ghost-dev", ci_state="success")

    text = await _query("review")

    assert text is not None
    assert text.split("\n") == [
        "Review queue: 5 of 5 · full",
        f"{_key(tickets[0])} · Fix {AT}ops {SLASH}deploy · Alice · review needed · CI failing",
        f"{_key(tickets[1])} · (no title) · ghost-dev · review needed · CI passing",
        f"{BASE}/team",
    ]
    for hidden in ("701", "702", "ulbi/tracker", "github.com", "#"):
        assert hidden not in text


async def test_review_over_the_limit_and_no_prs(lead: User):
    for i in range(6):
        await _ticket(lead, f"Review {i}", status="IN_REVIEW")
    assert await _query("review") == (
        f"Review queue: 6 of 5 · over the limit\nNo PRs waiting for review.\n{BASE}/team"
    )


async def test_daily_shows_counts_missing_names_and_cut_blockers_only(
    client: AsyncClient, mk_user, login
):
    alice = await mk_user("alice", "Alice")
    bob = await mk_user("bob", "Bob")
    await mk_user("carol", "Carol")
    with _travel(NOW):
        auth = await login(client, alice.username)
        r = await client.post(
            "/api/v1/tickets", json={"title": "Deploy access", "area": "INFRA"}, headers=auth
        )
        assert r.status_code == 201, r.text
    key = _key(r.json()["id"])
    blocker = f"waiting on @devops for {key} deploy access, see /stop " + "and more words " * 20
    assert len(blocker) >= 300
    await _daily(
        client, login, alice, progress="SECRET-PROGRESS", blocker=blocker, help="SECRET-HELP"
    )
    await _daily(client, login, bob, progress="BOB-PROGRESS", help="BOB-HELP")

    text = await _query("daily")

    assert text is not None
    lines = text.split("\n")
    assert lines[:3] == ["Daily · 2026-11-11 · posted 2 of 3", "Not posted yet: Carol", "Blockers:"]
    (row,) = [line for line in lines if line.startswith("Alice: ")]
    cut = row.removeprefix("Alice: ")
    assert cut.startswith(f"waiting on {AT}devops for {key} deploy access, see {SLASH}stop ")
    assert len(cut) <= 120 and cut.endswith("…")
    assert not any(line.startswith("Bob") for line in lines)
    assert lines[-1] == f"{BASE}/daily"
    assert len(lines) == 5
    for secret in ("SECRET-PROGRESS", "SECRET-HELP", "BOB-PROGRESS", "BOB-HELP"):
        assert secret not in text


async def test_daily_without_blockers_has_no_blockers_heading(client: AsyncClient, mk_user, login):
    alice = await mk_user("alice", "Alice")
    await _daily(client, login, alice, progress="did things")
    assert await _query("daily") == f"Daily · 2026-11-11 · posted 1 of 1\n{BASE}/daily"


async def test_week_groups_the_open_tickets_by_status(lead: User, mk_user):
    alice = await mk_user("alice", "alice")
    bob = await mk_user("bob", "Bob")
    spec = [
        ("Build", "IN_PROGRESS", (alice,)),
        ("Pair @ops", "IN_PROGRESS", (bob, alice)),
        ("Solo", "IN_PROGRESS", ()),
        ("Look", "IN_REVIEW", ()),
        ("Held", "BLOCKED", ()),
        ("Next", "TODO", ()),
        ("Later", "TODO", ()),
        ("Shipped", "DONE", ()),
        ("Also shipped", "DONE", ()),
        ("Dropped", "WONTFIX", ()),
    ]
    ids = []
    for title, status, who in spec:
        # IN_PROGRESS puts the ticket into the active week (auto-add); then its real status.
        ticket_id = await _ticket(lead, title, status="IN_PROGRESS", assignees=who)
        if status != "IN_PROGRESS":
            await _set_status(lead, ticket_id, status)
        ids.append(ticket_id)
    k = [_key(i) for i in ids]

    text = await _query("week")

    assert text is not None
    assert text.split("\n") == [
        f"Week {WEEK} · 2 of 9 done",
        "IN_PROGRESS",
        f"{k[0]} Build · alice",
        f"{k[1]} Pair {AT}ops · alice, Bob",
        f"{k[2]} Solo · Unassigned",
        "IN_REVIEW",
        f"{k[3]} Look · Unassigned",
        "BLOCKED",
        f"{k[4]} Held · Unassigned",
        "TODO",
        f"{k[5]} Next · Unassigned",
        f"{k[6]} Later · Unassigned",
        f"{BASE}/cycles",
    ]


async def test_week_lists_backlog_and_idea_tickets_of_the_week(lead: User):
    """Review WR-03: a planned ticket in BACKLOG or IDEA is listed after TODO, so the week never
    says "No open tickets" while its header counts open ones."""
    later = await _ticket(lead, "Later", status="IN_PROGRESS")
    await _set_status(lead, later, "BACKLOG")
    maybe = await _ticket(lead, "Maybe", status="IN_PROGRESS")
    await _set_status(lead, maybe, "IDEA")

    text = await _query("week")

    assert text is not None
    assert text.split("\n") == [
        f"Week {WEEK} · 0 of 2 done",
        "BACKLOG",
        f"{_key(later)} Later · Unassigned",
        "IDEA",
        f"{_key(maybe)} Maybe · Unassigned",
        f"{BASE}/cycles",
    ]


async def test_week_caps_at_fifteen_rows(lead: User):
    for i in range(20):
        await _ticket(lead, f"Work {i}", status="IN_PROGRESS")

    text = await _query("week")

    assert text is not None
    lines = text.split("\n")
    assert len([line for line in lines if line.startswith("UL-")]) == 15
    assert lines[-1] == f"…and 5 more → {BASE}/cycles"


async def test_free_lists_unassigned_tickets_ready_first(lead: User):
    need_a = await _ticket(lead, "Need A")
    need_b = await _ticket(lead, "Need B")
    waits = await _ticket(lead, "Waits /here", depends_on=[need_a, need_b])
    ready = await _ticket(lead, "Ready one", labels=["size:m"])
    taken = await _ticket(lead, "Taken", assignees=(lead,))
    shipped = await _ticket(lead, "Shipped")
    await _plan(lead, waits, ready, taken, shipped)
    await _set_status(lead, shipped, "DONE")

    text = await _query("free")

    assert text is not None
    assert text.split("\n") == [
        f"Unassigned tickets · Week {WEEK}",
        f"{_key(ready)} Ready one · size M · ✓ ready",
        f"{_key(waits)} Waits {SLASH}here · ✗ waits for {_key(need_a)}, {_key(need_b)}",
        f"{BASE}/cycles",
    ]


async def test_free_empty(lead: User):
    taken = await _ticket(lead, "Taken", status="IN_PROGRESS", assignees=(lead,))
    await _plan(lead, taken)
    assert await _query("free") == f"No unassigned tickets this week.\n{BASE}/cycles"


async def test_blocked_lists_blocked_then_waiting_tickets_once(lead: User, mk_user):
    alice = await mk_user("alice", "Alice")
    need_a = await _ticket(lead, "Need A")
    need_b = await _ticket(lead, "Need B")
    held = await _ticket(lead, "Held", assignees=(alice,), depends_on=[need_a])
    stopped = await _ticket(lead, "Stopped")
    waiting = await _ticket(lead, "Next", depends_on=[need_b])
    free = await _ticket(lead, "Ready")
    closed = await _ticket(lead, "Closed", depends_on=[need_b])
    await _plan(lead, held, stopped, waiting, free, closed)
    await _set_status(lead, held, "BLOCKED")
    await _set_status(lead, stopped, "BLOCKED")
    await _set_status(lead, closed, "WONTFIX")

    text = await _query("blocked")

    assert text is not None
    assert text.split("\n") == [
        f"Blocked and waiting · Week {WEEK}",
        "Blocked",
        f"{_key(held)} Held · Alice · waits for {_key(need_a)}",
        f"{_key(stopped)} Stopped · Unassigned",
        "Waiting on other tickets",
        f"{_key(waiting)} Next · TODO · waits for {_key(need_b)}",
        f"{BASE}/cycles",
    ]


async def test_blocked_empty(lead: User):
    ready = await _ticket(lead, "Ready")
    await _plan(lead, ready)
    assert await _query("blocked") == f"Nothing is blocked this week.\n{BASE}/cycles"


def test_all_seven_team_commands_are_registered():
    for command in ("who", "stuck", "review", "daily", "week", "free", "blocked"):
        assert command in telegram_query_service.HANDLERS


# ── Meetings (D-11, D-23) ────────────────────────────────────────────────────

CALL = "https://meet.example.com/thursday-sync"
MEETING = {
    "title": "Thursday sync",
    "kind": "sync",
    "tz": "Europe/Moscow",
    "start_local": "2026-11-05T20:00",
    "duration_min": 60,
    "recurrence": "weekly",
    "audience": "team",
    "call_url": CALL,
}


async def _meeting(lead: User, **fields: Any) -> int:
    with _travel(NOW):
        async with SessionLocal() as db:
            actor = await db.get(User, lead.id)
            meeting = await meeting_service.create_meeting(
                db, actor=actor, data=dict(MEETING, **fields), now=NOW
            )
            await db.commit()
            return meeting.id


async def _one_on_one(lead: User, bob: User) -> int:
    return await _meeting(
        lead,
        title="1:1 Bob",
        kind="one_on_one",
        audience="selected",
        attendee_ids=[lead.id, bob.id],
    )


async def _private(command: str, user: User, *args: str, at: datetime = NOW) -> str | None:
    """The answer to `/<command>` asked in `user`'s linked private chat."""
    intent = QueryIntent(
        chat_id=5000 + user.id,
        thread_id=None,
        reply_to=1,
        scope="private",
        asker=5000 + user.id,
        user_id=user.id,
        command=command,
        args=tuple(args),
        raw=" ".join(args),
    )
    with _travel(at):
        async with SessionLocal() as db:
            await cycle_service.ensure_current(db, at)
            batch = await telegram_query_service.open_batch(db, now=at)
            text = await telegram_query_service.answer(db, intent, batch=batch)
            await db.commit()
            return text


async def test_tracer_meetings_in_the_team_chat_lists_team_meetings_only(
    lead: User, mk_user, tmp_path, monkeypatch
):
    fresh_process_state(monkeypatch, tmp_path)
    bob = await mk_user("bob", "Bob")
    await link(bob, 4343)
    await _one_on_one(lead, bob)
    await _meeting(lead)
    await bind_team_chat()
    api = FakeBotApi()
    # bob attends the 1:1, and still the group never sees it.
    api.updates = [ask(61, "/meetings@ulbi_test_bot", from_id=4343)]

    result = await tick(api)

    assert result.ok is True
    (body,) = api.sent_to(TEAM_CHAT)
    assert body["text"].split("\n") == [
        "Team meetings · next 7 days",
        "Thu 12 Nov 20:00 MSK · Thursday sync",
        f"{BASE}/meetings",
    ]
    assert "1:1" not in body["text"]
    assert "meet.example.com" not in body["text"]
    assert body["reply_parameters"]["message_id"] == 61


async def test_team_upcoming_skips_cancelled_series_and_skipped_occurrences(lead: User):
    weekly = await _meeting(lead)
    retro = await _meeting(lead, title="Retro", kind="retro", start_local="2026-11-13T10:00")
    with _travel(NOW):
        async with SessionLocal() as db:
            actor = await db.get(User, lead.id)
            await meeting_service.set_exception(
                db, actor=actor, meeting_id=weekly, date_raw="2026-11-12", action="skip", now=NOW
            )
            await meeting_service.cancel_meeting(db, actor=actor, meeting_id=retro, now=NOW)
            await db.commit()
    assert await _query("meetings") == f"No meetings in the next 7 days.\n{BASE}/meetings"


async def test_team_upcoming_keeps_the_first_ten_by_start(lead: User):
    for hour in range(21, 9, -1):  # twelve one-off calls on Thursday, created latest first
        await _meeting(
            lead, title=f"Call {hour}", recurrence="once", start_local=f"2026-11-12T{hour}:00"
        )
    async with SessionLocal() as db:
        rows = await meeting_service.team_upcoming(db, now=NOW)
    assert [r.title for r in rows] == [f"Call {h}" for h in range(10, 20)]

    text = await _query("meetings")

    assert text is not None
    lines = text.split("\n")
    assert lines[1] == "Thu 12 Nov 10:00 MSK · Call 10"
    assert lines[10] == "Thu 12 Nov 19:00 MSK · Call 19"
    # D-08, review WR-04: the two left out are counted, with the link.
    assert len(lines) == 12 and lines[-1] == f"…and 2 more → {BASE}/meetings"


async def test_private_meetings_say_how_many_more_there_are(lead: User, mk_user):
    """D-08, review WR-04: the private list is capped by the renderer too, never before it."""
    bob = await mk_user("bob", "Bob")
    for hour in range(10, 22):  # twelve one-off team calls on Thursday
        await _meeting(
            lead, title=f"Call {hour}", recurrence="once", start_local=f"2026-11-12T{hour}:00"
        )

    text = await _private("meetings", bob)

    assert text is not None
    lines = text.split("\n")
    assert lines[0] == "Your meetings · next 7 days"
    assert lines[1] == "Thu 12 Nov 10:00 · Call 10"
    assert len(lines) == 12 and lines[-1] == f"…and 2 more → {BASE}/meetings"


async def test_a_meeting_title_never_pings(lead: User):
    await _meeting(lead, title="standup @team /stop")
    text = await _query("meetings")
    assert text is not None
    assert f"Thu 12 Nov 20:00 MSK · standup {AT}team {SLASH}stop" in text
    assert "@" not in text


async def test_private_meetings_follow_the_askers_own_visibility_and_zone(lead: User, mk_user):
    alice = await mk_user("alice", "Alice")
    bob = await mk_user("bob", "Bob")
    await _one_on_one(lead, bob)
    await _meeting(lead)
    async with SessionLocal() as db:
        (await db.get(User, alice.id)).timezone = "Europe/Berlin"
        await db.commit()

    bob_text = await _private("meetings", bob)
    alice_text = await _private("meetings", alice)

    assert bob_text is not None and alice_text is not None
    assert bob_text.split("\n") == [
        "Your meetings · next 7 days",
        "Thu 12 Nov 20:00 · 1:1 Bob",
        "Thu 12 Nov 20:00 · Thursday sync",
        f"{BASE}/meetings",
    ]
    assert alice_text.split("\n") == [
        "Your meetings · next 7 days",
        "Thu 12 Nov 18:00 (your time) · 20:00 MSK · Thursday sync",
        f"{BASE}/meetings",
    ]
    for text in (bob_text, alice_text):
        assert "meet.example.com" not in text


# ── /me (D-11) ───────────────────────────────────────────────────────────────

LINK_TO_USE_ME = "Link Telegram in Settings to use /me."


async def _me(user: User | None, *, scope: str) -> str | None:
    """`/me` from `user` (None: an unlinked sender) in the team chat or their private chat."""
    tg_id = 5000 + user.id if user is not None else 4242
    intent = QueryIntent(
        chat_id=TEAM_CHAT if scope == "team" else tg_id,
        thread_id=None,
        reply_to=1,
        scope=scope,
        asker=tg_id,
        user_id=user.id if user is not None else None,
        command="me",
        args=(),
        raw="",
    )
    with _travel(NOW):
        async with SessionLocal() as db:
            await cycle_service.ensure_current(db, NOW)
            batch = await telegram_query_service.open_batch(db, now=NOW)
            text = await telegram_query_service.answer(db, intent, batch=batch)
            await db.commit()
            return text


async def _set_github(user: User, login_: str, gid: int) -> None:
    async with SessionLocal() as db:
        row = await db.get(User, user.id)
        row.github_login = login_
        row.github_user_id = gid
        await db.commit()


async def _my_world(client: AsyncClient, lead: User, mk_user, login) -> dict[str, Any]:
    """alice's week (one IN_PROGRESS, one TODO), a PR of bob's asking her review, one unread
    mention of her in a comment and her report draft opened."""
    alice = await mk_user("alice", "Alice")
    bob = await mk_user("bob", "Bob")
    await _set_github(alice, "alice-gh", 101)
    await _set_github(bob, "bob-gh", 202)
    doing = await _ticket(lead, "Login @form", status="IN_PROGRESS", assignees=(alice,))
    todo = await _ticket(lead, "Signup page", assignees=(alice,))
    await _plan(lead, todo)
    reviewed = await _ticket(lead, "Review target", status="IN_REVIEW", assignees=(bob,))
    await _gh_pr(
        reviewed,
        801,
        title="Fix /deploy for @ops",
        author_login="bob-gh",
        author_github_id=202,
        requested_reviewers_json=[
            {"login": "alice-gh", "id": 101, "requested_at": "2026-11-10T10:00:00+00:00"}
        ],
    )
    mentioned = await _ticket(lead, "Mention target")
    with _travel(NOW):
        auth = await login(client, lead.username)
        r = await client.post(
            f"/api/v1/tickets/{_key(mentioned)}/comments",
            json={"body_md": "@alice SECRET-EXCERPT please look"},
            headers=auth,
        )
        assert r.status_code == 201, r.text
        alice_auth = await login(client, alice.username)
        r = await client.get("/api/v1/reports/me?cycle=current", headers=alice_auth)
        assert r.status_code == 200, r.text
    return {
        "alice": alice,
        "doing": doing,
        "todo": todo,
        "reviewed": reviewed,
        "mentioned": mentioned,
    }


async def test_me_from_an_unlinked_sender_in_the_team_chat(lead: User):
    assert await _me(None, scope="team") == LINK_TO_USE_ME


async def test_me_in_the_team_chat_leaves_mentions_and_the_report_out(
    client: AsyncClient, lead: User, mk_user, login
):
    w = await _my_world(client, lead, mk_user, login)

    text = await _me(w["alice"], scope="team")

    assert text is not None
    assert text.split("\n") == [
        f"Alice · Week {WEEK}",
        "IN_PROGRESS",
        f"{_key(w['doing'])} Login {AT}form",
        "TODO",
        f"{_key(w['todo'])} Signup page",
        "Reviews waiting for you:",
        f"{_key(w['reviewed'])} · Fix {SLASH}deploy for {AT}ops · Bob",
        f"{BASE}/",
    ]
    assert _key(w["mentioned"]) not in text
    assert "report" not in text.lower()
    assert "801" not in text and "github.com" not in text


async def test_me_in_private_adds_mentions_and_the_report_status(
    client: AsyncClient, lead: User, mk_user, login
):
    w = await _my_world(client, lead, mk_user, login)

    text = await _me(w["alice"], scope="private")

    assert text is not None
    lines = text.split("\n")
    assert lines[:2] == [f"Alice · Week {WEEK}", "Friday report: draft"]
    assert lines[-3:] == ["Mentions:", f"{_key(w['mentioned'])} Mention target", f"{BASE}/"]
    assert f"{_key(w['reviewed'])} · Fix {SLASH}deploy for {AT}ops · Bob" in lines
    assert "SECRET-EXCERPT" not in text


async def test_me_with_nothing_this_week(lead: User, mk_user):
    alice = await mk_user("alice", "Alice")
    assert await _me(alice, scope="team") == (
        f"Alice · Week {WEEK}\nNothing assigned to you this week.\n{BASE}/"
    )
    assert await _me(alice, scope="private") == (
        f"Alice · Week {WEEK}\nFriday report: not started\n"
        f"Nothing assigned to you this week.\n{BASE}/"
    )


async def test_me_in_a_linked_private_chat_through_the_tick(
    lead: User, mk_user, tmp_path, monkeypatch
):
    fresh_process_state(monkeypatch, tmp_path)
    alice = await mk_user("alice", "Alice")
    await link(alice, 7070)
    doing = await _ticket(lead, "Login form", status="IN_PROGRESS", assignees=(alice,))
    api = FakeBotApi()
    api.updates = [private_text(71, 7070, "/me")]

    assert (await tick(api)).ok is True

    (body,) = api.sent_to(7070)
    assert body["text"].split("\n") == [
        f"Alice · Week {WEEK}",
        "Friday report: not started",
        "IN_PROGRESS",
        f"{_key(doing)} Login form",
        f"{BASE}/",
    ]
    assert body["reply_parameters"]["message_id"] == 71


# ── /phase, /roadmap, /tz, /find (D-11, D-21) ────────────────────────────────

USAGE_PHASE = "Usage: /phase 9"
USAGE_FIND = "Usage: /find text (2 to 100 characters)"
TZ = "\N{CYRILLIC CAPITAL LETTER TE}\N{CYRILLIC CAPITAL LETTER ZE}"


async def _phases(lead: User, *specs: dict[str, Any]) -> dict[str, int]:
    out: dict[str, int] = {}
    async with SessionLocal() as db:
        for spec in specs:
            phase = await roadmap_service.create_phase(
                db, actor=lead, data={"area": "BACKEND", **spec}
            )
            out[phase.num] = phase.id
        await db.commit()
    return out


async def test_phase_answers_progress_readiness_and_links(lead: User):
    ids = await _phases(
        lead,
        {"num": "8", "title": "Base — a, b"},
        {
            "num": "9",
            "title": "Bot — queries, @cards",
            "status": "IN_PROGRESS",
            "depends_on": ["8"],
        },
        {"num": "10", "title": "Next — a, b", "depends_on": ["9"]},
        {"num": "11", "title": "Later — a, b", "depends_on": ["9"]},
    )
    outside = await _ticket(lead, "Outside need")
    nine = ids["9"]
    for i in range(3):
        await _ticket(lead, f"Ready {i}", phase_id=nine)
    for i in range(2):
        await _ticket(lead, f"Blocked {i}", phase_id=nine, depends_on=[outside])
    for i in range(2):
        await _set_status(lead, await _ticket(lead, f"Done {i}", phase_id=nine), "DONE")
    await _set_status(lead, await _ticket(lead, "Dropped", phase_id=nine), "WONTFIX")

    assert (await _query("phase", "9")).split("\n") == [
        f"Phase 9 · Bot — queries, {AT}cards",
        "IN_PROGRESS · 2 of 7 tickets done",
        "Ready to start: 3 · Blocked: 2",
        "Depends on: 8 · Blocks: 10, 11",
        f"{BASE}/roadmap/9",
    ]


async def test_phase_usage_and_not_found(lead: User):
    await _phases(lead, {"num": "9", "title": "Bot — a, b"})
    for args in (("abc",), ("999",), (), ("9", "10"), ("@ops",)):
        text = await _query("phase", *args)
        assert text == USAGE_PHASE, args
    assert await _query("phase", "99") == "Phase 99: not found"


async def test_roadmap_lists_open_numbered_phases_capped(lead: User):
    await _phases(
        lead,
        *({"num": str(i), "title": f"Theme {i} — a, b"} for i in range(1, 21)),
        {"num": "21", "title": "Shipped — a, b", "status": "DONE"},
        {"num": "999.1", "title": "Someday maybe"},
        {"num": "999.2", "title": "Another idea"},
    )

    text = await _query("roadmap")

    assert text is not None
    lines = text.split("\n")
    assert lines[0] == "Roadmap · 20 open phases"
    assert lines[1] == "Phase 1 · Theme 1 — a, b · TODO · 0 of 0 done"
    assert len([line for line in lines if line.startswith("Phase ")]) == 15
    assert lines[-1] == f"…and 5 more → {BASE}/roadmap"
    assert "Someday" not in text and "Shipped" not in text


async def test_tz_answers_covered_planned_and_uncovered(lead: User):
    async with SessionLocal() as db:
        for code, status, optional in (
            ("TZ-CHAT-01", "DONE", False),
            ("TZ-CHAT-02", "NOT_STARTED", False),
            ("TZ-CHAT-03", "NOT_STARTED", False),
            ("TZ-VOICE-01", "NOT_STARTED", True),
        ):
            db.add(
                TzItem(
                    code=code,
                    section=code.split("-")[1],
                    text=f"Item {code}",
                    optional=optional,
                    spec_line=None,
                    status=status,
                )
            )
        await db.commit()
    for code in ("TZ-CHAT-01", "TZ-CHAT-02"):
        ticket_id = await _ticket(lead, f"Implements {code}")
        async with SessionLocal() as db:
            item = (await db.execute(select(TzItem).where(TzItem.code == code))).scalar_one()
            db.add(TicketTzLink(ticket_id=ticket_id, tz_item_id=item.id))
            await db.commit()

    assert await _query("tz") == (
        f"{TZ} coverage (required items): Covered 33% · Planned 66% · "
        f"1 item without a ticket\n{BASE}/tz"
    )


async def test_find_lists_ten_tickets_with_their_links(lead: User):
    for i in range(12):
        await _ticket(lead, f"Payment flow {i}")

    text = await _query("find", "payment")

    assert text is not None
    lines = text.split("\n")
    assert len(lines) == 11
    assert lines[-1] == "More matches: narrow the search."
    for line in lines[:-1]:
        key = line.split(" · ")[0]
        assert line.startswith(f"{key} · TODO · Payment flow ")
        assert line.endswith(f" → {BASE}/tickets/{key}")


async def test_find_puts_an_exact_ref_first(lead: User):
    target = await _ticket(lead, "Second ticket")
    for i in range(3):
        await _ticket(lead, f"See {_key(target)} first, take {i}")

    text = await _query("find", _key(target))

    assert text is not None
    lines = text.split("\n")
    assert lines[0] == f"{_key(target)} · TODO · Second ticket → {_link(target)}"
    assert len(lines) == 4


async def test_find_usage_never_echoes_the_query(lead: User):
    await _ticket(lead, "Anything")
    for raw in ("a", "  b  ", "x" * 101, ""):
        args = tuple(raw.split())
        intent_text = await _find_raw(raw, args)
        assert intent_text == USAGE_FIND, raw
    assert await _query("find", "zzsecretqueryzz") == "No tickets found."


async def _find_raw(raw: str, args: tuple[str, ...]) -> str | None:
    intent = QueryIntent(
        chat_id=TEAM_CHAT,
        thread_id=None,
        reply_to=1,
        scope="team",
        asker=4242,
        user_id=None,
        command="find",
        args=args,
        raw=raw,
    )
    with _travel(NOW):
        async with SessionLocal() as db:
            batch = await telegram_query_service.open_batch(db, now=NOW)
            text = await telegram_query_service.answer(db, intent, batch=batch)
            await db.commit()
            return text


async def test_find_never_returns_a_lead_only_doc_page(lead: User):
    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        await docs_service.create_page(
            db,
            actor=actor,
            path="lead/payroll",
            title="Payroll secrets",
            body_md="# Payroll secrets\n\npayroll numbers for everyone\n",
            visibility="lead",
        )
        await db.commit()
    shown = await _ticket(lead, "Payroll export")

    text = await _query("find", "payroll")

    assert text is not None
    assert text.split("\n") == [f"{_key(shown)} · TODO · Payroll export → {_link(shown)}"]
    assert "secrets" not in text.lower() and "/docs" not in text


def test_every_command_has_a_handler():
    assert set(telegram_query_service.HANDLERS) == QUERY_COMMANDS
