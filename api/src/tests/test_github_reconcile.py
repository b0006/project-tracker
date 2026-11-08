"""Resync (GH-06, D-22, D-24): `POST /github/resync` → `worker/runners.reconcile`.

Without `GITHUB_TOKEN` (the suite default) the resync recomputes each ticket from the stored
`ticket_git_links` snapshots (`mode: recompute_only`): a ticket that missed a move catches up,
credited to the driving PR's author and labelled `via: reconcile`; a protected ticket (BLOCKED,
WONTFIX, IDEA, DONE) is reported in `held` and left alone; running it again changes nothing.

Lead only, checked first in `github_service.reconcile_scope` (a member gets 403 even for a
missing ticket); a malformed key is 422, a missing ticket 404.

With a token (`GITHUB_TOKEN` patched; the client always runs on `httpx.MockTransport`, so no test
reaches the network) the resync refetches each linked PR (pull, reviews, check suites, combined
status for the head sha) and branch, with no session open, then applies the snapshots through the
webhook `apply_*` path in one short transaction per ticket (`mode: fetched`). GitHub errors map
to 502 codes and change nothing; a 403 from check suites keeps the stored CI state (RESEARCH A3).

Links are seeded directly, like `test_github_development.py`.
"""

from __future__ import annotations

import asyncio
import copy
import json
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import select, update

from src.api.v1 import github as github_routes
from src.core.config import settings
from src.core.db import SessionLocal
from src.integrations.github_client import GitHubClient, GitHubNotFound
from src.models import ActivityEvent, GithubDelivery, Ticket, TicketGitLink, User
from src.services import github_service, ticket_service
from src.services.github_parser import CiFact

from .github_helpers import load_fixture
from .test_github_development import REPO, _branch, _pr, _set, _ticket

URL = "/api/v1/github/resync"
BOB_GH = 2002


async def _status(ticket_id: int) -> str:
    async with SessionLocal() as db:
        ticket = await db.get(Ticket, ticket_id)
        assert ticket is not None
        return ticket.status


async def _set_status(ticket_id: int, status: str, actor: User) -> None:
    async with SessionLocal() as db:
        ticket = await db.get(Ticket, ticket_id)
        me = await db.get(User, actor.id)
        await ticket_service.update_ticket(db, actor=me, ticket=ticket, patch={"status": status})
        await db.commit()


async def _moves(ticket_id: int) -> list[ActivityEvent]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(ActivityEvent)
            .where(ActivityEvent.ticket_id == ticket_id, ActivityEvent.kind == "STATUS_CHANGE")
            .order_by(ActivityEvent.id)
        )
        return list(rows.scalars())


async def _events_of(ticket_id: int) -> list[ActivityEvent]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(ActivityEvent)
            .where(ActivityEvent.ticket_id == ticket_id)
            .order_by(ActivityEvent.id)
        )
        return list(rows.scalars())


