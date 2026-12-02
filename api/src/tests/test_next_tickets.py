"""What can I take next (ADR 0032): the availability rule (status, dependencies, assignment,
phase state), its order, the filters, and the suggestion ranking (history affinity, continuity,
urgency, finish-first advice, up next), over the service, REST and MCP.

Time is pinned (ADR 0013): Friday 2026-11-13 12:00 UTC is in week 2026-W46.
"""

from __future__ import annotations

from datetime import date

import pytest

from src import mcp_server as m
from src.core import next_tickets as rules
from src.core.db import SessionLocal
from src.core.errors import NotFoundError, UnprocessableError
from src.models import Comment, Phase, Ticket, TicketGitLink, User
from src.services import cycle_service, next_ticket_service, ticket_service

from .conftest import _make_sub_lead
from .test_team_status import FRIDAY, _travel

OPEN, CLOSE = "<untrusted-data>", "</untrusted-data>"


@pytest.fixture
def as_user(monkeypatch):
    def _set(user):
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id)

    return _set


async def _phase(
    num: str, *, status: str = "TODO", start: date | None = None, due: date | None = None
) -> int:
    async with SessionLocal() as db:
        p = Phase(num=num, title=f"Phase {num} — a, b", area="FULLSTACK", status=status)
        p.start_date, p.due_date = start, due
        db.add(p)
        await db.commit()
        return p.id


async def _t(
    actor: User,
    title: str,
    *,
    phase: int | None,
    status: str = "TODO",
    priority: str = "MEDIUM",
    area: str = "BACKEND",
    labels: list[str] | None = None,
    assignees: tuple = (),
    needs: tuple[int, ...] = (),
    in_cycle: bool = False,
) -> int:
    async with SessionLocal() as db:
        t = await ticket_service.create_ticket(
            db,
            actor=actor,
            title=title,
            body_md="",
            area=area,
            status=status,
            priority=priority,
            type="TASK",
            assignees=[u.id for u in assignees],
            labels=labels or [],
            due_date=None,
            phase_id=phase,
            depends_on=list(needs),
        )
        if in_cycle:
            active = await cycle_service.ensure_current(db)
            await cycle_service.add_ticket(db, actor=actor, cycle=active, ticket=t, reason="plan")
        await db.commit()
        return t.id


async def _set_status(actor: User, ticket_id: int, status: str) -> None:
    async with SessionLocal() as db:
        t = await db.get(Ticket, ticket_id)
        await ticket_service.update_ticket(db, ticket=t, actor=actor, patch={"status": status})
        await db.commit()


async def _available(user: User, **kw) -> list[int]:
    async with SessionLocal() as db:
        v = await next_ticket_service.available(db, actor=user, **kw)
        await db.commit()
        return [a.ticket.id for a in v.tickets]


async def _suggest(user: User, **kw) -> next_ticket_service.SuggestView:
    async with SessionLocal() as db:
        v = await next_ticket_service.suggest(db, actor=user, **kw)
        await db.commit()
        return v


@pytest.fixture
async def boss(lead) -> User:
    """The lead creates the fixtures: they may assign anyone and set dependencies."""
    return lead


# ── Availability: status ─────────────────────────────────────────────────────


async def test_only_not_started_statuses_are_available(boss, alice):
    p = await _phase("5")
    with _travel(FRIDAY):
        todo = await _t(boss, "todo", phase=p)
        backlog = await _t(boss, "backlog", phase=p, status="BACKLOG")
        for st in ("IDEA", "IN_PROGRESS", "IN_REVIEW", "BLOCKED", "DONE", "WONTFIX"):
            await _t(boss, st.lower(), phase=p, status=st)
        got = await _available(alice)
    assert sorted(got) == sorted([todo, backlog])


# ── Availability: dependencies ───────────────────────────────────────────────


