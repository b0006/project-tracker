"""Every handled GitHub event, end to end through the signed receiver and the worker tick
(GH-03, GH-04, GH-01 ordering; D-10, D-12..D-15, D-17; Edge rows 4 and 9).

The whole sandbox sequence (RESEARCH Event matrix) is replayed in arrival order and in three
seeded shuffles: the PR and branch snapshots and the ticket statuses end the same, each status
transition happens once, and replaying the whole set again changes nothing. Each run gets its own
tickets and its own repository name, so runs never see each other's links.

Also the GIT_LINK rules: one event per real change (linked, unlinked, revert_linked,
review_changed, ci_changed), none for a repeat, and only a review turning `changes_requested` or
CI turning `failure` notifies, exactly the assignees, with reason `blocked_on_you` (D-07).
"""

from __future__ import annotations

import asyncio
import copy
import random
import re
import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from src.core.config import settings
from src.core.db import SessionLocal
from src.models import (
    ActivityEvent,
    GithubDelivery,
    GithubUnmappedAccount,
    Notification,
    Ticket,
    TicketGitLink,
    User,
    Watcher,
)
from src.services import ticket_service, user_service
from src.worker import loop

from .conftest import _mk_user
from .github_helpers import (  # noqa: F401  (webhook_secret is a fixture)
    URL,
    load_fixture,
    signed,
    webhook_secret,
)

pytestmark = pytest.mark.usefixtures("webhook_secret", "heartbeat")

SANDBOX_REPO = "tracker-webhook-sandbox"

# Every delivery of the sandbox run, in arrival order (noise included: ping and check_run are
# stored ignored).
SANDBOX = [
    "ping",
    "push_main_ci_workflow",
    "push_branch_created",
    "create_branch",
    "create_branch_multi_2",
    "create_branch_multi_4",
    "create_branch_multi_5",
    "create_branch_multi_3",
    "push_branch_created_no_commits",
    "push_branch_created_multi_2",
    "push_branch_created_multi_4",
    "push_branch_created_multi_5",
    "pull_request_opened_draft",
    "check_run_created",
    "pull_request_ready_for_review",
    "check_suite_success",
    "pull_request_converted_to_draft",
    "pull_request_ready_for_review_again",
    "push_forced",
    "pull_request_synchronize",
    "pull_request_edited_title",
    "pull_request_review_commented",
    "check_suite_success_after_sync",
    "push_default_branch_squash",
    "pull_request_closed_merged",
    "delete_branch",
    "push_branch_deleted",
    "create_revert_branch",
    "push_revert_branch",
    "pull_request_opened_revert",
    "create_branch_failci",
    "push_branch_failci",
    "pull_request_opened_lowercase_title",
    "check_suite_success_revert",
    "check_suite_failure",
    "pull_request_closed_unmerged",
    "push_branch_deleted_multi_2",
    "delete_branch_multi_2",
    "create_branch_into_develop",
    "push_branch_into_develop",
    "push_develop_created",
    "create_develop",
    "pull_request_opened_into_develop",
    "push_develop_merge",
    "pull_request_closed_merged_develop",
    "check_suite_success_no_prs",
    "pull_request_reopened",
    "check_suite_failure_reopened",
]

# Where each sandbox key ends (D-15, D-16).
EXPECTED_STATUSES = {
    1: "DONE",  # branch + title of PR #1, merged into main
    2: "IN_PROGRESS",  # branch pushed, then deleted: never back
    3: "IN_PROGRESS",
    4: "IN_PROGRESS",
    5: "IN_PROGRESS",
    6: "DONE",  # "closes UL-6" in PR #1's body
    7: "TODO",  # "see UL-7": link only
    8: "DONE",  # added to PR #1's title by the edit
    9: "IN_REVIEW",  # "ul-9" in PR #3's title: closed unmerged, then reopened
    10: "IN_REVIEW",  # "Fixes: UL-10" in PR #3's body
    11: "IN_REVIEW",  # PR #4 merged into develop: never DONE
}

_KEY_RE = re.compile(r"\b(UL)-(\d+)\b", re.IGNORECASE)