async def _resync(client: AsyncClient, auth: dict, body: dict[str, Any]) -> dict:
    r = await client.post(URL, json=body, headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


async def _bobs_ready_pr(ticket_id: int, number: int = 7, **fields: Any) -> None:
    await _pr(ticket_id, number, author_login="bob-dev", author_github_id=BOB_GH, **fields)


async def test_a_missed_move_catches_up_from_stored_data_credited_to_the_pr_author(
    client: AsyncClient, lead: User, lead_auth: dict, bob: User
):
    await _set(bob.id, github_login="bob-dev", github_user_id=BOB_GH)
    a = await _ticket(lead)
    await _bobs_ready_pr(a)  # an open ready PR is stored, but the ticket is still TODO
    assert await _status(a) == "TODO"

    body = await _resync(client, lead_auth, {"ticket": f"UL-{a}"})

    assert body == {
        "mode": "recompute_only",
        "tickets_checked": 1,
        "tickets_moved": 1,
        "tickets_failed": 0,
        "incomplete": False,
        "moved": [{"key": f"UL-{a}", "from_status": "TODO", "to_status": "IN_REVIEW"}],
        "held": [],
    }
    assert await _status(a) == "IN_REVIEW"
    (move,) = await _moves(a)
    assert move.actor_id == bob.id  # the PR author, not the lead who pressed resync
    assert move.payload_json["source"] == "github"
    assert move.payload_json["via"] == "reconcile"
    assert (move.payload_json["from"], move.payload_json["to"]) == ("TODO", "IN_REVIEW")


async def test_resync_twice_gives_no_second_status_change(
    client: AsyncClient, lead: User, lead_auth: dict, bob: User
):
    await _set(bob.id, github_login="bob-dev", github_user_id=BOB_GH)
    a = await _ticket(lead)
    await _bobs_ready_pr(a)
    await _resync(client, lead_auth, {"ticket": f"UL-{a}"})

    again = await _resync(client, lead_auth, {"ticket": f"UL-{a}"})

    assert again["tickets_checked"] == 1
    assert again["tickets_moved"] == 0
    assert again["moved"] == [] and again["held"] == []
    assert len(await _moves(a)) == 1


async def test_an_unmapped_author_is_credited_to_the_github_account(
    client: AsyncClient, lead: User, lead_auth: dict
):
    a = await _ticket(lead)
    await _pr(a, 3, author_login="stranger", author_github_id=9999)
    await _resync(client, lead_auth, {"ticket": f"UL-{a}"})
    (move,) = await _moves(a)
    async with SessionLocal() as db:
        actor = await db.get(User, move.actor_id)
        assert actor is not None and actor.is_system


async def test_a_protected_ticket_is_held_and_unchanged(
    client: AsyncClient, lead: User, lead_auth: dict
):
    b = await _ticket(lead)
    await _set_status(b, "BLOCKED", lead)
    await _pr(b, 9, state="merged", merged_at=None)  # merged into main: DONE would be due
    before = len(await _moves(b))

    body = await _resync(client, lead_auth, {"ticket": f"UL-{b}"})

    assert body["held"] == [{"key": f"UL-{b}", "status": "BLOCKED"}]
    assert body["moved"] == [] and body["tickets_moved"] == 0
    assert await _status(b) == "BLOCKED"
    assert len(await _moves(b)) == before


async def test_a_protected_ticket_already_where_its_links_point_is_not_held(
    client: AsyncClient, lead: User, lead_auth: dict
):
    d = await _ticket(lead)
    await _pr(d, 4, state="merged")
    await _set_status(d, "DONE", lead)
    body = await _resync(client, lead_auth, {"ticket": f"UL-{d}"})
    assert body["held"] == [] and body["moved"] == []


async def test_a_ticket_without_links_is_checked_and_left_alone(
    client: AsyncClient, lead: User, lead_auth: dict
):
    t = await _ticket(lead)
    body = await _resync(client, lead_auth, {"ticket": str(t)})
    assert (body["tickets_checked"], body["tickets_moved"]) == (1, 0)
    assert await _status(t) == "TODO"


async def test_resync_all_covers_open_linked_tickets_only(
    client: AsyncClient, lead: User, lead_auth: dict
):
    behind = await _ticket(lead)
    await _pr(behind, 1)
    done = await _ticket(lead)
    await _pr(done, 2)
    await _set_status(done, "DONE", lead)
    unlinked = await _ticket(lead)

    body = await _resync(client, lead_auth, {})

    assert body["tickets_checked"] == 1  # DONE and link-less tickets are out of scope
    assert body["moved"] == [
        {"key": f"UL-{behind}", "from_status": "TODO", "to_status": "IN_REVIEW"}
    ]
    assert await _status(done) == "DONE"
    assert await _status(unlinked) == "TODO"


async def test_a_member_is_forbidden_even_for_a_missing_ticket(
    client: AsyncClient, member_auth: dict
):
    for body in ({"ticket": "UL-999999"}, {"ticket": "UL-x"}, {}):
        r = await client.post(URL, json=body, headers=member_auth)
        assert r.status_code == 403, r.text
        assert r.json()["code"] == "forbidden"


async def test_a_malformed_key_is_422_and_a_missing_ticket_404(
    client: AsyncClient, lead_auth: dict
):
    r = await client.post(URL, json={"ticket": "UL-x"}, headers=lead_auth)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_ticket_key"
    r = await client.post(URL, json={"ticket": "UL-999999"}, headers=lead_auth)
    assert r.status_code == 404, r.text
    assert r.json()["code"] == "not_found"
    r = await client.post(URL, json={"ticket": "UL-" + "1" * 40}, headers=lead_auth)
    assert r.status_code == 422, r.text


async def test_resync_needs_a_session(client: AsyncClient):
    r = await client.post(URL, json={})
    assert r.status_code == 401


# ── Fetched mode: a server token refetches from GitHub ──────────────────────────────────────

TOKEN = "ghp_test_token_not_real_0123456789"
SHA = "4f48c45eed674219f476820bd9594026b36bf550"


def _when(hour: int) -> str:
    return datetime(2026, 11, 5, hour, tzinfo=UTC).isoformat().replace("+00:00", "Z")


def rest_pull(
    number: int,
    ref: str,
    *,
    state: str = "open",
    draft: bool = False,
    merged: bool = False,
    updated: int = 10,
    sha: str = SHA,
) -> dict[str, Any]:
    """A `GET /pulls/{n}` answer in the shape of the real webhook fixture's `pull_request`."""
    pull = copy.deepcopy(load_fixture("pull_request_opened_draft")["payload"]["pull_request"])
    pull.update(
        number=number,
        state="closed" if merged else state,
        draft=draft,
        merged=merged,
        merged_at=_when(updated) if merged else None,
        updated_at=_when(updated),
        title=f"PR {number}",
        body=None,
        html_url=f"https://github.com/{REPO}/pull/{number}",
        requested_reviewers=[],
    )
    pull["user"] = {"login": "bob-dev", "id": BOB_GH, "type": "User"}
    pull["head"]["ref"], pull["head"]["sha"] = ref, sha
    pull["base"]["ref"] = "main"
    for side in ("head", "base"):
        pull[side]["repo"]["full_name"] = REPO
        pull[side]["repo"]["default_branch"] = "main"
    return pull


class FakeGitHub:
    """A recording MockTransport handler serving pulls, reviews, CI and branches."""

    def __init__(self) -> None:
        self.pulls: dict[int, dict[str, Any]] = {}
        self.reviews: dict[int, list[dict[str, Any]]] = {}
        self.suites: list[dict[str, Any]] | None = []  # None: check suites answer 403
        self.statuses: list[dict[str, Any]] = []
        self.branches: set[str] = set()
        self.fail: tuple[str, int, dict[str, str]] | None = None  # (path part, status, headers)
        self.delay = 0.0
        self.paths: list[str] = []
        self.on_pull: Callable[[int], None] | None = None  # called on each `GET /pulls/{n}`
        self.before: Callable[[str], Awaitable[None]] | None = None  # awaited per request
        self.in_flight = 0
        self.max_in_flight = 0
        self.hidden_repo = False  # True: the token cannot see REPO (GitHub answers 404)

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            return await self._answer(request)
        finally:
            self.in_flight -= 1

    async def _answer(self, request: httpx.Request) -> httpx.Response:
        path = request.url.raw_path.decode().split("?", 1)[0]
        self.paths.append(path)
        assert request.headers["authorization"] == f"Bearer {TOKEN}"
        if self.before is not None:
            await self.before(path)
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.fail is not None and self.fail[0] in path:
            return httpx.Response(self.fail[1], headers=self.fail[2], json={"message": "nope"})
        if self.hidden_repo and path.startswith(f"/repos/{REPO}"):
            return httpx.Response(404, json={"message": "Not Found"})
        if path == f"/repos/{REPO}":
            return httpx.Response(200, json={"full_name": REPO})
        rest = path.removeprefix(f"/repos/{REPO}/")
        parts = rest.split("/")
        if parts == ["pulls"]:  # discovery: the open PRs, as GitHub lists them
            assert request.url.params["state"] == "open"
            return httpx.Response(
                200, json=[p for p in self.pulls.values() if p["state"] == "open"]
            )
        if parts[0] == "pulls" and len(parts) == 2 and self.on_pull is not None:
            self.on_pull(int(parts[1]))
        if parts[0] == "pulls" and len(parts) == 2:
            pull = self.pulls.get(int(parts[1]))
            return httpx.Response(200, json=pull) if pull else httpx.Response(404, json={})
        if parts[0] == "pulls" and parts[2] == "reviews":
            return httpx.Response(200, json=self.reviews.get(int(parts[1]), []))
        if parts[0] == "commits" and parts[2] == "check-suites":
            if self.suites is None:
                return httpx.Response(403, json={"message": "Resource not accessible"})
            return httpx.Response(
                200, json={"total_count": len(self.suites), "check_suites": self.suites}
            )
        if parts[0] == "commits" and parts[2] == "status":
            return httpx.Response(
                200,
                json={
                    "state": "success" if self.statuses else "pending",
                    "total_count": len(self.statuses),
                    "statuses": self.statuses,
                },
            )
        if parts[0] == "branches":
            ref = httpx.URL("http://x/" + parts[1]).path[1:]
            return (
                httpx.Response(200, json={"name": ref})
                if ref in self.branches
                else (httpx.Response(404, json={"message": "Branch not found"}))
            )
        return httpx.Response(404, json={})


@pytest.fixture
def github(monkeypatch) -> FakeGitHub:
    """A server token plus a fake GitHub behind the resync route."""
    fake = FakeGitHub()
    monkeypatch.setattr(settings, "GITHUB_TOKEN", TOKEN)
    monkeypatch.setattr(
        github_routes,
        "github_client",
        lambda: GitHubClient.maybe(settings, transport=httpx.MockTransport(fake)),
    )
    return fake


async def _mapped_bob(bob: User) -> None:
    await _set(bob.id, github_login="bob-dev", github_user_id=BOB_GH)


async def _link(ticket_id: int, number: int) -> dict[str, Any]:
    async with SessionLocal() as db:
        row = (
            await db.execute(
                select(TicketGitLink).where(
                    TicketGitLink.ticket_id == ticket_id, TicketGitLink.pr_number == number
                )
            )
        ).scalar_one()
        return {
            c: getattr(row, c) for c in ("state", "draft", "review_state", "ci_state", "source")
        }


async def test_a_pr_that_became_ready_moves_the_ticket_credited_to_its_author(
    client: AsyncClient, lead: User, lead_auth: dict, bob: User, github: FakeGitHub
):
    await _mapped_bob(bob)
    a = await _ticket(lead)
    ref = f"feat/UL-{a}-work"
    await _bobs_ready_pr(a, 7, ref=ref, draft=True, head_sha=SHA, review_state="none")
    await _set_status(a, "IN_PROGRESS", lead)
    github.pulls[7] = rest_pull(7, ref)  # GitHub now says: ready for review

    body = await _resync(client, lead_auth, {"ticket": f"UL-{a}"})

    assert body["mode"] == "fetched"
    assert body["moved"] == [
        {"key": f"UL-{a}", "from_status": "IN_PROGRESS", "to_status": "IN_REVIEW"}
    ]
    assert (body["tickets_checked"], body["tickets_moved"], body["tickets_failed"]) == (1, 1, 0)
    assert await _status(a) == "IN_REVIEW"
    move = (await _moves(a))[-1]
    assert move.actor_id == bob.id
    assert move.payload_json["via"] == "reconcile"
    assert (await _link(a, 7))["draft"] is False
    assert any(p.endswith("/pulls/7/reviews") for p in github.paths)
    assert any(p.endswith(f"/commits/{SHA}/check-suites") for p in github.paths)
    assert any(p.endswith(f"/commits/{SHA}/status") for p in github.paths)

    again = await _resync(client, lead_auth, {"ticket": f"UL-{a}"})

    assert again["mode"] == "fetched" and again["tickets_moved"] == 0
    assert [m.payload_json["to"] for m in await _moves(a)] == ["IN_PROGRESS", "IN_REVIEW"]


async def test_a_pr_closed_unmerged_moves_the_ticket_back_to_in_progress(
    client: AsyncClient, lead: User, lead_auth: dict, bob: User, github: FakeGitHub
):
    await _mapped_bob(bob)
    a = await _ticket(lead)
    ref = f"feat/UL-{a}-work"
    await _bobs_ready_pr(a, 8, ref=ref, head_sha=SHA)
    await _set_status(a, "IN_REVIEW", lead)
    github.pulls[8] = rest_pull(8, ref, state="closed")

    body = await _resync(client, lead_auth, {"ticket": f"UL-{a}"})

    assert body["moved"] == [
        {"key": f"UL-{a}", "from_status": "IN_REVIEW", "to_status": "IN_PROGRESS"}
    ]
    assert (await _link(a, 8))["state"] == "closed"


async def test_reviews_and_ci_are_refetched(
    client: AsyncClient, lead: User, lead_auth: dict, bob: User, github: FakeGitHub
):
    await _mapped_bob(bob)
    a = await _ticket(lead)
    ref = f"feat/UL-{a}-work"
    await _bobs_ready_pr(a, 5, ref=ref, head_sha=SHA, review_state="review_required")
    await _set_status(a, "IN_REVIEW", lead)
    github.pulls[5] = rest_pull(5, ref)
    review = load_fixture("pull_request_review_changes_requested")["payload"]["review"]
    github.reviews[5] = [{**review, "state": "CHANGES_REQUESTED", "submitted_at": _when(10)}]
    suite = load_fixture("check_suite_failure")["payload"]["check_suite"]
    github.suites = [{**suite, "head_sha": SHA, "updated_at": _when(10), "pull_requests": []}]

    await _resync(client, lead_auth, {"ticket": f"UL-{a}"})

    link = await _link(a, 5)
    assert link["review_state"] == "changes_requested"
    assert link["ci_state"] == "failure"


async def test_check_suites_403_keeps_the_stored_ci_state(
    client: AsyncClient, lead: User, lead_auth: dict, bob: User, github: FakeGitHub
):
    await _mapped_bob(bob)
    a = await _ticket(lead)
    ref = f"feat/UL-{a}-work"
    checks = {
        "head_sha": SHA,
        "by_app": {
            "github-actions": {"conclusion": "success", "updated_at": _when(9), "suite_id": 1}
        },
        "statuses": {},
    }
    await _bobs_ready_pr(a, 6, ref=ref, head_sha=SHA, ci_state="success", checks_json=checks)
    github.pulls[6] = rest_pull(6, ref)
    github.suites = None  # the fine-grained token may not read check suites

    body = await _resync(client, lead_auth, {"ticket": f"UL-{a}"})

    assert body["mode"] == "fetched" and body["tickets_failed"] == 0
    assert (await _link(a, 6))["ci_state"] == "success"


async def test_reconcile_replaces_a_stale_pending_ci_wholesale(
    client: AsyncClient, lead: User, lead_auth: dict, bob: User, github: FakeGitHub
):
    """WR-02: a status left `pending` (or a suite that never completed) kept the badge at
    "CI pending" for good, and reconcile could not clear it because it only folded in facts.
    With suites and statuses both readable, GitHub's answer replaces the stored CI."""
    await _mapped_bob(bob)
    a = await _ticket(lead)
    ref = f"feat/UL-{a}-work"
    stale = {
        "head_sha": SHA,
        "by_app": {},
        "statuses": {"ci/legacy": {"state": "pending", "updated_at": _when(9)}},
    }
    await _bobs_ready_pr(a, 6, ref=ref, head_sha=SHA, ci_state="pending", checks_json=stale)
    github.pulls[6] = rest_pull(6, ref)
    github.suites = [
        {  # still queued: skipped, as on the webhook path
            "id": 77,
            "status": "queued",
            "conclusion": None,
            "head_sha": SHA,
            "app": {"slug": "some-app"},
            "updated_at": _when(10),
            "pull_requests": [],
        }
    ]
    github.statuses = []  # GitHub reports no status at all now

    await _resync(client, lead_auth, {"ticket": f"UL-{a}"})

    link = await _link(a, 6)
    assert link["ci_state"] == "none"
    async with SessionLocal() as db:
        checks = (
            await db.execute(
                select(TicketGitLink.checks_json).where(
                    TicketGitLink.ticket_id == a, TicketGitLink.pr_number == 6
                )
            )
        ).scalar_one()
    assert checks == {"head_sha": SHA, "by_app": {}, "statuses": {}}

    suite = load_fixture("check_suite_failure")["payload"]["check_suite"]
    github.suites = [{**suite, "head_sha": SHA, "updated_at": _when(11), "pull_requests": []}]
    await _resync(client, lead_auth, {"ticket": f"UL-{a}"})
    assert (await _link(a, 6))["ci_state"] == "failure"
    ci = [
        e.payload_json["ci"]
        for e in await _events_of(a)
        if e.kind == "GIT_LINK" and e.payload_json["change"] == "ci_changed"
    ]
    assert ci == ["none", "failure"]


def _ci_events(events: list[ActivityEvent]) -> list[str]:
    return [
        e.payload_json["ci"]
        for e in events
        if e.kind == "GIT_LINK" and e.payload_json["change"] == "ci_changed"
    ]


async def test_a_suite_the_worker_applies_during_the_fetch_is_not_overwritten(
    client: AsyncClient, lead: User, lead_auth: dict, bob: User, github: FakeGitHub
):
    """WR-02 R2: `replace_ci` wrote GitHub's answer over the stored CI with no newest-wins
    guard. A suite still running when the resync fetched (no completed suite in the answer)
    and completing `failure` while the resync was still fetching (the worker applies it in its
    own process) was reset to `none`, with a `ci_changed: none` event, until the next night."""
    await _mapped_bob(bob)
    a = await _ticket(lead)
    ref = f"feat/UL-{a}-work"
    await _bobs_ready_pr(a, 6, ref=ref, head_sha=SHA)
    github.pulls[6] = rest_pull(6, ref)
    github.suites = []  # the suite is still running when the resync asks

    applied = False

    async def worker_applies_the_suite(path: str) -> None:
        nonlocal applied
        if applied or not path.endswith("/status"):
            return
        applied = True  # after check-suites answered, before the resync's apply phase
        fact = CiFact(
            repo=REPO,
            head_sha=SHA,
            pr_numbers=(6,),
            source="suite",
            name="github-actions",
            conclusion="failure",
            updated_at=datetime.now(UTC),
            suite_id=1,
        )
        async with SessionLocal() as db:
            await github_service.apply_ci_fact(db, fact, actor=None, delivery_id="live-suite")
            await db.commit()

    github.before = worker_applies_the_suite

    body = await _resync(client, lead_auth, {"ticket": f"UL-{a}"})

    assert applied and body["tickets_failed"] == 0
    assert (await _link(a, 6))["ci_state"] == "failure"
    assert _ci_events(await _events_of(a)) == ["failure"]  # no `none` over the live failure

    # The next resync sees GitHub's newer answer, and that one wins as before.
    suite = load_fixture("check_suite_success")["payload"]["check_suite"]
    later = datetime.now(UTC) + timedelta(seconds=1)
    github.suites = [
        {**suite, "head_sha": SHA, "updated_at": later.isoformat(), "pull_requests": []}
    ]
    github.before = None
    await _resync(client, lead_auth, {"ticket": f"UL-{a}"})
    assert (await _link(a, 6))["ci_state"] == "success"


async def test_a_new_head_seeds_only_ci_newer_than_the_fetch_so_no_superseded_ping(
    client: AsyncClient, lead: User, lead_auth: dict, bob: User, github: FakeGitHub
):
    """WR-02 R2: on a head change the snapshot seeded the new head from the stored inbox
    (failure, pinging the assignees) and `replace_ci` then overwrote it with GitHub's newer
    answer: two events and a ping for a failure GitHub had already superseded."""
    await _mapped_bob(bob)
    a = await _ticket(lead)
    ref = f"feat/UL-{a}-work"
    old_sha = "a" * 40
    old = {"head_sha": old_sha, "by_app": {}, "statuses": {}}
    await _bobs_ready_pr(a, 6, ref=ref, head_sha=old_sha, checks_json=old)
    payload = copy.deepcopy(load_fixture("check_suite_failure")["payload"])
    payload["check_suite"].update(head_sha=SHA, updated_at=_when(9), pull_requests=[])
    payload["repository"]["full_name"] = REPO
    async with SessionLocal() as db:
        db.add(
            GithubDelivery(
                delivery_id="older-failure",
                event="check_suite",
                action="completed",
                repo_full_name=REPO,
                payload_json=json.dumps(payload),
                status="done",
            )
        )
        await db.commit()
    github.pulls[6] = rest_pull(6, ref)  # pushed: head SHA, whose suite was re-run green
    suite = load_fixture("check_suite_success")["payload"]["check_suite"]
    github.suites = [{**suite, "head_sha": SHA, "updated_at": _when(11), "pull_requests": []}]

    await _resync(client, lead_auth, {"ticket": f"UL-{a}"})

    assert (await _link(a, 6))["ci_state"] == "success"
    assert _ci_events(await _events_of(a)) == ["success"]

    # Without a complete CI answer (a token that may not read suites) the seed still applies.
    b = await _ticket(lead)
    ref_b = f"feat/UL-{b}-work"
    await _bobs_ready_pr(b, 8, ref=ref_b, head_sha=old_sha, checks_json=old)
    github.pulls[8] = rest_pull(8, ref_b)
    github.suites = None
    await _resync(client, lead_auth, {"ticket": f"UL-{b}"})
    assert (await _link(b, 8))["ci_state"] == "failure"


async def test_a_deleted_branch_is_refetched_as_deleted(
    client: AsyncClient, lead: User, lead_auth: dict, github: FakeGitHub
):
    a = await _ticket(lead)
    await _branch(a, f"feat/UL-{a}-gone", author_login="bob-dev", author_github_id=BOB_GH)
    await _branch(a, f"feat/UL-{a}-kept")
    github.branches = {f"feat/UL-{a}-kept"}

    body = await _resync(client, lead_auth, {"ticket": f"UL-{a}"})

    assert body["mode"] == "fetched"
    assert any(p.endswith("/branches/feat%2FUL-" + f"{a}-gone") for p in github.paths)
    async with SessionLocal() as db:
        rows = await db.execute(
            select(TicketGitLink.ref, TicketGitLink.state).where(
                TicketGitLink.ticket_id == a, TicketGitLink.kind == "branch"
            )
        )
        states = dict(rows.all())
    assert states == {f"feat/UL-{a}-gone": "closed", f"feat/UL-{a}-kept": "open"}


async def _branch_states(ticket_id: int) -> dict[str, str]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(TicketGitLink.ref, TicketGitLink.state).where(
                TicketGitLink.ticket_id == ticket_id, TicketGitLink.kind == "branch"
            )
        )
        return dict(rows.all())


