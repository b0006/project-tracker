"""The bot's plain-text answers (Phase 10, D-08, D-09, D-10, D-24): `safe` makes people-written
text inert (no pings, no tappable commands, no control or bidi characters), `size_of` mirrors the
UI's size rule, and `render_cards` lays out the `/t` card within the UTF-16 budget.

`telegram_cards` is pure, so these tests need no database and no Bot API.
"""

from __future__ import annotations

import pytest

from src.integrations.telegram_cards import (
    CARD_TITLE_MAX,
    MORE_REFS,
    CardView,
    PrLine,
    not_found,
    render_cards,
    safe,
    size_of,
)
from src.integrations.telegram_format import u16

AT = "\N{FULLWIDTH COMMERCIAL AT}"
SLASH = "\N{FULLWIDTH SOLIDUS}"
TIMES = "\N{MULTIPLICATION SIGN}"
EMOJI = "\N{GRINNING FACE}"  # outside the BMP: 2 UTF-16 units
LINK = "https://tracker.example/tickets/UL-12"
BUDGET = 4000


def _view(**kw) -> CardView:
    base = {
        "key": "UL-12",
        "title": "Login form",
        "status": "IN_PROGRESS",
        "area": "FRONTEND",
        "assignees": ("Anna", "Ivan"),
        "link": LINK,
    }
    return CardView(**{**base, **kw})


def _lines(**kw) -> list[str]:
    return render_cards([_view(**kw)], budget=BUDGET).split("\n")


# ── safe (D-24) ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("ask @ivan to run /stop", f"ask {AT}ivan to run {SLASH}stop"),
        ("/start now", f"{SLASH}start now"),
        ("see https://x.io/a/b", "see https://x.io/a/b"),
        ("a\N{RIGHT-TO-LEFT OVERRIDE}b\x07c", "abc"),
        ("x\N{LEFT-TO-RIGHT MARK}y\N{FIRST STRONG ISOLATE}z\x85w\x00", "xyzw"),
        ("  two   spaces ", "two spaces"),
        ("line\nbreak\ttab", "line break tab"),
        (f"ship it {EMOJI}", f"ship it {EMOJI}"),
        ("1/2 done, a / b", "1/2 done, a / b"),
        ("//comment", "//comment"),
        ("email me: a@b.io", f"email me: a{AT}b.io"),
    ],
)
def test_safe(raw: str, expected: str):
    assert safe(raw) == expected


def test_safe_leaves_no_ascii_at_sign():
    assert "@" not in safe("@@a @ b@")


# ── size_of (mirrors ui/src/shared/lib/tickets/difficulty.ts) ────────────────


@pytest.mark.parametrize(
    ("labels", "expected"),
    [
        (["size:m"], "M"),
        (["SIZE: xl "], "XL"),
        (["bug", " size:xl"], None),  # a leading space fails the prefix, as in the TS rule
        (["size:XXL", "size:s"], "S"),
        ([], None),
        (["spec:login", "size:M", "bug"], "M"),  # difficulty.test.ts
        (["Size: s"], "S"),
        (["size:huge", "size:L", "size:S"], "L"),
        (["spec:login"], None),
    ],
)
def test_size_of(labels: list[str], expected: str | None):
    assert size_of(labels) == expected


# ── render_cards (D-10) ──────────────────────────────────────────────────────


def test_a_minimal_card():
    assert _lines() == [
        "UL-12 · Login form",
        "IN_PROGRESS · FRONTEND",
        "Assignees: Anna, Ivan",
        "✓ Ready",
        LINK,
    ]


def test_unassigned_and_size():
    lines = _lines(assignees=(), size="M")
    assert lines[1] == "IN_PROGRESS · FRONTEND · size M"
    assert lines[2] == "Unassigned"


def test_a_closed_ticket_has_no_readiness_line():
    lines = _lines(status="DONE", closed=True, ready=False, waiting=(("UL-3", "TODO"),))
    assert not any("Ready" in line or "Waiting" in line for line in lines)


def test_waiting_for_open_needs():
    lines = _lines(ready=False, waiting=(("UL-3", "IN_REVIEW"), ("UL-4", "TODO")))
    assert "✗ Waiting for UL-3 (IN_REVIEW), UL-4 (TODO)" in lines


@pytest.mark.parametrize(
    ("blocks", "line"),
    [(1, "Blocks 1 open ticket"), (2, "Blocks 2 open tickets"), (0, None)],
)
def test_blocks_line(blocks: int, line: str | None):
    lines = _lines(blocks_open=blocks)
    if line is None:
        assert not any(x.startswith("Blocks") for x in lines)
    else:
        assert line in lines


