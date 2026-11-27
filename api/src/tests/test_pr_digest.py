"""The PR digest's selection rule, pure (Phase 12, PRD-02; D-02, D-03, D-14): the trigger, the
recipient's own PRs, bots, tags, ages, the order and the org-only links. No database, no
settings, no clock: every instant is passed in.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from src.core import pr_digest
from src.core.pr_digest import PrRow, Recipient, age_label, is_own, org_pr_url, select, tags_of

SINCE = datetime(2026, 11, 11, 9, tzinfo=UTC)
NOBODY = Recipient(github_user_id=None, github_login=None)


def pr(pid: int, **kw) -> PrRow:
    base = PrRow(
        id=pid,
        repo="org/api",
        number=pid,
        title=f"Change {pid}",
        author_login="alice",
        author_github_id=1,
        author_is_bot=False,
        state="open",
        draft=False,
        review_state="review_required",
        gh_created_at=SINCE + timedelta(minutes=pid),
        ready_at=None,
    )
    return replace(base, **kw)


def run(prs, *, recipient=NOBODY, seq=0, waiting=(), since=SINCE):
    return select(
        prs, recipient=recipient, committed_seq=seq, committed_waiting=waiting, since=since
    )


# ── The trigger (D-03) ───────────────────────────────────────────────────────


def test_a_new_pr_triggers():
    s = run([pr(1, draft=True, review_state="none")])
    assert [p.id for p in s.new] == [1]
    assert s.trigger is True


def test_a_pr_that_entered_waiting_triggers_alone():
    # PR 1 was stored before the last digest (as a draft); now it is ready and waits.
    s = run([pr(1)], seq=1, waiting=())
    assert s.new == ()
    assert [p.id for p in s.waiting] == [1]
    assert s.trigger is True


def test_the_same_waiting_set_does_not_trigger():
    s = run([pr(1), pr(2)], seq=2, waiting=(1, 2))
    assert s.trigger is False
    assert s.waiting_ids == (1, 2)


def test_a_pr_whose_reviews_the_store_cannot_vouch_for_never_waits():
    # Review WR-02: first seen long after it opened, so it may already be approved.
    unknown = pr(1, review_known=False)
    assert pr_digest.is_waiting(unknown) is False
    s = run([unknown], seq=1, waiting=())
    assert (s.waiting, s.waiting_ids, s.trigger) == ((), (), False)
    # It can still be New (its id is above the committed seq and it opened after `since`),
    # untagged.
    s = run([unknown])
    assert [p.id for p in s.new] == [1]
    assert tags_of(unknown) == ()


def test_a_stale_open_pr_never_waits():
    # Review WR-03: untouched by GitHub for a month, most likely a close the store missed.
    stale = pr(1, stale=True)
    assert pr_digest.is_waiting(stale) is False
    assert run([stale], seq=1).trigger is False


def test_a_pr_leaving_waiting_alone_does_not_trigger():
    s = run([pr(1), pr(2, review_state="approved")], seq=2, waiting=(1, 2))
    assert s.trigger is False
    assert s.waiting_ids == (1,)


def test_an_id_at_or_below_the_committed_seq_is_never_new():
    s = run([pr(4), pr(5), pr(6)], seq=5, waiting=(4, 5))
    assert [p.id for p in s.new] == [6]
    assert s.seq == 6


def test_a_pr_opened_before_since_is_never_new_but_may_wait():
    old = pr(9, gh_created_at=SINCE - timedelta(days=3))
    s = run([old])
    assert s.new == ()
    assert [p.id for p in s.waiting] == [9]
    assert s.trigger is True  # it entered Waiting


@pytest.mark.parametrize(
    "row",
    [
        pr(1, state="closed"),
        pr(1, state="merged"),
        pr(1, draft=True, review_state="none"),
        pr(1, draft=True),
        pr(1, review_state="approved"),
        pr(1, review_state="changes_requested"),
    ],
)
def test_closed_merged_draft_or_reviewed_prs_never_wait(row):
    assert pr_digest.is_waiting(row) is False
    assert run([row], seq=1).waiting == ()


# ── Finished PRs: merged or closed ones are in no section ────────────────────


@pytest.mark.parametrize("state", ["merged", "closed"])
def test_a_pr_opened_and_finished_since_the_last_digest_is_not_listed_and_never_triggers(state):
    s = run([pr(1, state=state, review_state="none")])
    assert (s.new, s.waiting, s.waiting_ids, s.trigger) == ((), (), (), False)
    # The seq still covers it, so it never comes back as New.
    assert s.seq == 1
    assert run([pr(1, state=state)], seq=s.seq).trigger is False


@pytest.mark.parametrize("state", ["merged", "closed"])
def test_a_finished_pr_is_left_out_beside_the_open_ones(state):
    rows = [
        pr(1, gh_created_at=SINCE - timedelta(days=1)),  # waiting since before
        pr(2, state=state),  # new and already finished
        pr(3, draft=True, review_state="none"),  # new, an open draft
        pr(4),  # new, open and ready
        pr(5, state=state, gh_created_at=SINCE - timedelta(days=1)),  # old and finished
    ]
    s = run(rows)
    assert [p.id for p in s.new] == [3, 4]
    assert [p.id for p in s.waiting] == [1]
    assert s.waiting_ids == (1, 4)
    assert (s.trigger, s.seq) == (True, 5)


def test_a_waiting_pr_that_was_merged_leaves_the_digest():
    # PR 1 waited at the last digest and is merged now; nothing else changed.
    s = run([pr(1, state="merged")], seq=1, waiting=(1,))
    assert (s.new, s.waiting, s.waiting_ids, s.trigger) == ((), (), (), False)


# ── Own PRs and bots (D-02, D-14) ────────────────────────────────────────────


def test_ownership_goes_by_the_id_when_the_recipient_has_one():
    me = Recipient(github_user_id=7, github_login="Me")
    assert is_own(pr(1, author_github_id=7, author_login="renamed"), me) is True
    # A login match alone does not count when both sides have an id.
    assert is_own(pr(2, author_github_id=8, author_login="me"), me) is False
    # An author with no stored id falls back to the login, ignoring case.
    assert is_own(pr(3, author_github_id=None, author_login="ME"), me) is True


def test_ownership_goes_by_the_login_ignoring_case_when_the_id_is_unset():
    me = Recipient(github_user_id=None, github_login="Lead-GH")
    assert is_own(pr(1, author_login="lead-gh", author_github_id=99), me) is True
    assert is_own(pr(2, author_login="lead-gh2", author_github_id=99), me) is False
    assert is_own(pr(3, author_login=None, author_github_id=None), me) is False


def test_a_recipient_with_neither_handle_excludes_nothing():
    rows = [pr(1, author_login=None, author_github_id=None), pr(2, author_login="")]
    assert all(is_own(r, NOBODY) is False for r in rows)
    assert [p.id for p in run(rows).new] == [1, 2]


def test_own_prs_are_out_of_both_sections_and_never_trigger():
    me = Recipient(github_user_id=1, github_login="alice")
    s = run([pr(1), pr(2, gh_created_at=SINCE - timedelta(days=1))], recipient=me)
    assert (s.new, s.waiting, s.waiting_ids, s.trigger) == ((), (), (), False)
    # The seq still covers them, so they never come back as New.
    assert s.seq == 2
    assert run([pr(1)], recipient=NOBODY, seq=s.seq).new == ()


def test_bots_are_out_of_both_sections_and_never_trigger():
    bot = {"author_is_bot": True, "author_login": "renovate[bot]", "author_github_id": 5}
    rows = [pr(1, **bot), pr(2, **bot, gh_created_at=SINCE - timedelta(days=1))]
    s = run(rows)
    assert (s.new, s.waiting, s.trigger) == ((), (), False)
    assert s.seq == 2


def test_with_include_bots_on_bots_are_back_in_both_sections(monkeypatch):
    monkeypatch.setattr(pr_digest, "INCLUDE_BOTS", True)
    bot = {"author_is_bot": True, "author_login": "renovate[bot]", "author_github_id": 5}
    s = run([pr(1, **bot), pr(2, **bot, gh_created_at=SINCE - timedelta(days=1))])
    assert [p.id for p in s.new] == [1]
    assert [p.id for p in s.waiting] == [2]
    assert s.trigger is True


# ── Sections, order and tags ─────────────────────────────────────────────────


def test_a_new_pr_that_waits_is_shown_in_new_only_and_counted_as_waiting():
    s = run([pr(1, gh_created_at=SINCE - timedelta(days=1)), pr(2)])
    assert [p.id for p in s.new] == [2]
    assert [p.id for p in s.waiting] == [1]
    assert s.waiting_ids == (1, 2)


def test_new_is_in_creation_order_and_waiting_oldest_ready_first():
    t = SINCE
    rows = [
        pr(1, gh_created_at=t + timedelta(minutes=30)),
        pr(2, gh_created_at=t + timedelta(minutes=10)),
        pr(3, gh_created_at=t + timedelta(minutes=10)),
        # Waiting only (opened before since): the age counts from ready_at.
        pr(4, gh_created_at=t - timedelta(days=5), ready_at=t - timedelta(days=1)),
        pr(5, gh_created_at=t - timedelta(days=2)),
        pr(6, gh_created_at=t - timedelta(days=3), ready_at=t - timedelta(days=2)),
    ]
    s = run(rows)
    assert [p.id for p in s.new] == [2, 3, 1]
    assert [p.id for p in s.waiting] == [5, 6, 4]


def test_tags():
    assert tags_of(pr(1)) == ("waiting for review",)
    assert tags_of(pr(1, draft=True, review_state="none")) == ("draft",)
    # A finished PR is never listed, so it has no tag of its own.
    assert tags_of(pr(1, state="merged", review_state="none")) == ()
    assert tags_of(pr(1, state="closed", draft=True, review_state="approved")) == ()
    assert not hasattr(pr_digest, "TAG_MERGED") and not hasattr(pr_digest, "TAG_CLOSED")
    assert tags_of(pr(1, review_state="approved")) == ()
    assert pr_digest.TAG_WAITING == "waiting for review"


@pytest.mark.parametrize(
    ("delta", "label"),
    [
        (timedelta(seconds=-30), "<1h"),
        (timedelta(0), "<1h"),
        (timedelta(minutes=59), "<1h"),
        (timedelta(minutes=61), "1h"),
        (timedelta(hours=5), "5h"),
        (timedelta(hours=23, minutes=59), "23h"),
        (timedelta(hours=24), "1d"),
        (timedelta(days=3, hours=5), "3d"),
    ],
)
def test_age_label(delta, label):
    assert age_label(SINCE, SINCE + delta) == label


# ── Links (D-08) ─────────────────────────────────────────────────────────────


def test_org_pr_url_only_for_a_plain_repo_of_the_org():
    assert org_pr_url("org/api", 12, "org") == "https://github.com/org/api/pull/12"
    assert org_pr_url("Org/api.v2_x-y", 3, "ORG") == "https://github.com/Org/api.v2_x-y/pull/3"
    assert org_pr_url("other/api", 12, "org") is None
    assert org_pr_url("org/a<b", 12, "org") is None
    assert org_pr_url("org/a b", 12, "org") is None
    assert org_pr_url("org/api/extra", 12, "org") is None
    assert org_pr_url("org/api", 12, "") is None