async def test_branches_of_a_repo_the_token_cannot_see_are_not_marked_deleted(
    client: AsyncClient, lead: User, lead_auth: dict, github: FakeGitHub
):
    """WR-05: GitHub answers 404 for a branch both when it was deleted and when the repository
    is not visible to a fine-grained token scoped to other repositories. The repository is
    checked (once) before a 404 counts as a deletion."""
    a = await _ticket(lead)
    await _branch(a, f"feat/UL-{a}-live", author_login="bob-dev", author_github_id=BOB_GH)
    await _branch(a, f"feat/UL-{a}-also-live")
    github.hidden_repo = True

    body = await _resync(client, lead_auth, {"ticket": f"UL-{a}"})

    assert (body["mode"], body["tickets_failed"]) == ("fetched", 0)
    assert await _branch_states(a) == {
        f"feat/UL-{a}-live": "open",
        f"feat/UL-{a}-also-live": "open",
    }
    assert github.paths.count(f"/repos/{REPO}") == 1  # asked once per run, not per branch

    # Visible again: a real 404 is a deletion, as before.
    github.hidden_repo = False
    await _resync(client, lead_auth, {"ticket": f"UL-{a}"})
    assert set((await _branch_states(a)).values()) == {"closed"}


async def test_a_deleted_pr_is_skipped_and_the_ticket_still_reconciles(
    client: AsyncClient, lead: User, lead_auth: dict, bob: User, github: FakeGitHub
):
    """WR-05: one linked PR that GitHub no longer shows (deleted, transferred, not visible)
    used to fail the whole ticket, so a one-ticket resync answered 502 for good."""
    await _mapped_bob(bob)
    a = await _ticket(lead)
    await _bobs_ready_pr(a, 7, ref=f"feat/UL-{a}-w", draft=True, head_sha=SHA)
    await _bobs_ready_pr(a, 9, ref=f"feat/UL-{a}-gone", draft=True, head_sha=SHA)
    await _set_status(a, "IN_PROGRESS", lead)
    github.pulls[7] = rest_pull(7, f"feat/UL-{a}-w")  # ready now; PR 9 answers 404
    gone_before = await _link(a, 9)

    body = await _resync(client, lead_auth, {"ticket": f"UL-{a}"})

    assert (body["tickets_checked"], body["tickets_failed"]) == (1, 0)
    assert body["moved"] == [
        {"key": f"UL-{a}", "from_status": "IN_PROGRESS", "to_status": "IN_REVIEW"}
    ]
    assert await _link(a, 9) == gone_before  # the stored snapshot is kept