@pytest.mark.parametrize(
    ("kw", "line"),
    [
        (
            {"phase_num": "9", "week_key": "2026-W46", "carry_count": 2},
            f"Phase 9 · Week 2026-W46 (carried {TIMES}2)",
        ),
        ({"week_key": "2026-W46"}, "Week 2026-W46"),
        ({"phase_num": "5.2"}, "Phase 5.2"),
    ],
)
def test_phase_and_week_line(kw: dict, line: str):
    assert _lines(**kw)[3] == line


def test_no_phase_and_no_week_means_no_line():
    assert not any(x.startswith(("Phase", "Week")) for x in _lines())


@pytest.mark.parametrize(
    ("pr", "line"),
    [
        (PrLine("open", "review_required", "success", 1), "PR: open · review needed · CI passing"),
        (PrLine("draft", "none", "none", 1), "PR: draft"),
        (PrLine("open", "approved", "pending", 1), "PR: open · approved · CI running"),
        (
            PrLine("open", "changes_requested", "failure", 3),
            "PR: open · changes requested · CI failing (+2 more)",
        ),
        (PrLine("merged", "none", "success", 1), "PR: merged · CI passing"),
    ],
)
def test_pr_line(pr: PrLine, line: str):
    assert line in _lines(pr=pr)


@pytest.mark.parametrize(
    ("kw", "line"),
    [
        ({"stuck_days": 4}, "⚠ Stuck 4 days"),
        ({"stuck_days": 1}, "⚠ Stuck 1 day"),
        ({"stuck_blocker": True}, "⚠ Stuck · named in a daily blocker"),
        ({"stuck_days": 4, "stuck_blocker": True}, "⚠ Stuck 4 days · named in a daily blocker"),
    ],
)
def test_stuck_line(kw: dict, line: str):
    assert line in _lines(**kw)


def test_every_line_in_order():
    lines = _lines(
        size="L",
        phase_num="9",
        week_key="2026-W46",
        carry_count=1,
        ready=False,
        waiting=(("UL-3", "IN_REVIEW"),),
        blocks_open=2,
        pr=PrLine("open", "review_required", "success", 1),
        stuck_days=4,
    )
    assert lines == [
        "UL-12 · Login form",
        "IN_PROGRESS · FRONTEND · size L",
        "Assignees: Anna, Ivan",
        f"Phase 9 · Week 2026-W46 (carried {TIMES}1)",
        "✗ Waiting for UL-3 (IN_REVIEW)",
        "Blocks 2 open tickets",
        "PR: open · review needed · CI passing",
        "⚠ Stuck 4 days",
        LINK,
    ]


def test_people_written_text_never_pings():
    text = render_cards(
        [_view(title="ping @ivan then /stop", assignees=("@boss", "Ann"))], budget=BUDGET
    )
    assert "@" not in text.replace(LINK, "")
    assert f"ping {AT}ivan then {SLASH}stop" in text
    assert f"Assignees: {AT}boss, Ann" in text


def test_cards_are_separated_by_a_blank_line_and_notes_follow():
    text = render_cards(
        [_view(), _view(key="UL-13", link=LINK.replace("12", "13"))],
        notes=(not_found("UL-999"), MORE_REFS),
        budget=BUDGET,
    )
    blocks = text.split("\n\n")
    assert len(blocks) == 3
    assert blocks[0].startswith("UL-12 · ")
    assert blocks[1].startswith("UL-13 · ")
    assert blocks[2] == "UL-999: not found\nUp to 3 tickets at a time."


def test_a_long_title_is_cut_on_a_word():
    title = "word " * 100
    first = _lines(title=title)[0]
    assert first.endswith("…")
    assert len(first) <= len("UL-12 · ") + CARD_TITLE_MAX


def test_three_long_emoji_titles_fit_and_keep_surrogate_pairs():
    views = [_view(key=f"UL-{n}", title=EMOJI * 200) for n in (1, 2, 3)]
    text = render_cards(views, budget=BUDGET)
    assert u16(text) <= BUDGET
    assert [line[:5] for line in text.split("\n") if line.startswith("UL-")] == [
        "UL-1 ",
        "UL-2 ",
        "UL-3 ",
    ]
    text.encode("utf-16-le").decode("utf-16-le")  # no lone surrogate anywhere


@pytest.mark.parametrize("budget", [500, 700, 1000])
def test_a_small_budget_drops_whole_cards_then_cuts_lines(budget: int):
    views = [_view(key=f"UL-{n}", title=EMOJI * 200) for n in (1, 2, 3)]
    text = render_cards(views, notes=(MORE_REFS,), budget=budget)
    assert u16(text) <= budget
    assert text.startswith("UL-1 · ")
    text.encode("utf-16-le").decode("utf-16-le")
