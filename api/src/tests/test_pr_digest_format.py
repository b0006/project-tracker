"""The PR digest's Telegram HTML, pure (Phase 12, PRD-02, PRD-03; D-02, D-08, D-10, D-15): the
copy, the neutralised people-written text, org-only links, the caps, the plain overflow line and
the UTF-16 budget. No database, no settings: the org, the time and the budget are passed in.
"""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from src.core.pr_digest import PrRow, Selection
from src.integrations import pr_digest_format as fmt
from src.integrations.telegram_cards import FULLWIDTH_AT, FULLWIDTH_SLASH
from src.integrations.telegram_format import u16, visible_text

from .test_telegram_outbox import HOSTILE

ORG = "org"
NOW = datetime(2026, 11, 11, 10, tzinfo=UTC)
BUDGET = 4000
MIN_BUDGET = 500
HREF = re.compile(r'href="([^"]*)"')
ORG_PR = re.compile(r"^https://github\.com/org/[A-Za-z0-9._-]+/pull/\d+$")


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
        gh_created_at=NOW - timedelta(hours=3),
        ready_at=None,
    )
    return replace(base, **kw)


def selection(new=(), waiting=(), extra_waiting=0) -> Selection:
    """New and Waiting as given; `waiting_ids` counts the waiting rows of both, plus
    `extra_waiting` more (New rows that wait are counted, as `select` does)."""
    new, waiting = tuple(new), tuple(waiting)
    ids = [p.id for p in new if p.review_state == "review_required" and not p.draft]
    ids += [p.id for p in waiting]
    ids += list(range(10_000, 10_000 + extra_waiting))
    return Selection(
        new=new,
        waiting=waiting,
        trigger=True,
        seq=max([0, *(p.id for p in new + waiting)]),
        waiting_ids=tuple(sorted(ids)),
    )


def render(sel: Selection, budget: int = BUDGET) -> str:
    return fmt.render(sel, org=ORG, now=NOW, budget=budget)


def assert_balanced(text: str) -> None:
    assert text.count("<b>") == text.count("</b>")
    assert text.count("<a ") == text.count("</a>")
    # Only the bot's own tags are left: every other `<` is escaped.
    assert re.sub(r"</?b>|<a href=\"[^\"]*\">|</a>", "", text).count("<") == 0


def assert_only_org_links(text: str) -> None:
    for href in HREF.findall(text):
        assert ORG_PR.match(href), href


# ── The copy (D-10) ──────────────────────────────────────────────────────────


def test_the_english_copy_is_exact():
    assert (
        fmt.header_text(3, 2)
        == "PR digest \N{MIDDLE DOT} 3 new \N{MIDDLE DOT} 2 waiting for review"
    )
    assert fmt.more_line(4) == "\N{HORIZONTAL ELLIPSIS}and 4 more"
    assert (fmt.HEADING_NEW, fmt.HEADING_WAITING) == ("New", "Waiting for review")
    assert (fmt.SECTION_MAX, fmt.TITLE_MAX) == (10, 100)

    text = render(
        selection(
            new=[
                pr(12, title="Add login rate limit", draft=True, review_state="none"),
                pr(
                    14,
                    title="Fix the cycle close",
                    author_login="bob",
                    state="merged",
                    review_state="none",
                    gh_created_at=NOW - timedelta(minutes=20),
                ),
                pr(15, title="Ready one", gh_created_at=NOW - timedelta(hours=1, minutes=1)),
            ],
            waiting=[
                pr(
                    9,
                    repo="org/web",
                    title="Fix sidebar",
                    author_login="carol",
                    gh_created_at=NOW - timedelta(days=4),
                    ready_at=NOW - timedelta(days=2),
                ),
            ],
        )
    )
    assert text == "\n".join(
        [
            "<b>PR digest \N{MIDDLE DOT} 3 new \N{MIDDLE DOT} 2 waiting for review</b>",
            "<b>New</b>",
            '<a href="https://github.com/org/api/pull/12">api#12</a> Add login rate limit'
            " \N{EM DASH} alice (3h) \N{MIDDLE DOT} draft",
            '<a href="https://github.com/org/api/pull/14">api#14</a> Fix the cycle close'
            " \N{EM DASH} bob (&lt;1h) \N{MIDDLE DOT} merged",
            '<a href="https://github.com/org/api/pull/15">api#15</a> Ready one'
            " \N{EM DASH} alice (1h) \N{MIDDLE DOT} waiting for review",
            "<b>Waiting for review</b>",
            '<a href="https://github.com/org/web/pull/9">web#9</a> Fix sidebar'
            " \N{EM DASH} carol (2d)",
        ]
    )


def test_a_section_without_prs_is_left_out():
    only_waiting = render(selection(waiting=[pr(1)]))
    assert "<b>New</b>" not in only_waiting
    assert "<b>Waiting for review</b>" in only_waiting
    only_new = render(selection(new=[pr(1, draft=True, review_state="none")]))
    assert only_new.split("\n")[0] == (
        "<b>PR digest \N{MIDDLE DOT} 1 new \N{MIDDLE DOT} 0 waiting for review</b>"
    )
    assert "Waiting for review</b>" not in only_new


# ── People-written text (PRD-03, D-08) ───────────────────────────────────────