@pytest.mark.parametrize("missing", ["/reviews", "/check-suites", "/status"])
async def test_a_404_from_a_side_call_keeps_the_fresh_pr_state(
    client: AsyncClient,
    lead: User,
    lead_auth: dict,
    bob: User,
    github: FakeGitHub,
    missing: str,
):
    """IN-02 R2: the `GitHubNotFound` catch wrapped all four calls, so a 404 from reviews,
    check suites or the combined status (a head commit GitHub no longer resolves) threw the
    fresh PR away and a merge never applied through reconcile. Only a 404 for the PR itself
    skips it now; otherwise the PR applies and the stored CI stays (no complete CI answer)."""
    await _mapped_bob(bob)
    a = await _ticket(lead)
    ref = f"feat/UL-{a}-work"
    checks = {
        "head_sha": SHA,
        "by_app": {
            "github-actions": {"conclusion": "success", "updated_at": _when(9), "suite_id": 1}
        },
        "statuses": {},
    }
    await _bobs_ready_pr(a, 7, ref=ref, head_sha=SHA, ci_state="success", checks_json=checks)
    await _set_status(a, "IN_REVIEW", lead)
    github.pulls[7] = rest_pull(7, ref, merged=True, updated=11)
    suite = load_fixture("check_suite_success")["payload"]["check_suite"]
    github.suites = [{**suite, "head_sha": SHA, "updated_at": _when(9), "pull_requests": []}]
    github.fail = (missing, 404, {})

    body = await _resync(client, lead_auth, {"ticket": f"UL-{a}"})

    assert (body["tickets_checked"], body["tickets_failed"]) == (1, 0)
    assert any(p.endswith(missing) for p in github.paths)
    link = await _link(a, 7)
    assert (link["state"], link["ci_state"]) == ("merged", "success")
    assert await _status(a) == "DONE"