@pytest.fixture
def heartbeat(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "WORKER_HEARTBEAT_PATH", str(tmp_path / "worker.heartbeat"))


# Phase 8: assigning someone else needs a sub-lead or a lead (D-01). Alice reports the tickets
# and assigns teammates in this module's setup, so here she is a sub-lead (same name).
@pytest.fixture
async def alice(_truncate) -> User:
    return await _mk_user("alice", "Alice", can_assign=True)


# ── Helpers ─────────────────────────────────────────────────────────────────────────────────


async def _ticket(
    reporter: User, *, status: str = "TODO", title: str = "work", assignees: list[int] = ()
) -> int:
    async with SessionLocal() as db:
        actor = await db.get(User, reporter.id)
        t = await ticket_service.create_ticket(
            db,
            actor=actor,
            title=title,
            body_md="",
            area="BACKEND",
            status=status,
            priority="MEDIUM",
            type="TASK",
            assignees=list(assignees),
            labels=[],
            due_date=None,
        )
        await db.commit()
        return t.id


def _rename(value: Any, repo: str) -> Any:
    if isinstance(value, str):
        return value.replace(SANDBOX_REPO, repo)
    if isinstance(value, list):
        return [_rename(v, repo) for v in value]
    if isinstance(value, dict):
        return {k: _rename(v, repo) for k, v in value.items()}
    return value


def _fixture(name: str, keys: dict[int, int], repo: str = SANDBOX_REPO) -> dict:
    fixture = load_fixture(name, keys=keys)
    return _rename(fixture, repo) if repo != SANDBOX_REPO else fixture


async def _tick() -> None:
    await loop.tick(
        now=datetime.now(UTC), session_factory=SessionLocal, client=None, stop=asyncio.Event()
    )


async def _pending() -> int:
    async with SessionLocal() as db:
        return (
            await db.execute(
                select(func.count())
                .select_from(GithubDelivery)
                .where(GithubDelivery.status == "pending")
            )
        ).scalar_one()


async def _post(client: AsyncClient, fixture: dict, guid: str) -> None:
    raw, headers = signed(fixture, guid=guid)
    r = await client.post(URL, content=raw, headers=headers)
    assert r.status_code == 202 and r.json()["status"] in {"queued", "ignored"}, r.text


async def _drain() -> None:
    for _ in range(5):
        await _tick()
        if await _pending() == 0:
            return
    raise AssertionError("the inbox did not drain")


async def deliver(client: AsyncClient, name: str, keys: dict[int, int], **kw) -> dict:
    """Post one fixture (fresh guid unless given) and run the worker once."""
    repo = kw.pop("repo", SANDBOX_REPO)
    fixture = kw.pop("fixture", None) or _fixture(name, keys, repo)
    await _post(client, fixture, kw.pop("guid", None) or str(uuid.uuid4()))
    await _drain()
    return fixture


async def _replay(
    client: AsyncClient, names: list[str], keys: dict[int, int], repo: str, salt: str
):
    for name in names:
        guid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{repo}/{salt}/{name}"))
        await _post(client, _fixture(name, keys, repo), guid)
    await _drain()


def _unmap(text: str | None, inverse: dict[int, int]) -> str | None:
    if text is None:
        return None
    return _KEY_RE.sub(
        lambda m: f"{m[1]}-{inverse[int(m[2])]}" if int(m[2]) in inverse else m[0], text
    )


async def _links(ticket_ids: list[int]) -> list[TicketGitLink]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(TicketGitLink)
            .where(TicketGitLink.ticket_id.in_(ticket_ids))
            .order_by(TicketGitLink.id)
        )
        return list(rows.scalars())


async def _snapshot(keys: dict[int, int], *, full: bool = False) -> list[tuple]:
    """The PR and branch dimensions of every link of the run's tickets, keyed by sandbox key
    (ids and the repository name normalised away). `full` adds the CI and review dimensions."""
    inverse = {v: k for k, v in keys.items()}
    out = []
    for r in await _links(list(keys.values())):
        row: tuple = (
            inverse[r.ticket_id],
            r.kind,
            r.pr_number,
            _unmap(r.ref, inverse),
            _unmap(r.title, inverse),
            r.state,
            r.draft,
            r.drives,
            r.is_revert,
            r.base_ref,
            r.head_sha,
            r.merged_at,
        )
        if full:
            row += (r.ci_state, r.review_state, r.checks_json, r.reviews_json)
        out.append(row)
    return sorted(out, key=repr)


