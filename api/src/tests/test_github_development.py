"""A ticket's development state over REST (GH-05 backend; D-25; Edge rows 11, 12 and 13).

`GET /tickets/{ticket_ref}/development` reads the stored `ticket_git_links` snapshots (no GitHub
call) and returns the ticket's PRs and branches in a server-defined order: driving PRs first
(ready open, draft, merged, closed; newest update first; ties by PR number), then linked-only
PRs in the same order, then branches (driving before linked, existing before deleted, then by
name). A branch that is the head of a listed PR is not repeated. Authors are mapped to the
teammate behind the account (bound numeric id first, else an unbound case-insensitive login).

Links are seeded directly (the webhook path that writes them is covered by
`test_github_scenarios.py`).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import AsyncClient

from src.core.db import SessionLocal
from src.models import TicketGitLink, User
from src.services import github_service, ticket_service

REPO = "ulbi-project-group-12/project-tracker"
OTHER_REPO = "ulbi-project-group-12/landing"


def at(hour: int) -> datetime:
    return datetime(2026, 11, 5, hour, tzinfo=UTC)


async def _ticket(reporter: User, title: str = "work") -> int:
    async with SessionLocal() as db:
        actor = await db.get(User, reporter.id)
        t = await ticket_service.create_ticket(
            db,
            actor=actor,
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
        "gh_updated_at": at(9),
        **fields,
    }
    async with SessionLocal() as db:
        db.add(TicketGitLink(**values))
        await db.commit()


async def _branch(ticket_id: int, ref: str, **fields: Any) -> None:
    values: dict[str, Any] = {
        "ticket_id": ticket_id,
        "repo_full_name": REPO,
        "kind": "branch",
        "pr_number": None,
        "ref": ref,
        "state": "open",
        "default_branch": "main",
        "drives": True,
        "gh_updated_at": at(9),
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


async def _dev(client: AsyncClient, auth: dict, ref: str) -> dict:
    r = await client.get(f"/api/v1/tickets/{ref}/development", headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


async def _seed_full(owner: User) -> int:
    """Two+ driving PRs in every state, a linked-only PR, a revert, a merge into develop, and
    branches: one the head of a PR, one deleted, one linked-only."""
    t = await _ticket(owner)
    # Driving, ready open: #14 and #17 tie on the update time, so the number breaks it.
    await _pr(t, 17, gh_updated_at=at(9), review_state="approved", ci_state="success")
    await _pr(t, 14, ref=f"feat/UL-{t}-login", gh_updated_at=at(9))
    await _pr(t, 18, gh_updated_at=at(11))  # newest ready → first
    await _pr(t, 15, draft=True, gh_updated_at=at(12))  # draft after every ready PR
    await _pr(t, 12, state="merged", gh_updated_at=at(10))
    await _pr(t, 16, state="merged", base_ref="develop", gh_updated_at=at(8))
    await _pr(t, 13, state="closed", gh_updated_at=at(13))
    # Linked only: the body mentions the key; a revert never drives.
    await _pr(t, 20, drives=False, gh_updated_at=at(12))
    await _pr(t, 21, drives=False, is_revert=True, state="merged", gh_updated_at=at(7))
    # Branches: the head of #14 is not repeated.
    await _branch(t, f"feat/UL-{t}-login")
    await _branch(t, f"feat/UL-{t}-zeta")
    await _branch(t, f"feat/UL-{t}-api")
    await _branch(t, f"feat/UL-{t}-old", state="closed")
    await _branch(t, "chore/alpha", drives=False)
    return t


async def test_the_development_order_is_server_defined_and_stable(
    client: AsyncClient, member, member_auth
):
    t = await _seed_full(member)
    body = await _dev(client, member_auth, f"UL-{t}")

    assert body["ticket_key"] == f"UL-{t}"
    assert [p["number"] for p in body["pull_requests"]] == [18, 14, 17, 15, 12, 16, 13, 20, 21]
    assert [(p["drives"], p["state"], p["draft"]) for p in body["pull_requests"]] == [
        (True, "open", False),
        (True, "open", False),
        (True, "open", False),
        (True, "open", True),
        (True, "merged", False),
        (True, "merged", False),
        (True, "closed", False),
        (False, "open", False),
        (False, "merged", False),
    ]
    assert [(b["ref"], b["drives"], b["exists"]) for b in body["branches"]] == [
        (f"feat/UL-{t}-api", True, True),
        (f"feat/UL-{t}-zeta", True, True),
        (f"feat/UL-{t}-old", True, False),
        ("chore/alpha", False, True),
    ]
    # Reloading returns exactly the same document.
    for _ in range(3):
        assert await _dev(client, member_auth, f"UL-{t}") == body


async def test_a_pr_row_carries_every_field(client: AsyncClient, member, member_auth):
    t = await _seed_full(member)
    prs = {p["number"]: p for p in (await _dev(client, member_auth, str(t)))["pull_requests"]}

    p17 = prs[17]
    assert set(p17) == {
        "id",
        "repo",
        "repo_name",
        "number",
        "title",
        "url",
        "state",
        "draft",
        "head_ref",
        "base_ref",
        "default_branch",
        "merged_into_default",
        "review_state",
        "ci_state",
        "is_revert",
        "drives",
        "source",
        "author",
        "updated_at",
    }
    assert p17["repo"] == REPO
    assert p17["repo_name"] == "project-tracker"
    assert p17["title"] == "PR 17"
    assert p17["url"] == f"https://github.com/{REPO}/pull/17"
    assert p17["head_ref"] == "feat/pr-17"
    assert (p17["review_state"], p17["ci_state"]) == ("approved", "success")
    assert p17["source"] == "webhook"
    assert p17["updated_at"].startswith("2026-11-05T09:00:00")
    # Edge 11: merged into main counts; merged into develop says where it went, never DONE.
    assert prs[12]["merged_into_default"] is True
    assert (prs[16]["merged_into_default"], prs[16]["base_ref"]) == (False, "develop")
    assert prs[14]["merged_into_default"] is False
    assert (prs[21]["is_revert"], prs[21]["drives"]) == (True, False)


async def test_a_branch_row_links_to_github_with_an_escaped_ref(
    client: AsyncClient, member, member_auth
):
    t = await _ticket(member)
    await _branch(t, f"feat/UL-{t}-a#b?c", repo_full_name=OTHER_REPO, gh_updated_at=at(10))
    (branch,) = (await _dev(client, member_auth, f"UL-{t}"))["branches"]
    assert branch["repo_name"] == "landing"
    assert branch["url"] == f"https://github.com/{OTHER_REPO}/tree/feat/UL-{t}-a%23b%3Fc"
    assert branch["updated_at"].startswith("2026-11-05T10:00:00")
    assert github_service.branch_url(REPO, "feat/x y") == (
        f"https://github.com/{REPO}/tree/feat/x%20y"
    )


async def test_one_driving_and_one_linked_only_pr_list_driving_first(
    client: AsyncClient, member, member_auth
):
    """Edge 11: both are returned, the driving PR first, even when the linked one is newer."""
    t = await _ticket(member)
    await _pr(t, 30, drives=False, gh_updated_at=at(15))
    await _pr(t, 31, gh_updated_at=at(8))
    body = await _dev(client, member_auth, f"UL-{t}")
    assert [(p["number"], p["drives"]) for p in body["pull_requests"]] == [(31, True), (30, False)]


async def test_a_ticket_without_links_is_empty_and_a_bare_pr_has_no_review_or_ci(
    client: AsyncClient, member, member_auth
):
    """Edge 12."""
    empty = await _ticket(member)
    assert await _dev(client, member_auth, f"UL-{empty}") == {
        "ticket_key": f"UL-{empty}",
        "pull_requests": [],
        "branches": [],
    }
    bare = await _ticket(member)
    await _pr(bare, 40)
    (pr,) = (await _dev(client, member_auth, f"UL-{bare}"))["pull_requests"]
    assert (pr["review_state"], pr["ci_state"]) == ("none", "none")


async def test_authors_are_mapped_by_bound_id_then_unbound_login(
    client: AsyncClient, member, member_auth, mk_user
):
    alice = await mk_user("alice", "Alice")
    bob = await mk_user("bob", "Bob")
    carol = await mk_user("carol", "Carol")
    await _set(alice.id, github_login="alice-old", github_user_id=1001)
    await _set(bob.id, github_login="bob-dev")  # not bound yet
    await _set(carol.id, github_login="carol-gh", github_user_id=3003)

    t = await _ticket(member)
    # Renamed on GitHub: the bound id still finds Alice.
    await _pr(t, 1, author_login="alice-new", author_github_id=1001, gh_updated_at=at(14))
    # A case-insensitive login match for a user with no id bound.
    await _pr(t, 2, author_login="BOB-Dev", author_github_id=2002, gh_updated_at=at(13))
    # Carol's handle, but Carol is bound to another id: someone else holds the name now.
    await _pr(t, 3, author_login="carol-gh", author_github_id=4004, gh_updated_at=at(12))
    await _pr(t, 4, author_login="stranger", author_github_id=5005, gh_updated_at=at(11))
    await _branch(t, f"feat/UL-{t}-x", author_login="bob-dev", author_github_id=None)

    body = await _dev(client, member_auth, f"UL-{t}")
    assert [p["author"] for p in body["pull_requests"]] == [
        {"login": "alice-new", "user_id": alice.id, "name": "Alice"},
        {"login": "BOB-Dev", "user_id": bob.id, "name": "Bob"},
        {"login": "carol-gh", "user_id": None, "name": None},
        {"login": "stranger", "user_id": None, "name": None},
    ]
    assert body["branches"][0]["author"] == {"login": "bob-dev", "user_id": bob.id, "name": "Bob"}


@pytest.mark.parametrize("form", ["UL-{n}", "ul-{n}", "{n}", "%23{n}"])
async def test_every_ticket_ref_form_works(client: AsyncClient, member, member_auth, form):
    t = await _ticket(member)
    await _pr(t, 7)
    body = await _dev(client, member_auth, form.format(n=t))
    assert body["ticket_key"] == f"UL-{t}"
    assert [p["number"] for p in body["pull_requests"]] == [7]


async def test_a_malformed_ref_is_422_and_a_missing_ticket_404(client: AsyncClient, member_auth):
    bad = await client.get("/api/v1/tickets/UL-x/development", headers=member_auth)
    assert (bad.status_code, bad.json()["code"]) == (422, "invalid_ticket_key")
    missing = await client.get("/api/v1/tickets/UL-99999/development", headers=member_auth)
    assert (missing.status_code, missing.json()["code"]) == (404, "not_found")


async def test_signing_in_is_required(client: AsyncClient, member):
    t = await _ticket(member)
    r = await client.get(f"/api/v1/tickets/UL-{t}/development")
    assert r.status_code == 401