@pytest.mark.parametrize(("answer", "visible"), [(200, True), (404, False), (410, False)])
async def test_repo_visible(answer: int, visible: bool):
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        return httpx.Response(answer, json={})

    gh = GitHubClient(TOKEN, transport=httpx.MockTransport(handler))
    try:
        assert await gh.repo_visible(REPO) is visible
    finally:
        await gh.aclose()
    assert seen == [f"/repos/{REPO}"]


async def test_repo_visible_raises_for_a_rejected_token():
    from src.integrations.github_client import GitHubTokenRejected, InvalidRepoError

    gh = GitHubClient(TOKEN, transport=httpx.MockTransport(lambda r: httpx.Response(401, json={})))
    try:
        with pytest.raises(GitHubTokenRejected):
            await gh.repo_visible(REPO)
        with pytest.raises(InvalidRepoError):
            await gh.repo_visible("../evil")
    finally:
        await gh.aclose()


@pytest.mark.parametrize(
    ("fail", "code"),
    [
        (("pulls", 401, {}), "github_token_rejected"),
        (("pulls", 500, {}), "github_unavailable"),
        (("pulls", 429, {}), "github_rate_limited"),
        (("pulls", 403, {"x-ratelimit-remaining": "0"}), "github_rate_limited"),
        (("/reviews", 502, {}), "github_unavailable"),
    ],
)
async def test_a_github_error_is_a_502_with_a_stable_code_and_changes_nothing(
    client: AsyncClient,
    lead: User,
    lead_auth: dict,
    bob: User,
    github: FakeGitHub,
    fail: tuple[str, int, dict[str, str]],
    code: str,
):
    await _mapped_bob(bob)
    a = await _ticket(lead)
    ref = f"feat/UL-{a}-work"
    await _bobs_ready_pr(a, 7, ref=ref, draft=True, head_sha=SHA)
    await _set_status(a, "IN_PROGRESS", lead)
    github.pulls[7] = rest_pull(7, ref)
    github.fail = fail
    before = len(await _moves(a))

    r = await client.post(URL, json={"ticket": f"UL-{a}"}, headers=lead_auth)

    assert r.status_code == 502, r.text
    assert r.json()["code"] == code
    assert TOKEN not in r.text and "nope" not in r.text
    assert await _status(a) == "IN_PROGRESS"
    assert (await _link(a, 7))["draft"] is True
    assert len(await _moves(a)) == before