async def _statuses(keys: dict[int, int]) -> dict[int, str]:
    async with SessionLocal() as db:
        return {k: (await db.get(Ticket, tid)).status for k, tid in keys.items()}


async def _events(ticket_id: int, kind: str) -> list[ActivityEvent]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(ActivityEvent)
            .where(ActivityEvent.ticket_id == ticket_id, ActivityEvent.kind == kind)
            .order_by(ActivityEvent.id)
        )
        return list(rows.scalars())


async def _event_count(ticket_ids: list[int]) -> int:
    async with SessionLocal() as db:
        return (
            await db.execute(
                select(func.count())
                .select_from(ActivityEvent)
                .where(
                    ActivityEvent.ticket_id.in_(ticket_ids),
                    ActivityEvent.kind.in_(["STATUS_CHANGE", "GIT_LINK", "CLOSE", "REOPEN"]),
                )
            )
        ).scalar_one()


async def _notified(event_id: int) -> dict[int, str]:
    async with SessionLocal() as db:
        rows = await db.execute(select(Notification).where(Notification.event_id == event_id))
        return {n.user_id: n.reason for n in rows.scalars()}


async def _ci_history(keys: dict[int, int]) -> tuple[list[tuple], dict[tuple, str], int]:
    """The `ci_changed` GIT_LINK history of the run's tickets, keyed by sandbox key and PR: the
    distinct states written, the newest one, and how many notifications the GIT_LINK events
    wrote (WR-01 R2: the timeline and the D-17 failure ping, not only the stored link, must not
    depend on delivery order).

    Distinct, not counted: a run whose first PR delivery is already the merged one never sees
    the PR's earlier heads, so it legitimately writes fewer events for the same final state.
    The exact per-order count is pinned by `test_a_push_that_fails_again_pings_in_either_..`."""
    inverse = {v: k for k, v in keys.items()}
    async with SessionLocal() as db:
        events = list(
            (
                await db.execute(
                    select(ActivityEvent)
                    .where(
                        ActivityEvent.ticket_id.in_(list(keys.values())),
                        ActivityEvent.kind == "GIT_LINK",
                    )
                    .order_by(ActivityEvent.id)
                )
            ).scalars()
        )
        notified = (
            await db.execute(
                select(func.count())
                .select_from(Notification)
                .join(ActivityEvent, Notification.event_id == ActivityEvent.id)
                .where(
                    ActivityEvent.ticket_id.in_(list(keys.values())),
                    ActivityEvent.kind == "GIT_LINK",
                )
            )
        ).scalar_one()
    ci = [
        ((inverse[e.ticket_id], e.payload_json.get("pr")), e.payload_json["ci"])
        for e in events
        if e.payload_json.get("change") == "ci_changed"
    ]
    return sorted(set(ci)), dict(ci), notified


async def _sandbox_tickets(reporter: User, assignees: list[int] = ()) -> dict[int, int]:
    return {
        k: await _ticket(reporter, title=f"sandbox key {k}", assignees=list(assignees))
        for k in EXPECTED_STATUSES
    }


async def _assert_each_transition_once(keys: dict[int, int]) -> None:
    for key, ticket_id in keys.items():
        moves = [
            (e.payload_json["from"], e.payload_json["to"])
            for e in await _events(ticket_id, "STATUS_CHANGE")
        ]
        assert len(moves) == len(set(moves)), (key, moves)


# ── The whole sandbox sequence, in any order ────────────────────────────────────────────────


