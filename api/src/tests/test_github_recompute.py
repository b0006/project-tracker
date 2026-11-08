"""`github_service.desired_status`: the pure status rule over all of a ticket's links
(GH-03, GH-04; D-15, D-16 as amended). No DB.

Precedence over driving links: merged into the default branch with no other driving PR open →
DONE; open ready PR (or merged into another branch) → IN_REVIEW; open draft PR, pushed branch
or PR closed unmerged → IN_PROGRESS. BLOCKED, WONTFIX, IDEA and DONE never change; moves are
forward only, except IN_REVIEW → IN_PROGRESS in the unit that saw a driving PR close unmerged.
"""

from __future__ import annotations

import pytest

from src.services.github_service import LinkFacts, desired_status


def pr(state: str = "open", *, draft: bool = False, base: str = "main", drives: bool = True):
    return LinkFacts(
        kind="pr", drives=drives, state=state, draft=draft, base_ref=base, default_branch="main"
    )


def branch(state: str = "open", *, drives: bool = True):
    return LinkFacts(kind="branch", drives=drives, state=state)


DRAFT = pr(draft=True)
READY = pr()
MERGED = pr("merged")
MERGED_DEVELOP = pr("merged", base="develop")
CLOSED = pr("closed")
BRANCH = branch()
DELETED = branch("closed")