@pytest.mark.parametrize(
    "fail",
    [("/pulls/2", 500, {}), ("/pulls/2", 429, {}), ("/pulls/2", 403, {"retry-after": "60"})],
)
async def test_resync_all_counts_a_failed_ticket_and_moves_the_rest(
    client: AsyncClient,
    lead: User,
    lead_auth: dict,
    bob: User,
    github: FakeGitHub,
    fail: tuple[str, int, dict[str, str]],
):
    await _mapped_bob(bob)
    ok = await _ticket(lead)
    broken = await _ticket(lead)
    await _bobs_ready_pr(ok, 1, ref=f"feat/UL-{ok}-a", draft=True, head_sha=SHA)
    await _bobs_ready_pr(broken, 2, ref=f"feat/UL-{broken}-b", draft=True, head_sha=SHA)
    github.pulls[1] = rest_pull(1, f"feat/UL-{ok}-a")
    github.fail = fail

    body = await _resync(client, lead_auth, {})

    assert body["mode"] == "fetched"
    assert (body["tickets_checked"], body["tickets_failed"]) == (1, 1)
    assert [m["key"] for m in body["moved"]] == [f"UL-{ok}"]
    assert await _status(broken) == "TODO"


async def test_resync_all_with_a_rejected_token_changes_nothing(
    client: AsyncClient, lead: User, lead_auth: dict, github: FakeGitHub
):
    a = await _ticket(lead)
    await _bobs_ready_pr(a, 1, ref=f"feat/UL-{a}-a", head_sha=SHA)
    github.fail = ("/repos/", 401, {})

    r = await client.post(URL, json={}, headers=lead_auth)

    assert r.status_code == 502 and r.json()["code"] == "github_token_rejected"
    assert await _status(a) == "TODO"


async def test_fetch_pr_reads_one_pull_into_a_snapshot():
    from src.worker import runners

    fake = FakeGitHub()
    fake.pulls[3] = rest_pull(3, "feat/UL-3-x", draft=True)
    client = GitHubClient(TOKEN, transport=httpx.MockTransport(fake))
    try:
        snap = await runners.fetch_pr(client, REPO, 3)
    finally:
        await client.aclose()
    assert (snap.repo, snap.number, snap.state, snap.draft) == (REPO, 3, "open", True)
    assert snap.author.github_id == BOB_GH
    fake.pulls.clear()
    client = GitHubClient(TOKEN, transport=httpx.MockTransport(fake))
    try:
        with pytest.raises(GitHubNotFound) as gone:
            await runners.fetch_pr(client, REPO, 3)
        assert gone.value.code == "github_unavailable"
    finally:
        await client.aclose()


async def test_no_transaction_is_open_while_github_is_slow(file_db):
    """Pitfall 8: while the fake GitHub sleeps 3 s, another session's write commits at once."""
    from src.worker import runners

    first, second = file_db
    async with first() as db:
        lead = User(
            username="lead",
            name="Lead",
            role="lead",
            password_hash="!",
            is_active=True,
            must_change_password=False,
        )
        db.add(lead)
        await db.flush()
        ticket = await ticket_service.create_ticket(
            db,
            actor=lead,
            title="slow",
            body_md="",
            area="BACKEND",
            status="TODO",
            priority="MEDIUM",
            type="TASK",
            assignees=[],
            labels=[],
            due_date=None,
        )
        ref = f"feat/UL-{ticket.id}-slow"
        db.add(
            TicketGitLink(
                ticket_id=ticket.id,
                repo_full_name=REPO,
                kind="pr",
                pr_number=4,
                ref=ref,
                state="open",
                draft=True,
                base_ref="main",
                default_branch="main",
                drives=True,
                head_sha=SHA,
                author_login="bob-dev",
                author_github_id=BOB_GH,
            )
        )
        await db.commit()
        ticket_id = ticket.id

    fake = FakeGitHub()
    fake.pulls[4] = rest_pull(4, ref)
    fake.delay = 3.0
    client = GitHubClient(TOKEN, transport=httpx.MockTransport(fake))
    try:
        task = asyncio.create_task(
            runners.reconcile(first, actor=lead, ticket_ref=ticket_id, client=client)
        )
        await asyncio.sleep(0.5)  # the runner is now waiting on GitHub
        assert not task.done()
        started = time.monotonic()
        async with second() as db:
            await db.execute(update(User).where(User.id == lead.id).values(name="Lead 2"))
            await db.commit()
        assert time.monotonic() - started < 1.0
        result = await task
    finally:
        await client.aclose()
    assert result.mode == "fetched"
    assert result.tickets_moved == 1


# ── Resync all: discovery, budget, concurrency (04-12) ────────────────────────────────────


async def test_resync_all_links_an_open_pr_whose_delivery_was_lost(
    client: AsyncClient, lead: User, lead_auth: dict, bob: User, github: FakeGitHub
):
    await _mapped_bob(bob)
    a = await _ticket(lead)
    b = await _ticket(lead)
    c = await _ticket(lead)  # no link at all: PR #20's `opened` delivery never arrived
    done = await _ticket(lead)
    await _bobs_ready_pr(a, 1, ref=f"feat/UL-{a}-a", draft=True, head_sha=SHA)
    await _bobs_ready_pr(b, 2, ref=f"feat/UL-{b}-b", draft=True, head_sha=SHA)
    await _bobs_ready_pr(done, 4, ref=f"feat/UL-{done}-d", state="merged", head_sha=SHA)
    await _set_status(done, "DONE", lead)
    github.pulls[1] = rest_pull(1, f"feat/UL-{a}-a", draft=True)
    github.pulls[2] = rest_pull(2, f"feat/UL-{b}-b", draft=True)
    github.pulls[4] = rest_pull(4, f"feat/UL-{done}-d", merged=True)
    github.pulls[20] = rest_pull(20, "chore/cleanup")
    github.pulls[20]["title"] = f"UL-{c} fix"

    body = await _resync(client, lead_auth, {})

    assert body["mode"] == "fetched"
    assert (body["tickets_checked"], body["tickets_failed"], body["incomplete"]) == (3, 0, False)
    assert {m["key"]: m["to_status"] for m in body["moved"]} == {
        f"UL-{a}": "IN_PROGRESS",
        f"UL-{b}": "IN_PROGRESS",
        f"UL-{c}": "IN_REVIEW",
    }
    assert f"/repos/{REPO}/pulls" in github.paths
    assert not any(p.endswith("/pulls/4") for p in github.paths)  # DONE is not checked
    assert not any(p.endswith("/pulls/20") for p in github.paths)  # the list answer is enough
    link = await _link(c, 20)
    assert (link["state"], link["draft"], link["source"]) == ("open", False, "reconcile")
    (move,) = await _moves(c)
    assert move.actor_id == bob.id and move.payload_json["via"] == "reconcile"
    assert await _status(done) == "DONE"

    again = await _resync(client, lead_auth, {})

    assert again["tickets_moved"] == 0 and again["tickets_checked"] == 3