async def test_the_sandbox_sequence_ends_the_same_in_any_order_and_on_replay(
    client: AsyncClient, alice: User, bob: User
):
    # Bob is assigned everywhere, so the D-17 failure pings are counted too (WR-01 R2).
    keys = await _sandbox_tickets(alice, [bob.id])
    await _replay(client, SANDBOX, keys, "sandbox-in-order", "first")

    assert await _statuses(keys) == EXPECTED_STATUSES
    await _assert_each_transition_once(keys)
    expected = await _snapshot(keys)
    full = await _snapshot(keys, full=True)
    history = await _ci_history(keys)
    assert history[2] == 2  # PR #3's failure pinged Bob on UL-9 and UL-10, once each

    links = {(r[0], r[1], r[2] or r[3]): r for r in full}
    pr1 = links[(1, "pr", 1)]
    assert (pr1[5], pr1[7], pr1[8], pr1[12]) == ("merged", True, False, "success")
    assert pr1[13] == "none"  # merged with no verdict; the comment changed nothing
    assert pr1[10].startswith("9f499d9")  # the synchronized head, with its own suite
    assert links[(7, "pr", 1)][7] is False  # "see UL-7" only links
    assert links[(8, "pr", 1)][5] == "merged"
    revert = links[(1, "pr", 2)]
    assert (revert[7], revert[8], revert[12]) == (False, True, "success")
    assert links[(1, "branch", "feat/UL-1-first-branch")][5:8] == ("closed", False, True)
    assert links[(1, "branch", "revert-1-feat/UL-1-first-branch")][7:9] == (False, True)
    assert links[(2, "branch", "feat/UL-2-multi")][5] == "closed"
    assert links[(9, "pr", 3)][12] == "failure"
    develop = links[(11, "pr", 4)]
    assert (develop[5], develop[9], develop[12]) == ("merged", "develop", "success")
    assert not any(r[1] == "branch" and r[3] in {"main", "develop"} for r in full)

    # Replaying the whole set again (new delivery ids) changes nothing at all.
    before = await _event_count(list(keys.values()))
    await _replay(client, SANDBOX, keys, "sandbox-in-order", "again")
    assert await _event_count(list(keys.values())) == before
    assert await _snapshot(keys, full=True) == full
    assert await _statuses(keys) == EXPECTED_STATUSES

    for seed in (1, 2, 3):
        order = SANDBOX.copy()
        random.Random(seed).shuffle(order)
        run_keys = await _sandbox_tickets(alice, [bob.id])
        await _replay(client, order, run_keys, f"sandbox-shuffle-{seed}", "first")
        assert await _statuses(run_keys) == EXPECTED_STATUSES, seed
        assert await _snapshot(run_keys) == expected, seed
        # WR-01: CI (and every other stored dimension) no longer depends on delivery order.
        assert await _snapshot(run_keys, full=True) == full, seed
        # WR-01 R2: so do the `ci_changed` events and the notifications they wrote.
        assert await _ci_history(run_keys) == history, seed
        await _assert_each_transition_once(run_keys)


async def test_the_in_order_run_writes_one_git_link_event_per_change(
    client: AsyncClient, alice: User
):
    keys = await _sandbox_tickets(alice)
    await _replay(client, SANDBOX, keys, "sandbox-events", "first")
    system = await _system_user_id()

    one = [e.payload_json for e in await _events(keys[1], "GIT_LINK")]
    linked = sorted(
        (p["change"], p["kind"], p.get("pr"), p.get("ref")) for p in one if "linked" in p["change"]
    )
    assert linked == [
        ("linked", "branch", None, f"feat/UL-{keys[1]}-first-branch"),
        ("linked", "pr", 1, f"feat/UL-{keys[1]}-first-branch"),
        ("revert_linked", "branch", None, f"revert-1-feat/UL-{keys[1]}-first-branch"),
        ("revert_linked", "pr", 2, f"revert-1-feat/UL-{keys[1]}-first-branch"),
    ]
    ci = [p["ci"] for p in one if p["change"] == "ci_changed" and p["pr"] == 1]
    assert ci == ["success", "success"]  # first head, then the head after the synchronize
    assert all(p["source"] == "github" and p["delivery_id"] for p in one)
    # The sandbox author (soadap) maps to no teammate: credited to `github`, queued once.
    assert all(e.actor_id == system for e in await _events(keys[1], "GIT_LINK"))
    assert all(e.actor_id == system for e in await _events(keys[1], "STATUS_CHANGE"))
    async with SessionLocal() as db:
        unmapped = list((await db.execute(select(GithubUnmappedAccount))).scalars())
    assert [(u.github_user_id, u.login) for u in unmapped] == [(2744130, "soadap")]
    assert not any(p["change"] == "unlinked" for p in one)

    eight = [e.payload_json["change"] for e in await _events(keys[8], "GIT_LINK")]
    assert eight.count("linked") == 1  # the title edit
    nine = [e.payload_json for e in await _events(keys[9], "GIT_LINK")]
    # Two failing suites (closed, then reopened): one change, one event.
    assert [p["ci"] for p in nine if p["change"] == "ci_changed"] == ["failure"]
    # Nothing in the sandbox has an assignee, so nothing notified anyone for GIT_LINK.
    for e in await _events(keys[9], "GIT_LINK"):
        assert await _notified(e.id) == {}


