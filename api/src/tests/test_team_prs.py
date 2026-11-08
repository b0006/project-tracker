"""PR rows in the team read model (D-26, DASH-01, DASH-03; T-04-17, T-04-19, T-04-20).

`GET /team/status` fills each person's `open_prs` (their open ready and draft PRs as author:
bound numeric id first, else a case-insensitive login match before binding) and the team's
`prs_waiting_review` (open ready PRs whose review state is `review_required`, oldest ready
first, `waiting_days` in whole TEAM_TZ days). `GET /me/work` fills `reviews` (open PRs where the
caller's handle is a requested reviewer). A PR appears once with every ticket key it is linked
to, driving tickets first. No person gains a PR number: PRs are rows on work, never counts.

Links are seeded directly (the webhook path that writes them is covered elsewhere). Time is
pinned: Friday 2026-11-13 12:00 UTC (15:00 Moscow) in week 2026-W46.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import time_machine

from src.core.db import SessionLocal
from src.models import TicketGitLink, User
from src.services import ticket_service

FRIDAY = datetime(2026, 11, 13, 12, tzinfo=UTC)
REPO = "ulbi-project-group-12/project-tracker"

PR_ROW_KEYS = {
    "repo",
    "repo_name",
    "number",
    "title",
    "url",
    "state",
    "review_state",
    "ci_state",
    "head_ref",
    "ticket_keys",
    "author",
    "waiting_days",
    "requested_on",
    "updated_at",
}
PERSON_KEYS = {
    "id",
    "username",
    "name",
    "avatar_color",
    "current",
    "in_review",
    "blocked",
    "last_active_on",
    "free",
    "suggested_next",
    "open_prs",
}


def _travel(instant: datetime):
    return time_machine.travel(instant, tick=False)


async def _ticket(actor: User, title: str = "work") -> int:
    with _travel(FRIDAY):
        async with SessionLocal() as db:
            t = await ticket_service.create_ticket(
                db,
                actor=await db.get(User, actor.id),
                title=title,
                body_md="",
                area="BACKEND",
                status="TODO",
                priority="MEDIUM",
                type="TASK",
                assignees=[],
                labels=[],
                due_date=None,
            )
            await db.commit()
            return t.id


async def _pr(ticket_id: int, number: int, **fields: Any) -> None:
    values: dict[str, Any] = {
        "ticket_id": ticket_id,
        "repo_full_name": REPO,
        "kind": "pr",
        "pr_number": number,
        "ref": f"feat/pr-{number}",
        "title": f"PR {number}",
        "url": f"https://github.com/{REPO}/pull/{number}",
        "state": "open",
        "draft": False,
        "base_ref": "main",
        "default_branch": "main",
        "drives": True,
        "review_state": "review_required",
        "ready_at": datetime(2026, 11, 13, 8, tzinfo=UTC),
        "gh_updated_at": datetime(2026, 11, 13, 9, tzinfo=UTC),
        **fields,
    }
    async with SessionLocal() as db:
        db.add(TicketGitLink(**values))
        await db.commit()


async def _set(user_id: int, **fields: Any) -> None:
    async with SessionLocal() as db:
        user = await db.get(User, user_id)
        for k, v in fields.items():
            setattr(user, k, v)
        await db.commit()


async def _get(client, login, user: User, path: str) -> dict:
    with _travel(FRIDAY):
        auth = await login(client, user.username)
        r = await client.get(f"/api/v1{path}", headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


def _person(body: dict, user: User) -> dict:
    return next(p for p in body["people"] if p["id"] == user.id)


# ── Task 1: open PRs per person, PRs waiting for review ──────────────────────


async def test_a_person_lists_their_open_and_draft_prs_once_with_ticket_keys(
    client, login, alice, bob
):
    await _set(alice.id, github_login="alice-gh", github_user_id=101)
    linked = await _ticket(alice, "only mentioned")  # lower id, but linked only
    a = await _ticket(alice, "a")
    b = await _ticket(alice, "b")
    mine = {"author_login": "alice-gh", "author_github_id": 101}
    four_days = datetime(2026, 11, 9, 10, tzinfo=UTC)
    for t in (a, b):
        await _pr(t, 12, ready_at=four_days, **mine)
    await _pr(linked, 12, drives=False, ready_at=four_days, **mine)
    await _pr(a, 13, draft=True, review_state="none", ready_at=None, **mine)
    await _pr(a, 11, state="closed", review_state="none", **mine)
    await _pr(b, 10, state="merged", review_state="approved", **mine)

    body = await _get(client, login, alice, "/team/status")
    prs = _person(body, alice)["open_prs"]

    assert [(p["number"], p["state"]) for p in prs] == [(12, "open"), (13, "draft")]
    assert prs[0]["ticket_keys"] == [f"UL-{a}", f"UL-{b}", f"UL-{linked}"]
    assert prs[1]["ticket_keys"] == [f"UL-{a}"]
    assert set(prs[0]) == PR_ROW_KEYS
    assert prs[0]["author"] == {"login": "alice-gh", "user_id": alice.id, "name": "Alice"}
    assert prs[0]["repo"] == REPO
    assert prs[0]["repo_name"] == "project-tracker"
    assert prs[0]["title"] == "PR 12"
    assert prs[0]["url"] == f"https://github.com/{REPO}/pull/12"
    assert prs[0]["head_ref"] == "feat/pr-12"
    assert (prs[0]["review_state"], prs[0]["ci_state"]) == ("review_required", "none")
    assert (prs[0]["waiting_days"], prs[0]["requested_on"]) == (None, None)
    assert _person(body, bob)["open_prs"] == []


async def test_before_binding_a_login_matches_case_insensitively(client, login, alice, bob):
    await _set(alice.id, github_login="alice-dev")  # no numeric id yet
    await _set(bob.id, github_login="bob-dev", github_user_id=202)
    t = await _ticket(alice)
    await _pr(t, 30, author_login="Alice-Dev", author_github_id=555)
    # Bob is bound to 202: a login match under another account id is not him.
    await _pr(t, 31, author_login="BOB-dev", author_github_id=999)

    body = await _get(client, login, alice, "/team/status")

    assert [p["number"] for p in _person(body, alice)["open_prs"]] == [30]
    assert _person(body, alice)["open_prs"][0]["author"]["user_id"] == alice.id
    assert _person(body, bob)["open_prs"] == []


async def test_prs_waiting_review_are_ready_review_required_oldest_first(client, login, alice, bob):
    await _set(alice.id, github_login="alice-gh", github_user_id=101)
    t = await _ticket(alice)
    u = await _ticket(alice)
    mine = {"author_login": "alice-gh", "author_github_id": 101}
    # Ready today (Friday 11:00 Moscow) → 0; Thursday → 1; Monday → 4.
    await _pr(t, 20, ready_at=datetime(2026, 11, 13, 8, tzinfo=UTC), **mine)
    await _pr(t, 21, ready_at=datetime(2026, 11, 12, 10, tzinfo=UTC), **mine)
    await _pr(t, 22, ready_at=datetime(2026, 11, 9, 10, tzinfo=UTC), author_login="stranger")
    await _pr(u, 22, ready_at=datetime(2026, 11, 9, 10, tzinfo=UTC), author_login="stranger")
    # 21:30 UTC Thursday is 00:30 Friday in Moscow: still 0 team days.
    await _pr(t, 23, ready_at=datetime(2026, 11, 12, 21, 30, tzinfo=UTC), **mine)
    # Never waiting: a verdict, a draft, a closed or a merged PR.
    await _pr(t, 24, review_state="approved", **mine)
    await _pr(t, 25, review_state="changes_requested", **mine)
    await _pr(t, 26, draft=True, review_state="none", **mine)
    await _pr(t, 27, state="closed", **mine)
    await _pr(t, 28, state="merged", **mine)

    body = await _get(client, login, bob, "/team/status")
    waiting = body["prs_waiting_review"]

    assert [(p["number"], p["waiting_days"]) for p in waiting] == [
        (22, 4),
        (21, 1),
        (23, 0),
        (20, 0),
    ]
    assert all(set(p) == PR_ROW_KEYS for p in waiting)
    assert {p["state"] for p in waiting} == {"open"}
    assert waiting[0]["ticket_keys"] == [f"UL-{t}", f"UL-{u}"]
    assert waiting[0]["author"] == {"login": "stranger", "user_id": None, "name": None}
    assert waiting[1]["author"]["user_id"] == alice.id
    # Alice's own card still lists her open PRs, the waiting ones included.
    assert {p["number"] for p in _person(body, alice)["open_prs"]} == {20, 21, 23, 24, 25, 26}


async def test_people_stay_in_name_order_and_gain_no_pr_numbers(client, login, alice, bob, carol):
    await _set(carol.id, github_login="carol-gh", github_user_id=303)
    t = await _ticket(carol)
    for n in range(40, 46):
        await _pr(t, n, author_login="carol-gh", author_github_id=303)

    body = await _get(client, login, alice, "/team/status")

    assert [p["username"] for p in body["people"]] == ["alice", "bob", "carol"]
    for person in body["people"]:
        assert set(person) == PERSON_KEYS
        numbers = [k for k, v in person.items() if isinstance(v, int) and not isinstance(v, bool)]
        assert numbers == ["id"]
    # Carol's PRs are rows on her card; nothing counts or orders people by them.
    assert len(_person(body, carol)["open_prs"]) == 6
    assert set(body) == {
        "today",
        "cycle",
        "people",
        "stuck",
        "stuck_after_days",
        "prs_waiting_review",
        "cycle_progress",
    }