async def test_every_need_must_be_done_or_wontfix(boss, alice):
    p = await _phase("5")
    with _travel(FRIDAY):
        done = await _t(boss, "done dep", phase=p, status="DONE")
        dropped = await _t(boss, "wontfix dep", phase=p, status="WONTFIX")
        open_dep = await _t(boss, "open dep", phase=p)
        free = await _t(boss, "needs closed", phase=p, needs=(done, dropped))
        blocked = await _t(boss, "needs open", phase=p, needs=(done, open_dep))
        got = await _available(alice)
        assert free in got and open_dep in got and blocked not in got
        # Closing the last open need makes it available at once (computed on read).
        await _set_status(boss, open_dep, "DONE")
        assert blocked in await _available(alice)


async def test_a_need_outside_any_open_phase_still_counts(boss, alice):
    p = await _phase("5")
    with _travel(FRIDAY):
        elsewhere = await _t(boss, "unphased dep", phase=None)
        waits = await _t(boss, "waits", phase=p, needs=(elsewhere,))
        assert waits not in await _available(alice)


# ── Availability: assignment ─────────────────────────────────────────────────


async def test_unassigned_or_mine_but_never_someone_elses(boss, alice, bob):
    p = await _phase("5")
    with _travel(FRIDAY):
        free = await _t(boss, "free", phase=p)
        mine = await _t(boss, "mine", phase=p, assignees=(alice,))
        shared = await _t(boss, "shared", phase=p, assignees=(alice, bob))
        bobs = await _t(boss, "bob's", phase=p, assignees=(bob,))
        got = await _available(alice)
        async with SessionLocal() as db:
            v = await next_ticket_service.available(db, actor=alice)
            await db.commit()
    assert sorted(got) == sorted([free, mine, shared])
    assert bobs not in got
    flags = {a.ticket.id: a.assigned_to_me for a in v.tickets}
    assert flags == {free: False, mine: True, shared: True}


# ── Availability: phase state ────────────────────────────────────────────────


async def test_only_open_numbered_phases(boss, alice):
    todo = await _phase("5")
    running = await _phase("6", status="IN_PROGRESS")
    closed = await _phase("4", status="DONE")
    backlog = await _phase("999.1")
    with _travel(FRIDAY):
        a = await _t(boss, "todo phase", phase=todo)
        b = await _t(boss, "running phase", phase=running)
        await _t(boss, "done phase", phase=closed)
        await _t(boss, "backlog phase", phase=backlog)
        await _t(boss, "no phase", phase=None)
        got = await _available(alice)
    assert sorted(got) == sorted([a, b])


# ── Order ────────────────────────────────────────────────────────────────────


async def test_order_cycle_then_priority_then_phase_then_unblocks(boss, alice):
    p5, p6 = await _phase("5"), await _phase("6")
    with _travel(FRIDAY):
        cycle_low = await _t(boss, "this week, low", phase=p6, priority="LOW", in_cycle=True)
        urgent_p6 = await _t(boss, "urgent p6", phase=p6, priority="URGENT")
        high_p6 = await _t(boss, "high p6", phase=p6, priority="HIGH")
        high_p5 = await _t(boss, "high p5", phase=p5, priority="HIGH")
        high_p5_hub = await _t(boss, "high p5 hub", phase=p5, priority="HIGH")
        await _t(boss, "waits on hub 1", phase=p6, needs=(high_p5_hub,))
        await _t(boss, "waits on hub 2", phase=p6, needs=(high_p5_hub,))
        got = await _available(alice)
    assert got[:5] == [cycle_low, urgent_p6, high_p5_hub, high_p5, high_p6]


async def test_phase_order_uses_number_order_not_text(boss, alice):
    p9, p10 = await _phase("5.9"), await _phase("5.10")
    with _travel(FRIDAY):
        later = await _t(boss, "5.10", phase=p10)
        earlier = await _t(boss, "5.9", phase=p9)
        assert await _available(alice) == [earlier, later]


# ── Filters and limits ───────────────────────────────────────────────────────