async def _system_user_id() -> int:
    async with SessionLocal() as db:
        user = await user_service.github_system_user(db)
        await db.commit()
        return user.id


# ── Links that never move a ticket (D-11..D-13, GH-03 prohibition) ──────────────────────────


async def test_fork_and_bot_prs_only_link(client: AsyncClient, alice: User):
    a, b = await _ticket(alice), await _ticket(alice)
    for name in ("pull_request_opened_fork", "pull_request_opened_bot"):
        await deliver(client, name, {9: a, 10: b})
    assert [await _status(a), await _status(b)] == ["TODO", "TODO"]
    links = await _links([a, b])
    assert len(links) == 4 and not any(link.drives for link in links)
    assert not any(link.is_revert for link in links)
    assert await _events(a, "STATUS_CHANGE") == []
    assert [e.payload_json["change"] for e in await _events(a, "GIT_LINK")] == ["linked", "linked"]


async def test_a_bot_editing_a_persons_pr_adds_no_driving_link(client: AsyncClient, alice: User):
    a, b = await _ticket(alice), await _ticket(alice)
    fixture = _fixture("pull_request_edited_title", {1: a, 8: b})
    fixture["payload"]["sender"] = {"login": "renovate[bot]", "id": 29139614, "type": "Bot"}
    await deliver(client, "", {}, fixture=fixture)
    links = {link.ticket_id: link for link in await _links([a, b])}
    assert links[a].drives is False and links[b].drives is False
    assert [await _status(a), await _status(b)] == ["TODO", "TODO"]
    # The author's own next snapshot drives as usual.
    await deliver(client, "pull_request_closed_merged", {1: a, 8: b})
    assert [await _status(a), await _status(b)] == ["DONE", "DONE"]


async def test_body_and_plain_commit_keys_only_link(client: AsyncClient, alice: User):
    a, b, c = await _ticket(alice), await _ticket(alice), await _ticket(alice)
    fixture = _fixture("push_branch_failci", {})
    fixture["payload"]["commits"] = [
        {"id": "1" * 40, "distinct": True, "message": f"touches UL-{a}"},
        {"id": "2" * 40, "distinct": True, "message": f"fixes UL-{b}"},
    ]
    await deliver(client, "", {}, fixture=fixture)
    assert await _status(a) == "TODO"  # a plain commit key links
    assert await _status(b) == "IN_PROGRESS"  # a closing keyword drives the branch link
    # PR #3 is on that branch: its driving branch link carries UL-b into the PR, UL-a stays out.
    await deliver(client, "pull_request_opened_lowercase_title", {9: c})
    assert await _status(b) == "IN_REVIEW"
    assert [(link.kind, link.drives) for link in await _links([b])] == [
        ("branch", True),
        ("pr", True),
    ]
    assert [link.kind for link in await _links([a])] == ["branch"]


async def test_tags_and_the_default_branch_never_link(client: AsyncClient, alice: User):
    a = await _ticket(alice)
    await deliver(client, "push_tag", {1: a})
    await deliver(client, "push_default_branch_squash", {1: a})
    assert await _links([a]) == []
    assert await _status(a) == "TODO"