async def test_discovery_trouble_skips_the_listing_and_keeps_the_tickets(
    client: AsyncClient, lead: User, lead_auth: dict, bob: User, github: FakeGitHub
):
    await _mapped_bob(bob)
    a = await _ticket(lead)
    await _bobs_ready_pr(a, 1, ref=f"feat/UL-{a}-a", draft=True, head_sha=SHA)
    github.pulls[1] = rest_pull(1, f"feat/UL-{a}-a")

    original = github._answer

    async def listing_fails(request: httpx.Request) -> httpx.Response:
        if request.url.raw_path.decode().split("?", 1)[0] == f"/repos/{REPO}/pulls":
            return httpx.Response(503, json={"message": "nope"})
        return await original(request)

    github._answer = listing_fails  # type: ignore[method-assign]

    body = await _resync(client, lead_auth, {})

    assert (body["tickets_checked"], body["tickets_failed"]) == (1, 0)
    assert [m["key"] for m in body["moved"]] == [f"UL-{a}"]


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


async def _three_drafts(lead: User, github: FakeGitHub) -> list[int]:
    ids = []
    for n in (1, 2, 3):
        t = await _ticket(lead)
        await _bobs_ready_pr(t, n, ref=f"feat/UL-{t}-w", draft=True, head_sha=SHA)
        github.pulls[n] = rest_pull(n, f"feat/UL-{t}-w")  # ready now: IN_REVIEW is due
        ids.append(t)
    return ids


async def test_the_budget_stops_starting_tickets_and_says_incomplete(lead: User, bob: User):
    from src.worker import runners

    await _mapped_bob(bob)
    fake, clock = FakeGitHub(), FakeClock()
    first, second, third = await _three_drafts(lead, fake)

    def slow(_number: int) -> None:
        clock.now += 15.0  # every ticket takes 15 s on this GitHub

    fake.on_pull = slow
    gh = GitHubClient(TOKEN, transport=httpx.MockTransport(fake))
    try:
        result = await runners.reconcile(
            SessionLocal,
            actor=lead,
            ticket_ref=None,
            client=gh,
            budget_seconds=40.0,
            concurrency=1,
            clock=clock,
        )
    finally:
        await gh.aclose()

    assert result.incomplete is True
    assert (result.tickets_checked, result.tickets_moved, result.tickets_failed) == (2, 2, 0)
    assert await _status(first) == "IN_REVIEW" and await _status(second) == "IN_REVIEW"
    assert await _status(third) == "TODO"
    assert not any(p.endswith("/pulls/3") for p in fake.paths)  # never started


async def test_a_generous_budget_checks_everything(lead: User, bob: User):
    from src.worker import runners

    await _mapped_bob(bob)
    fake, clock = FakeGitHub(), FakeClock()
    await _three_drafts(lead, fake)
    fake.on_pull = lambda _n: setattr(clock, "now", clock.now + 15.0)
    gh = GitHubClient(TOKEN, transport=httpx.MockTransport(fake))
    try:
        result = await runners.reconcile(
            SessionLocal, actor=lead, ticket_ref=None, client=gh, budget_seconds=600, clock=clock
        )
    finally:
        await gh.aclose()
    assert (result.incomplete, result.tickets_checked, result.tickets_moved) == (False, 3, 3)


async def test_at_most_four_requests_are_in_flight(lead: User, bob: User):
    from src.worker import runners

    await _mapped_bob(bob)
    fake = FakeGitHub()
    for n in range(1, 8):
        t = await _ticket(lead)
        await _bobs_ready_pr(t, n, ref=f"feat/UL-{t}-w", draft=True, head_sha=SHA)
        github_pull = rest_pull(n, f"feat/UL-{t}-w")
        fake.pulls[n] = github_pull
    fake.delay = 0.02
    gh = GitHubClient(TOKEN, transport=httpx.MockTransport(fake))
    try:
        result = await runners.reconcile(
            SessionLocal, actor=lead, ticket_ref=None, client=gh, concurrency=4
        )
    finally:
        await gh.aclose()
    assert result.tickets_checked == 7 and result.tickets_failed == 0
    assert fake.max_in_flight == 4


def test_a_ticket_counts_once_however_many_units_touch_it():
    from src.services.github_service import TicketOutcome
    from src.worker.runners import ReconcileResult

    result = ReconcileResult(mode="fetched")
    result.record(TicketOutcome(ticket_id=1, key="UL-1", held="BLOCKED"))
    result.record(TicketOutcome(ticket_id=2, key="UL-2", moved=("TODO", "IN_PROGRESS")))
    result.record(TicketOutcome(ticket_id=2, key="UL-2", moved=("IN_PROGRESS", "IN_REVIEW")))
    result.record(TicketOutcome(ticket_id=1, key="UL-1", held="BLOCKED"))
    result.record(TicketOutcome(ticket_id=3, key="UL-3"))
    assert (result.tickets_checked, result.tickets_moved) == (3, 1)
    assert [o.moved for o in result.moved] == [("TODO", "IN_REVIEW")]
    assert [o.key for o in result.held] == ["UL-1"]


# ── The nightly job `github_reconcile` (D-22, RESEARCH Pattern 7) ─────────────────────────

# 2026-11-11 03:00 MSK is 00:00 UTC.
NIGHT_DUE = datetime(2026, 11, 11, 0, 0, tzinfo=UTC)
NIGHT_BEFORE = datetime(2026, 11, 10, 23, 59, tzinfo=UTC)


async def _night(now: datetime, gh: GitHubClient | None) -> list:
    from src.worker import scheduler

    from .test_reports import _travel

    with _travel(now):
        outcomes = await scheduler.run_due(SessionLocal, now=now, client=gh, stop=asyncio.Event())
    return [o for o in outcomes if o.job == "github_reconcile"]


async def _night_runs() -> list[tuple[str, str, int, str | None]]:
    from src.models import ScheduledRun

    async with SessionLocal() as db:
        rows = await db.execute(
            select(
                ScheduledRun.period_key,
                ScheduledRun.status,
                ScheduledRun.attempts,
                ScheduledRun.error,
            )
            .where(ScheduledRun.job == "github_reconcile")
            .order_by(ScheduledRun.id)
        )
        return [tuple(r) for r in rows.all()]