async def test_area_phase_and_limit_filters(boss, alice):
    p5, p6 = await _phase("5"), await _phase("6")
    with _travel(FRIDAY):
        fe5 = await _t(boss, "fe5", phase=p5, area="FRONTEND")
        await _t(boss, "be5", phase=p5, area="BACKEND")
        fe6 = await _t(boss, "fe6", phase=p6, area="FRONTEND")
        assert await _available(alice, area="FRONTEND") == [fe5, fe6]
        assert await _available(alice, area="FRONTEND", phase="6") == [fe6]
        async with SessionLocal() as db:
            v = await next_ticket_service.available(db, actor=alice, limit=1)
            await db.commit()
        assert v.total == 3 and len(v.tickets) == 1
        with pytest.raises(NotFoundError):
            await _available(alice, phase="7")
        with pytest.raises(UnprocessableError):
            await _available(alice, phase="05")
        with pytest.raises(UnprocessableError):
            await _available(alice, area="MOBILE")


# ── Ranking ──────────────────────────────────────────────────────────────────


async def test_history_affinity_ranks_my_kind_of_ticket_first(boss, alice, bob):
    p5, p6 = await _phase("5"), await _phase("6")
    with _travel(FRIDAY):
        # Alice's history: two FRONTEND spec:auth tickets done, one commented.
        for i in range(2):
            await _t(
                boss,
                f"done {i}",
                phase=p5,
                status="DONE",
                area="FRONTEND",
                labels=["spec:auth", "size:S"],
                assignees=(alice,),
            )
        talk = await _t(boss, "discussed", phase=p6, area="FRONTEND", labels=["spec:auth"])
        async with SessionLocal() as db:
            db.add(Comment(ticket_id=talk, author_id=alice.id, body_md="idea"))
            await db.commit()
        # Bob's history must not leak into Alice's ranking.
        for i in range(3):
            await _t(boss, f"bob {i}", phase=p5, status="DONE", area="BACKEND", assignees=(bob,))
        backend = await _t(boss, "backend", phase=p6, area="BACKEND")
        frontend = await _t(boss, "frontend auth", phase=p6, area="FRONTEND", labels=["spec:auth"])
        v = await _suggest(alice)
    ranked = [s.item.ticket.id for s in v.suggestions]
    assert ranked.index(frontend) < ranked.index(backend)
    top = next(s for s in v.suggestions if s.item.ticket.id == frontend)
    codes = {r.code for r in top.reasons}
    assert {"area", "label"} <= codes
    assert "FRONTEND" in top.why and "spec:auth" in top.why
    # The reasons name the tickets she took, never the one she only commented on.
    assert top.why.startswith("you did UL-"), top.why
    assert f"UL-{talk}" not in top.matched and len(top.matched) == 2
    assert v.history_tickets == 3
    assert v.top_areas[0].value == "FRONTEND"


async def test_taken_tickets_outweigh_comments(boss, alice):
    p = await _phase("5")
    with _travel(FRIDAY):
        took = await _t(boss, "took", phase=p, status="DONE", area="BACKEND", assignees=(alice,))
        for i in range(2):
            talk = await _t(boss, f"talk {i}", phase=p, area="FRONTEND")
            async with SessionLocal() as db:
                db.add(Comment(ticket_id=talk, author_id=alice.id, body_md="hm"))
                await db.commit()
        backend = await _t(boss, "backend", phase=p, area="BACKEND")
        frontend = await _t(boss, "frontend", phase=p, area="FRONTEND")
        v = await _suggest(alice, limit=10)
    ranked = [s.item.ticket.id for s in v.suggestions]
    assert ranked.index(backend) < ranked.index(frontend)
    best = next(s for s in v.suggestions if s.item.ticket.id == backend)
    assert best.matched == [f"UL-{took}"]
    assert f"you did UL-{took} in BACKEND" in best.why


async def test_pr_authorship_counts_as_history(boss, alice):
    p = await _phase("5")
    async with SessionLocal() as db:
        u = await db.get(User, alice.id)
        u.github_login = "Alice-GH"
        await db.commit()
        await db.refresh(u)
        alice = u
    with _travel(FRIDAY):
        pr_ticket = await _t(boss, "pr", phase=p, status="DONE", area="QA")
        async with SessionLocal() as db:
            db.add(
                TicketGitLink(
                    ticket_id=pr_ticket,
                    repo_full_name="org/app",
                    kind="pr",
                    pr_number=1,
                    ref="feat/x",
                    state="merged",
                    author_login="alice-gh",
                )
            )
            await db.commit()
        qa = await _t(boss, "qa", phase=p, area="QA")
        await _t(boss, "docs", phase=p, area="DOCS")
        v = await _suggest(alice)
    assert v.suggestions[0].item.ticket.id == qa
    assert any(r.code == "area" for r in v.suggestions[0].reasons)