async def test_a_delete_that_arrives_before_its_push_ends_where_the_push_would(
    client: AsyncClient, alice: User
):
    a = await _ticket(alice)
    await deliver(client, "push_branch_deleted_multi_2", {2: a})
    await deliver(client, "push_branch_created_multi_2", {2: a})
    await deliver(client, "create_branch_multi_2", {2: a})
    [link] = await _links([a])
    assert (link.state, link.head_sha, link.drives) == ("closed", None, True)
    assert await _status(a) == "IN_PROGRESS"
    assert len(await _events(a, "STATUS_CHANGE")) == 1


# ── Unlinking ───────────────────────────────────────────────────────────────────────────────


async def test_a_title_edit_that_drops_a_key_unlinks_it_but_keeps_manual_links(
    client: AsyncClient, alice: User
):
    a, b, c = await _ticket(alice), await _ticket(alice), await _ticket(alice)
    manual = await _ticket(alice)
    await deliver(client, "pull_request_edited_title", {1: a, 8: b, 6: 999_998, 7: 999_999})
    async with SessionLocal() as db:
        db.add(
            TicketGitLink(
                ticket_id=manual,
                repo_full_name=f"ulbi-project-group-12/{SANDBOX_REPO}",
                kind="pr",
                pr_number=1,
                ref="feat/x",
                state="open",
                drives=True,
                source="manual",
            )
        )
        await db.commit()

    # A newer snapshot of PR #1 whose title names only UL-a.
    later = _fixture("pull_request_edited_title", {1: a, 8: b, 6: 999_998, 7: 999_999})
    pr = later["payload"]["pull_request"]
    pr["title"] = f"UL-{a} First change"
    pr["updated_at"] = "2026-11-08T00:19:52Z"
    await deliver(client, "", {}, fixture=later)

    assert [link.ticket_id for link in await _links([a, b, c, manual])] == [a, manual]
    [event] = [e for e in await _events(b, "GIT_LINK") if e.payload_json["change"] == "unlinked"]
    assert event.payload_json["pr"] == 1
    assert await _notified(event.id) == {}
    assert await _status(b) == "IN_REVIEW"  # unlinking never moves a ticket back
    # An older snapshot that still named UL-b does not bring the link back.
    await deliver(client, "pull_request_synchronize", {1: a, 8: b})
    assert [link.ticket_id for link in await _links([b])] == []


# ── Reviews and CI: events and who hears about them (D-17) ──────────────────────────────────


@pytest.fixture
async def team(alice: User, bob: User, carol: User) -> dict[str, int]:
    async with SessionLocal() as db:
        dave = User(username="dave", name="Dave", password_hash="x", is_active=True)
        db.add(dave)
        await db.commit()
        dave_id = dave.id
    ticket = await _ticket(alice, assignees=[bob.id, carol.id])
    async with SessionLocal() as db:
        db.add(Watcher(ticket_id=ticket, user_id=dave_id))
        await db.commit()
    return {"ticket": ticket, "alice": alice.id, "bob": bob.id, "carol": carol.id, "dave": dave_id}


NOWHERE = {6: 999_998, 7: 999_999, 8: 999_997}  # keys that name no existing ticket


async def test_reviews_write_events_and_only_changes_requested_pings_the_assignees(
    client: AsyncClient, team: dict[str, int]
):
    t = team["ticket"]
    keys = {1: t, **NOWHERE}
    await deliver(client, "pull_request_ready_for_review", keys)
    [link] = await _links([t])
    assert link.review_state == "review_required"

    await deliver(client, "pull_request_review_commented", keys)
    # A comment is no verdict: no review event.
    assert [e.payload_json["change"] for e in await _events(t, "GIT_LINK")] == ["linked"]
    await deliver(client, "pull_request_review_approved", keys)
    await deliver(client, "pull_request_review_changes_requested", keys)
    await deliver(client, "pull_request_review_dismissed", keys)
    # A redelivered approval with a new delivery id changes nothing.
    await deliver(client, "pull_request_review_approved", keys)

    reviews = [
        e for e in await _events(t, "GIT_LINK") if e.payload_json["change"] == "review_changed"
    ]
    assert [e.payload_json["review"] for e in reviews] == [
        "approved",
        "changes_requested",
        "approved",
    ]
    assert [await _notified(e.id) for e in reviews] == [
        {},
        {team["bob"]: "blocked_on_you", team["carol"]: "blocked_on_you"},
        {},
    ]
    [link] = await _links([t])
    assert link.review_state == "approved"
    assert link.reviews_json["9002"]["state"] == "dismissed"
    assert link.reviews_json["9001"]["state"] == "approved"