def test_hostile_titles_logins_and_repos_are_neutralised():
    title = f"{HOSTILE} /stop now\x07 ping @alice"
    text = render(selection(new=[pr(1, title=title, author_login="@evil/stop", repo="org/<api>&")]))
    assert "Fix &lt;script&gt; &amp;" in text
    assert "<script>" not in text
    assert f"{FULLWIDTH_SLASH}stop now ping {FULLWIDTH_AT}alice" in text
    assert f"{FULLWIDTH_AT}evil/stop" in text
    assert "\x07" not in text
    assert "@" not in text
    # The repo is not a plain org repo: shown escaped, in full, with no link.
    assert "org/&lt;api&gt;&amp;#1" in text
    assert "href" not in text
    assert_balanced(text)


def test_only_org_repos_get_a_link():
    text = render(
        selection(
            new=[
                pr(1, repo="org/api"),
                pr(2, repo="other/api"),
                pr(3, repo="org/a b"),
                pr(4, repo="ORG/web.v2"),
            ]
        )
    )
    lines = text.split("\n")
    assert lines[2].startswith('<a href="https://github.com/org/api/pull/1">api#1</a> ')
    assert lines[3].startswith("other/api#2 ")
    assert lines[4].startswith("org/a b#3 ")
    assert lines[5].startswith('<a href="https://github.com/ORG/web.v2/pull/4">web.v2#4</a> ')
    assert HREF.findall(text) == [
        "https://github.com/org/api/pull/1",
        "https://github.com/ORG/web.v2/pull/4",
    ]


def test_a_long_title_is_cut_on_words_before_escaping():
    words = render(selection(new=[pr(1, title="word " * 40)]))
    shown = words.split("\n")[2].split("</a> ", 1)[1].split(" \N{EM DASH} ")[0]
    assert len(shown) <= fmt.TITLE_MAX
    assert shown.endswith("\N{HORIZONTAL ELLIPSIS}") and "wor\N{HORIZONTAL ELLIPSIS}" not in shown

    amps = render(selection(new=[pr(1, title="&" * 150)]))
    # Cut on the plain text, then escaped: whole entities only.
    assert "&amp;" * 99 + "\N{HORIZONTAL ELLIPSIS}" in amps
    assert re.search(r"&(?!amp;|lt;|gt;)", amps) is None


# ── Caps, the overflow line and the budget (D-02, D-15) ──────────────────────


def test_each_section_shows_ten_rows_then_a_plain_overflow_line():
    new = [pr(i) for i in range(1, 13)]
    waiting = [pr(i, gh_created_at=NOW - timedelta(days=2)) for i in range(101, 116)]
    text = render(selection(new=new, waiting=waiting))
    lines = text.split("\n")
    assert lines[0] == "<b>PR digest \N{MIDDLE DOT} 12 new \N{MIDDLE DOT} 27 waiting for review</b>"
    assert lines[1] == "<b>New</b>"
    assert all(f"api#{i}</a>" in lines[1 + i] for i in range(1, 11))
    assert lines[12] == "\N{HORIZONTAL ELLIPSIS}and 2 more"
    assert lines[13] == "<b>Waiting for review</b>"
    assert all(f"api#{100 + i}</a>" in lines[13 + i] for i in range(1, 11))
    assert lines[24] == "\N{HORIZONTAL ELLIPSIS}and 5 more"
    assert len(lines) == 25
    assert_only_org_links(text)
    assert_balanced(text)


def _heavy(n: int, start: int) -> list[PrRow]:
    return [
        pr(
            start + i,
            repo="org/" + "r" * 60,
            title="\N{GRINNING FACE}" * 150,
            author_login="x" * 39,
        )
        for i in range(n)
    ]


def _counts(text: str) -> tuple[list[int], list[int]]:
    """Rows shown and overflow counts per section, in order."""
    shown: list[int] = []
    more: list[int] = []
    for line in text.split("\n")[1:]:
        if line.startswith("<b>"):
            shown.append(0)
            more.append(0)
        elif line.startswith("\N{HORIZONTAL ELLIPSIS}and "):
            more[-1] = int(line.split()[1])
        else:
            shown[-1] += 1
    return shown, more


def test_astral_titles_and_long_logins_stay_within_the_default_budget():
    sel = selection(new=_heavy(10, 1), waiting=_heavy(10, 101))
    text = render(sel)
    assert u16(visible_text(text)) <= BUDGET
    shown, more = _counts(text)
    assert [s + m for s, m in zip(shown, more, strict=True)] == [10, 10]
    assert 0 < sum(shown) < 20  # the budget cut some rows, and both sections got rows
    assert all(s > 0 for s in shown)
    assert_balanced(text)
    assert_only_org_links(text)


def test_the_minimum_budget_still_fits_with_fewer_rows():
    sel = selection(new=_heavy(10, 1), waiting=_heavy(10, 101))
    default_shown, _ = _counts(render(sel))
    text = render(sel, budget=MIN_BUDGET)
    assert u16(visible_text(text)) <= MIN_BUDGET
    shown, more = _counts(text)
    assert [s + m for s, m in zip(shown, more, strict=True)] == [10, 10]
    assert sum(shown) < sum(default_shown)
    assert sum(more) > 0
    assert_balanced(text)
    assert_only_org_links(text)


def test_the_overflow_line_never_carries_a_link():
    text = render(selection(new=[pr(i) for i in range(1, 30)]), budget=MIN_BUDGET)
    for line in text.split("\n"):
        if line.startswith("\N{HORIZONTAL ELLIPSIS}and "):
            assert "<" not in line and "http" not in line