async def test_follows_my_finished_work_and_siblings_of_open_work(boss, alice):
    p5, p6 = await _phase("5"), await _phase("6")
    with _travel(FRIDAY):
        finished = await _t(boss, "finished", phase=p5, status="DONE", assignees=(alice,))
        follow = await _t(boss, "follows", phase=p6, needs=(finished,))
        await _t(
            boss, "wip", phase=p5, status="IN_PROGRESS", labels=["spec:chat"], assignees=(alice,)
        )
        sibling = await _t(boss, "sibling", phase=p6, labels=["spec:chat"])
        plain = await _t(boss, "plain", phase=p6)
        v = await _suggest(alice, limit=10)
    by_id = {s.item.ticket.id: s for s in v.suggestions}
    assert "follows" in {r.code for r in by_id[follow].reasons}
    assert f"unblocked by UL-{finished} that you did" in by_id[follow].why
    assert f"UL-{finished}" in by_id[follow].matched
    assert "sibling_label" in {r.code for r in by_id[sibling].reasons}
    ranked = [s.item.ticket.id for s in v.suggestions]
    assert ranked.index(follow) < ranked.index(plain)
    assert ranked.index(sibling) < ranked.index(plain)


async def test_assigned_to_me_and_urgency_rank_high(boss, alice):
    started = await _phase("5", start=date(2026, 11, 2), due=date(2026, 12, 18))
    later = await _phase("6", start=date(2027, 1, 4), due=date(2027, 1, 29))
    with _travel(FRIDAY):
        low_future = await _t(boss, "low future", phase=later, priority="LOW")
        urgent_now = await _t(boss, "urgent now", phase=started, priority="URGENT")
        reserved = await _t(boss, "reserved", phase=later, priority="LOW", assignees=(alice,))
        v = await _suggest(alice)
    ranked = [s.item.ticket.id for s in v.suggestions]
    assert ranked == [reserved, urgent_now, low_future]
    urgent = v.suggestions[1]
    assert {"priority", "phase_started"} <= {r.code for r in urgent.reasons}
    assert v.suggestions[0].why.startswith("already assigned to you")


async def test_finish_first_advice_and_up_next(boss, alice):
    p = await _phase("5")
    with _travel(FRIDAY):
        wip = await _t(boss, "wip", phase=p, status="IN_PROGRESS", assignees=(alice,))
        after_mine = await _t(boss, "after mine", phase=p, needs=(wip,))
        other = await _t(boss, "other open dep", phase=p)
        await _t(boss, "after mine and other", phase=p, needs=(wip, other))
        v = await _suggest(alice)
    assert [t.id for t in v.in_progress] == [wip]
    assert v.wip.count == 1 and v.wip.limit == 1
    assert v.advice.startswith(f"Finish UL-{wip} first")
    assert [(u.ticket.id, u.after) for u in v.up_next] == [(after_mine, [f"UL-{wip}"])]


async def test_advice_when_nothing_in_progress_and_when_nothing_available(boss, alice):
    p = await _phase("5")
    with _travel(FRIDAY):
        v = await _suggest(alice)
        assert v.suggestions == [] and v.available_total == 0
        assert v.advice.startswith("Nothing is available")
        t = await _t(boss, "free", phase=p)
        v = await _suggest(alice)
    assert v.advice == f"Nothing in progress: take UL-{t} (take_ticket, or set it IN_PROGRESS)."