async def test_ci_failure_pings_exactly_the_assignees_once(
    client: AsyncClient, team: dict[str, int], bob: User, login
):
    t = team["ticket"]
    keys = {9: t, 10: 999_999}
    await deliver(client, "pull_request_opened_lowercase_title", keys)
    await deliver(client, "check_suite_failure", keys)
    await deliver(client, "check_suite_failure", keys)  # a redelivery under a new id
    await deliver(client, "check_suite_failure_reopened", keys)  # a new suite, still failing

    ci = [e for e in await _events(t, "GIT_LINK") if e.payload_json["change"] == "ci_changed"]
    assert len(ci) == 1 and ci[0].payload_json["ci"] == "failure"
    assert await _notified(ci[0].id) == {
        team["bob"]: "blocked_on_you",
        team["carol"]: "blocked_on_you",
    }
    [link] = await _links([t])
    assert link.ci_state == "failure"
    assert link.checks_json["by_app"]["github-actions"]["suite_id"] == 114945147727

    # The assignee's bell shows it as "blocked on you" (D-07), with the GIT_LINK event behind it.
    r = await client.get("/api/v1/notifications", headers=await login(client, bob.username))
    assert r.status_code == 200, r.text
    [row] = [n for n in r.json() if n["event_id"] == ci[0].id]
    assert row["reason"] == "blocked_on_you"
    assert row["event"]["kind"] == "GIT_LINK"
    assert row["event"]["payload_json"]["change"] == "ci_changed"
    assert row["event"]["payload_json"]["ci"] == "failure"


async def test_ci_for_another_sha_waits_for_its_head_and_a_new_head_resets_it(
    client: AsyncClient, alice: User
):
    a = await _ticket(alice)
    keys = {1: a, **NOWHERE}
    await deliver(client, "pull_request_ready_for_review", keys)  # head 4f48c45
    await deliver(client, "check_suite_success_after_sync", keys)  # head 9f499d9: not ours yet
    [link] = await _links([a])
    assert link.ci_state == "none"
    await deliver(client, "check_suite_success", keys)
    [link] = await _links([a])
    assert link.ci_state == "success"
    await deliver(client, "pull_request_synchronize", keys)  # new head
    [link] = await _links([a])
    # WR-01: the suite for 9f499d9 that arrived before the synchronize is not lost.
    assert (link.ci_state, link.checks_json["head_sha"][:7]) == ("success", "9f499d9")
    assert set(link.checks_json["by_app"]) == {"github-actions"}
    await deliver(client, "status_failure", keys)  # a legacy status on the new head
    [link] = await _links([a])
    assert link.ci_state == "failure"
    assert link.checks_json["statuses"]["ci/legacy"]["state"] == "failure"


async def test_a_new_head_with_no_ci_yet_is_none_not_pending(client: AsyncClient, alice: User):
    """WR-02: a push that runs no CI (`paths:` filter, `[skip ci]`) used to leave the PR at
    `pending` for good; until a fact for the new head arrives the state is `none`."""
    a = await _ticket(alice)
    keys = {1: a, **NOWHERE}
    await deliver(client, "pull_request_ready_for_review", keys)  # head 4f48c45
    await deliver(client, "check_suite_success", keys)
    await deliver(client, "pull_request_synchronize", keys)  # head 9f499d9, no CI for it yet
    [link] = await _links([a])
    assert (link.ci_state, link.checks_json["head_sha"][:7]) == ("none", "9f499d9")
    assert link.checks_json["by_app"] == {} and link.checks_json["statuses"] == {}