@pytest.fixture
async def night_gh(monkeypatch):
    monkeypatch.setattr(settings, "GITHUB_TOKEN", TOKEN)
    monkeypatch.setattr(settings, "GITHUB_HOOK_ID", "")
    fake = FakeGitHub()
    gh = GitHubClient(TOKEN, transport=httpx.MockTransport(fake))
    yield fake, gh
    await gh.aclose()


async def test_the_nightly_reconcile_is_not_due_without_a_token(lead: User):
    assert await _night(NIGHT_DUE, None) == []
    assert await _night_runs() == []


async def test_the_nightly_reconcile_runs_once_a_night_after_three(lead: User, bob: User, night_gh):
    fake, gh = night_gh
    await _mapped_bob(bob)
    a = await _ticket(lead)
    await _bobs_ready_pr(a, 7, ref=f"feat/UL-{a}-w", draft=True, head_sha=SHA)
    fake.pulls[7] = rest_pull(7, f"feat/UL-{a}-w")
    seen: list[list] = []

    async def peek(path: str) -> None:  # GitHub is being called: the claim is already committed
        if path.endswith("/pulls/7"):
            seen.append(await _night_runs())

    fake.before = peek

    assert await _night(NIGHT_BEFORE, gh) == []
    (outcome,) = await _night(NIGHT_DUE, gh)

    assert (outcome.period_key, outcome.status) == ("2026-11-11", "done")
    assert seen == [[("2026-11-11", "running", 1, None)]]
    assert await _night_runs() == [("2026-11-11", "done", 1, None)]
    assert await _status(a) == "IN_REVIEW"
    (move,) = await _moves(a)
    assert move.actor_id == bob.id and move.payload_json["via"] == "reconcile"
    assert await _night(NIGHT_DUE + timedelta(hours=5), gh) == []


async def test_a_crashed_nightly_run_is_reclaimed_after_thirty_minutes(lead: User, night_gh):
    from src.models import ScheduledRun

    _fake, gh = night_gh
    async with SessionLocal() as db:
        db.add(
            ScheduledRun(
                job="github_reconcile",
                period_key="2026-11-11",
                status="running",
                attempts=1,
                started_at=NIGHT_DUE,
            )
        )
        await db.commit()

    assert await _night(NIGHT_DUE + timedelta(minutes=10), gh) == []  # may still be running
    (outcome,) = await _night(NIGHT_DUE + timedelta(minutes=31), gh)

    assert outcome.status == "done"
    assert await _night_runs() == [("2026-11-11", "done", 2, None)]


async def test_sigterm_interrupts_the_nightly_reconcile_and_the_next_worker_retries(
    lead: User, bob: User, night_gh
):
    """WR-06: SIGTERM while GitHub is slow cancels the fetch at once (well inside Docker's 30 s
    grace period), writes no ticket, and leaves a `failed` row the next worker retries after
    RETRY_AFTER instead of a `running` row it would wait 30 minutes for."""
    from src.worker import scheduler

    from .test_reports import _travel

    fake, gh = night_gh
    await _mapped_bob(bob)
    a = await _ticket(lead)
    await _bobs_ready_pr(a, 7, ref=f"feat/UL-{a}-w", draft=True, head_sha=SHA)
    fake.pulls[7] = rest_pull(7, f"feat/UL-{a}-w")
    before = await _status(a)
    stop = asyncio.Event()

    async def hang(path: str) -> None:
        if path.endswith("/pulls/7"):
            stop.set()  # SIGTERM arrives while this request is in flight
            await asyncio.sleep(3600)

    fake.before = hang
    with _travel(NIGHT_DUE):
        outcomes = await asyncio.wait_for(
            scheduler.run_due(SessionLocal, now=NIGHT_DUE, client=gh, stop=stop), timeout=5
        )
    (outcome,) = [o for o in outcomes if o.job == "github_reconcile"]
    assert outcome.status == "failed"
    assert outcome.error is not None and outcome.error.startswith("Interrupted")
    assert await _night_runs() == [("2026-11-11", "failed", 1, outcome.error)]
    assert await _status(a) == before

    fake.before = None
    (again,) = await _night(NIGHT_DUE + timedelta(minutes=2), gh)
    assert again.status == "done"
    assert await _night_runs() == [("2026-11-11", "done", 2, None)]
    assert await _status(a) == "IN_REVIEW"


async def test_stop_between_ticket_writes_keeps_the_written_ones(lead: User, bob: User, night_gh):
    """WR-06: `stop` is checked before each per-ticket write; tickets already committed stay."""
    from src.services import github_service
    from src.worker import runners

    fake, gh = night_gh
    await _mapped_bob(bob)
    a = await _ticket(lead)
    b = await _ticket(lead)
    await _bobs_ready_pr(a, 7, ref=f"feat/UL-{a}-w", draft=True, head_sha=SHA)
    await _bobs_ready_pr(b, 8, ref=f"feat/UL-{b}-w", draft=True, head_sha=SHA)
    fake.pulls[7] = rest_pull(7, f"feat/UL-{a}-w")
    fake.pulls[8] = rest_pull(8, f"feat/UL-{b}-w")
    stop = asyncio.Event()
    real = github_service.apply_reconciled

    async def then_sigterm(db, **kwargs):
        outcome = await real(db, **kwargs)
        stop.set()
        return outcome

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(github_service, "apply_reconciled", then_sigterm)
        with pytest.raises(runners.Interrupted):
            await runners.reconcile(SessionLocal, actor=lead, ticket_ref=None, client=gh, stop=stop)
    assert sorted([await _status(a), await _status(b)]).count("IN_REVIEW") == 1


async def test_a_failed_nightly_run_records_the_code_never_the_token(lead: User, night_gh):
    fake, gh = night_gh
    a = await _ticket(lead)
    await _bobs_ready_pr(a, 1, ref=f"feat/UL-{a}-a", head_sha=SHA)
    fake.fail = ("/repos/", 401, {})

    (outcome,) = await _night(NIGHT_DUE, gh)

    assert outcome.status == "failed"
    ((period, status, attempts, error),) = await _night_runs()
    assert (period, status, attempts) == ("2026-11-11", "failed", 1)
    assert "github_token_rejected" in error and TOKEN not in error and "nope" not in error
    assert await _status(a) == "TODO"

    # Retried no sooner than a minute later, with one more attempt.
    fake.fail = None
    (again,) = await _night(NIGHT_DUE + timedelta(minutes=2), gh)
    assert again.status == "done"
    assert (await _night_runs())[0][1:3] == ("done", 2)