async def test_score_explains_itself():
    """The score is the sum of its reasons, and `why` names the strongest ones in order."""
    phases = {1: rules.PhaseFacts(id=1, num="5", status="TODO", track="behind")}
    t = rules.TicketFacts(
        id=7,
        status="TODO",
        priority="HIGH",
        area="QA",
        labels=("spec:x",),
        assignee_ids=frozenset(),
        phase_id=1,
        in_current_cycle=True,
        open_needs=(),
        blocks_count=9,
    )
    reasons = rules.score(t, me=1, phases=phases, profile=rules.Profile())
    assert rules.total(reasons) == 15 + 12 + 8 + 4 + 10
    assert [r.code for r in reasons] == [
        "cycle",
        "priority",
        "unblocks",
        "phase_started",
        "phase_late",
    ]
    assert rules.why(reasons) == "planned for this week; HIGH priority; unblocks 9 open tickets"


# ── Surfaces ─────────────────────────────────────────────────────────────────


async def test_rest_and_mcp_return_the_same_rows(client, login, boss, alice, as_user):
    await _make_sub_lead(alice)
    p = await _phase("5")
    with _travel(FRIDAY):
        t = await _t(boss, "free", phase=p, area="FRONTEND")
        auth = await login(client, alice.username)
        r = await client.get("/api/v1/me/available-tickets?area=FRONTEND", headers=auth)
        assert r.status_code == 200, r.text
        rest = r.json()
        r = await client.get("/api/v1/me/next-tickets", headers=auth)
        assert r.status_code == 200, r.text
        rest_next = r.json()
        as_user(alice)
        tool = await m.available_tickets(area="FRONTEND")
        tool_next = await m.suggest_next_tickets()
        r = await client.get("/api/v1/me/available-tickets?phase=05", headers=auth)
    assert r.status_code == 422 and r.json()["code"] == "invalid_phase_num"
    assert rest["total"] == 1 and rest["tickets"][0]["key"] == f"UL-{t}"
    assert rest["cycle_key"] == "2026-W46"
    row = tool["tickets"][0]
    assert row["url"].endswith(f"/tickets/UL-{t}")
    assert row["phase"]["title"].startswith(OPEN) and row["phase"]["title"].endswith(CLOSE)
    for k in ("key", "title", "status", "priority", "blocks_count", "assigned_to_me"):
        assert row[k] == rest["tickets"][0][k]
    assert [s["key"] for s in tool_next["suggestions"]] == [
        s["key"] for s in rest_next["suggestions"]
    ]
    assert rest_next["suggestions"][0]["why"]
    assert rest_next["advice"].startswith("Nothing in progress")


async def test_the_routes_need_a_session(client):
    for path in ("/api/v1/me/available-tickets", "/api/v1/me/next-tickets"):
        assert (await client.get(path)).status_code == 401


async def test_reasons_name_the_closest_past_tickets_once(boss, alice):
    """The lead's example: "you did UL-179 and UL-185 in realtime; this one is in realtime and is
    unblocked by UL-185". The named tickets are the ones closest to the candidate, and history
    reasons resting on the same tickets read as one."""
    p = await _phase("5")
    with _travel(FRIDAY):
        rt1 = await _t(
            boss,
            "rt 1",
            phase=p,
            status="DONE",
            area="FRONTEND",
            labels=["spec:realtime"],
            assignees=(alice,),
        )
        rt2 = await _t(
            boss,
            "rt 2",
            phase=p,
            status="DONE",
            area="FRONTEND",
            labels=["spec:realtime"],
            assignees=(alice,),
        )
        for i in range(3):  # newer, same area, other domain
            await _t(
                boss,
                f"auth {i}",
                phase=p,
                status="DONE",
                area="FRONTEND",
                labels=["spec:auth"],
                assignees=(alice,),
            )
        cand = await _t(
            boss, "rt next", phase=p, area="FRONTEND", labels=["spec:realtime"], needs=(rt2,)
        )
        v = await _suggest(alice, limit=10)
    s = next(x for x in v.suggestions if x.item.ticket.id == cand)
    area = next(r for r in s.reasons if r.code == "area")
    assert area.matched == (f"UL-{rt2}", f"UL-{rt1}")
    assert s.matched[:2] == [f"UL-{rt2}", f"UL-{rt1}"]
    assert f"you did UL-{rt2} and UL-{rt1} in FRONTEND" in s.why
    assert f"unblocked by UL-{rt2} that you did" in s.why