async def test_ci_that_finished_before_the_pr_opened_is_kept_and_notifies(
    client: AsyncClient, team: dict[str, int]
):
    """WR-01: a branch is pushed, CI (`on: push`) fails, and only then is the PR opened (or the
    PR delivery is retried after the suite). The failure lands on the PR and pings the
    assignees once, exactly as when the suite arrives after the PR."""
    t = team["ticket"]
    keys = {9: t, 10: 999_999}
    await deliver(client, "check_suite_failure", keys)  # no PR row knows this head yet
    assert await _links([t]) == []
    await deliver(client, "pull_request_opened_lowercase_title", keys)
    [link] = await _links([t])
    assert link.ci_state == "failure"
    assert link.checks_json["by_app"]["github-actions"]["conclusion"] == "failure"
    ci = [e for e in await _events(t, "GIT_LINK") if e.payload_json["change"] == "ci_changed"]
    assert len(ci) == 1 and ci[0].payload_json["ci"] == "failure"
    assert await _notified(ci[0].id) == {
        team["bob"]: "blocked_on_you",
        team["carol"]: "blocked_on_you",
    }

    # A replay of the PR delivery and a redelivered suite change nothing more.
    await deliver(client, "pull_request_opened_lowercase_title", keys)
    await deliver(client, "check_suite_failure", keys)
    again = [e for e in await _events(t, "GIT_LINK") if e.payload_json["change"] == "ci_changed"]
    assert len(again) == 1


def _failing(fixture: dict) -> dict:
    """A copy of a `check_suite` fixture whose suite concluded `failure`."""
    out = copy.deepcopy(fixture)
    out["payload"]["check_suite"]["conclusion"] = "failure"
    return out


async def test_a_push_that_fails_again_pings_in_either_delivery_order(
    client: AsyncClient, alice: User, team: dict[str, int]
):
    """WR-01 R2: a PR fails, the developer pushes a fix that still fails. Whether the new head's
    suite arrives after the `synchronize` (live fold) or before it (seeded from the inbox), the
    timeline gets the same two `ci_changed: failure` events and the assignees are pinged twice.
    The seeded state used to be compared with the old head's `failure`, so order B was silent."""
    first = team["ticket"]
    second = await _ticket(alice, assignees=[team["bob"], team["carol"]])
    orders = {
        first: ("pull_request_synchronize", "check_suite_success_after_sync"),  # A: suite last
        second: ("check_suite_success_after_sync", "pull_request_synchronize"),  # B: suite first
    }
    for ticket, order in orders.items():
        keys = {1: ticket, **NOWHERE}
        repo = f"push-fails-again-{ticket}"
        await deliver(client, "pull_request_ready_for_review", keys, repo=repo)  # head 4f48c45
        await deliver(
            client, "", keys, fixture=_failing(_fixture("check_suite_success", keys, repo))
        )
        for name in order:
            fixture = _fixture(name, keys, repo)
            await deliver(
                client, name, keys, fixture=_failing(fixture) if "check_suite" in name else fixture
            )
        [link] = await _links([ticket])
        assert (link.ci_state, link.head_sha[:7]) == ("failure", "9f499d9"), order
        ci = [
            e for e in await _events(ticket, "GIT_LINK") if e.payload_json["change"] == "ci_changed"
        ]
        assert [e.payload_json["ci"] for e in ci] == ["failure", "failure"], order
        for e in ci:
            assert await _notified(e.id) == {
                team["bob"]: "blocked_on_you",
                team["carol"]: "blocked_on_you",
            }


async def test_ci_after_a_merge_into_develop_is_matched_by_head_sha(
    client: AsyncClient, alice: User
):
    a = await _ticket(alice)
    await deliver(client, "pull_request_opened_into_develop", {11: a})
    await deliver(client, "pull_request_closed_merged_develop", {11: a})
    await deliver(client, "check_suite_success_no_prs", {11: a})
    [link] = await _links([a])
    assert (link.state, link.ci_state) == ("merged", "success")
    assert await _status(a) == "IN_REVIEW"


async def _status(ticket_id: int) -> str:
    async with SessionLocal() as db:
        return (await db.get(Ticket, ticket_id)).status


def test_shuffles_really_shuffle():
    orders = set()
    for seed in (1, 2, 3):
        order = copy.copy(SANDBOX)
        random.Random(seed).shuffle(order)
        orders.add(tuple(order))
    assert len(orders) == 3 and tuple(SANDBOX) not in orders