ROWS = [
    # The precedence, from TODO.
    pytest.param("TODO", [DRAFT], False, "IN_PROGRESS", id="draft-pr"),
    pytest.param("TODO", [BRANCH], False, "IN_PROGRESS", id="branch"),
    pytest.param("TODO", [CLOSED], False, "IN_PROGRESS", id="closed-unmerged-first-seen"),
    pytest.param("TODO", [READY], False, "IN_REVIEW", id="ready-pr-jumps"),
    pytest.param("TODO", [MERGED], False, "DONE", id="merged-jumps-to-done"),
    pytest.param("BACKLOG", [READY], False, "IN_REVIEW", id="backlog-jumps-to-review"),
    pytest.param("BACKLOG", [MERGED], False, "DONE", id="backlog-jumps-to-done"),
    pytest.param("BACKLOG", [BRANCH], False, "IN_PROGRESS", id="backlog-branch"),
    pytest.param("IN_PROGRESS", [READY], False, "IN_REVIEW", id="ready-for-review"),
    pytest.param("IN_PROGRESS", [MERGED], False, "DONE", id="progress-merged"),
    pytest.param("IN_REVIEW", [MERGED], False, "DONE", id="review-merged"),
    pytest.param("TODO", [DRAFT, READY], False, "IN_REVIEW", id="any-ready-wins-over-draft"),
    pytest.param("TODO", [BRANCH, DRAFT, READY], False, "IN_REVIEW", id="branch-draft-ready"),
    # Several PRs (Edge 10): one merged, another driving PR still open.
    pytest.param("IN_REVIEW", [MERGED, READY], False, None, id="merged-a-open-b-stays-review"),
    pytest.param("IN_PROGRESS", [MERGED, READY], False, "IN_REVIEW", id="merged-a-open-b-review"),
    pytest.param("IN_REVIEW", [MERGED, CLOSED], False, "DONE", id="b-closed-afterwards-done"),
    pytest.param("IN_REVIEW", [MERGED, CLOSED], True, "DONE", id="b-closing-now-still-done"),
    pytest.param("IN_PROGRESS", [MERGED, DELETED], False, "DONE", id="merged-branch-deleted"),
    # Merged into a non-default branch: IN_REVIEW at most, never DONE.
    pytest.param("TODO", [MERGED_DEVELOP], False, "IN_REVIEW", id="develop-merge-review"),
    pytest.param("IN_PROGRESS", [MERGED_DEVELOP], False, "IN_REVIEW", id="develop-from-progress"),
    pytest.param("IN_REVIEW", [MERGED_DEVELOP], False, None, id="develop-never-done"),
    # Backward moves.
    pytest.param("IN_REVIEW", [DRAFT], False, None, id="converted-to-draft-no-change"),
    pytest.param("IN_REVIEW", [CLOSED], True, "IN_PROGRESS", id="closed-unmerged-now-back"),
    pytest.param("IN_REVIEW", [CLOSED], False, None, id="closed-later-delivery-no-change"),
    pytest.param("IN_REVIEW", [CLOSED, DRAFT], True, "IN_PROGRESS", id="closed-now-draft-left"),
    pytest.param("IN_REVIEW", [CLOSED, READY], True, None, id="closed-now-ready-left"),
    pytest.param("IN_REVIEW", [BRANCH], True, None, id="branch-only-never-back"),
    pytest.param("IN_PROGRESS", [CLOSED], True, None, id="progress-closed-is-noop"),
    pytest.param("IN_PROGRESS", [DELETED], False, None, id="deleted-branch-no-change"),
    # 04-06: a deleted driving branch was pushed, so it still means work started (a delete that
    # arrives before its push ends where the push would).
    pytest.param("TODO", [DELETED], False, "IN_PROGRESS", id="deleted-branch-started"),
    pytest.param("IN_REVIEW", [DELETED], True, None, id="deleted-branch-never-back"),
    # Guards: a person parked or finished these.
    pytest.param("BLOCKED", [READY], False, None, id="blocked-ready"),
    pytest.param("BLOCKED", [MERGED], False, None, id="blocked-merged"),
    pytest.param("WONTFIX", [MERGED], False, None, id="wontfix-merged"),
    pytest.param("WONTFIX", [BRANCH], False, None, id="wontfix-branch"),
    pytest.param("IDEA", [BRANCH], False, None, id="idea-branch"),
    pytest.param("IDEA", [MERGED], False, None, id="idea-merged"),
    pytest.param("DONE", [BRANCH], False, None, id="done-branch"),
    pytest.param("DONE", [CLOSED], True, None, id="done-closed-now"),
    pytest.param("DONE", [READY], False, None, id="done-reopened-pr"),
    # Links that never drive.
    pytest.param("TODO", [pr(drives=False)], False, None, id="link-only-pr"),
    pytest.param("TODO", [pr("merged", drives=False)], False, None, id="merged-revert"),
    pytest.param("IN_PROGRESS", [MERGED, pr(drives=False)], False, "DONE", id="link-only-open"),
    pytest.param("TODO", [branch(drives=False)], False, None, id="link-only-branch"),
    pytest.param("TODO", [pr("unknown")], False, None, id="unknown-state"),
    pytest.param("IN_PROGRESS", [pr("unknown"), MERGED], False, "DONE", id="unknown-ignored"),
    pytest.param("TODO", [], False, None, id="no-links"),
    # Already there: a replay is a no-op.
    pytest.param("IN_PROGRESS", [DRAFT], False, None, id="same-draft"),
    pytest.param("IN_REVIEW", [READY], False, None, id="same-ready"),
]


@pytest.mark.parametrize(("current", "links", "closed_now", "expected"), ROWS)
def test_desired_status(current, links, closed_now, expected):
    assert desired_status(current, links, closed_unmerged_now=closed_now) == expected


def test_the_table_has_at_least_30_rows():
    assert len(ROWS) >= 30


@pytest.mark.parametrize(("current", "links", "closed_now", "expected"), ROWS)
def test_the_same_recompute_applied_twice_is_a_no_op(current, links, closed_now, expected):
    first = desired_status(current, links, closed_unmerged_now=closed_now)
    after = first or current
    assert desired_status(after, links, closed_unmerged_now=False) is None


def test_link_order_does_not_matter():
    links = [MERGED, READY, BRANCH, CLOSED, pr(drives=False)]
    expected = desired_status("TODO", links, closed_unmerged_now=False)
    assert expected == "IN_REVIEW"
    for rotated in (links[i:] + links[:i] for i in range(len(links))):
        assert desired_status("TODO", rotated, closed_unmerged_now=False) == expected
        assert desired_status("TODO", rotated[::-1], closed_unmerged_now=False) == expected
