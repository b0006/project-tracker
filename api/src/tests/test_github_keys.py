"""Which tickets a branch, PR or commit names (GH-03; D-11, D-12). Pure table, no DB.

The one key regex is the report rule's `(?<![A-Za-z0-9])UL-(\\d+)(?!\\d)`, case-insensitive. A key
in the head ref or title drives; a body or commit key drives only right after a closing keyword;
a revert drives nothing.
"""

from __future__ import annotations

import pytest

from src.core import github_keys
from src.core.ticket_keys import _MAX_ID


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param("ul-9", {9}, id="lower"),
        pytest.param("UL-9", {9}, id="upper"),
        pytest.param("Ul-9", {9}, id="mixed"),
        pytest.param("XUL-9", set(), id="letter-before"),
        pytest.param("1UL-9", set(), id="digit-before"),
        pytest.param("UL-90", {90}, id="longer-number-is-its-own-key"),
        pytest.param("UL-9x", {9}, id="letter-after"),
        pytest.param("feat/UL-42-login", {42}, id="branch"),
        pytest.param("UL-1 UL-8 First change", {1, 8}, id="two"),
        pytest.param("(UL-3), [ul-4].", {3, 4}, id="punctuation"),
        pytest.param("UL-007", {7}, id="leading-zeros"),
        pytest.param("UL-0", set(), id="zero"),
        pytest.param(f"UL-{_MAX_ID}", {_MAX_ID}, id="cap"),
        pytest.param(f"UL-{_MAX_ID + 1}", set(), id="above-cap"),
        pytest.param("UL-" + "9" * 5000, set(), id="huge-number-no-error"),
        # WR-03: CPython counts leading zeros toward its 4300-digit int() limit.
        pytest.param("UL-" + "0" * 5000 + "1", {1}, id="huge-leading-zeros-no-error"),
        pytest.param("UL-" + "0" * 5000 + "1" * 10, set(), id="huge-zeros-then-too-long"),
        pytest.param("UL-", set(), id="no-digits"),
        pytest.param("", set(), id="empty"),
        pytest.param(None, set(), id="none"),
    ],
)
def test_keys_in(text, expected):
    assert github_keys.keys_in(text) == expected


@pytest.mark.parametrize(
    ("body", "drive", "link"),
    [
        pytest.param("closes UL-6", {6}, set(), id="closes"),
        pytest.param("Fixes: UL-6", {6}, set(), id="fixes-colon"),
        pytest.param("resolved UL-6", {6}, set(), id="resolved"),
        pytest.param("close UL-6", {6}, set(), id="close"),
        pytest.param("FIXED  UL-6", {6}, set(), id="fixed-upper-two-spaces"),
        pytest.param("Resolves:\tul-6", {6}, set(), id="resolves-tab-lower"),
        pytest.param("fix UL-6 and UL-7", {6}, {7}, id="only-the-next-key"),
        pytest.param("see UL-7", set(), {7}, id="see-links"),
        pytest.param("prefixes UL-6", set(), {6}, id="keyword-inside-a-word"),
        pytest.param("closing UL-6", set(), {6}, id="not-a-keyword"),
        pytest.param("closes UL-6, see UL-7", {6}, {7}, id="real-fixture-body"),
    ],
)
def test_pr_body_keys(body, drive, link):
    assert github_keys.pr_keys("chore/thing", "Thing", body) == (drive, link)


def test_leading_zero_flood_does_not_poison_a_pr():
    """WR-03: one crafted `UL-000…` key in a PR body or commit must not raise (a ValueError made
    every delivery of the PR fail five times and end `failed`)."""
    flood = "UL-" + "0" * 5000 + "7"
    assert github_keys.pr_keys("chore/thing", "Thing", f"closes {flood} and {flood}") == (
        {7},
        set(),
    )
    assert github_keys.commit_keys([f"see {flood}", "fixes UL-" + "0" * 9000 + "8"]) == ({8}, {7})


def test_pr_keys_head_ref_and_title_drive():
    assert github_keys.pr_keys("feat/UL-1-first-branch", "UL-1 UL-8 First change", None) == (
        {1, 8},
        set(),
    )
    # A body key that already drives from the title is not also link-only.
    assert github_keys.pr_keys("x", "UL-5 thing", "see UL-5") == ({5}, set())
    assert github_keys.pr_keys("chore/failci-thing", "Fix thing for ul-9", "") == ({9}, set())


@pytest.mark.parametrize(
    ("head_ref", "title"),
    [
        pytest.param(
            "revert-1-feat/UL-1-first-branch", 'Revert "UL-1 UL-8 First change"', id="both"
        ),
        pytest.param("revert-1-feat/UL-1-first-branch", "UL-1 again", id="branch-only"),
        pytest.param("feat/UL-1-x", 'Revert "UL-1 First change"', id="title-only"),
    ],
)
def test_a_revert_drives_nothing_and_links_everything(head_ref, title):
    assert github_keys.is_revert(head_ref, title) is True
    drive, link = github_keys.pr_keys(head_ref, title, "closes UL-6")
    assert drive == set()
    assert {1, 6} <= link


def test_is_revert_is_exact():
    assert github_keys.is_revert("feat/revert-ui", "Revert the thing") is False
    assert github_keys.is_revert("feat/UL-1", 'revert "UL-1"') is False


def test_branch_drives():
    assert github_keys.branch_drives("feat/UL-42-login", sender_is_bot=False) == {42}
    assert github_keys.branch_drives("feat/UL-42-login", sender_is_bot=True) == set()
    assert github_keys.branch_drives("revert-3-feat/UL-42-login", sender_is_bot=False) == set()
    assert github_keys.branch_drives("main", sender_is_bot=False) == set()


def test_commit_keys():
    assert github_keys.commit_keys(["closes UL-3", "touch UL-4"]) == ({3}, {4})
    assert github_keys.commit_keys(["fixes UL-3 and UL-3"]) == ({3}, set())
    assert github_keys.commit_keys([None, ""]) == (set(), set())


def test_closing_re_is_built_on_the_report_rule():
    assert github_keys.CLOSING_RE.flags & 2  # re.IGNORECASE
    assert github_keys.closing_keys("Closes UL-12, fixes ul-13; resolved: UL-14") == {12, 13, 14}
