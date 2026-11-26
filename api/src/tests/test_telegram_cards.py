"""The bot's plain-text answers (Phase 10, D-08, D-09, D-10, D-24): `safe` makes people-written
text inert (no pings, no tappable commands, no control or bidi characters), `size_of` mirrors the
UI's size rule, and `render_cards` lays out the `/t` card within the UTF-16 budget.

`telegram_cards` is pure, so these tests need no database and no Bot API.
"""

from __future__ import annotations

import pytest

from src.integrations.telegram_cards import (
    BLOCKER_MAX,
    CARD_TITLE_MAX,
    FIND_CAP,
    FIND_MORE,
    LINK_TO_USE_ME,
    LIST_CAP,
    MORE_REFS,
    TITLE_IN_LIST,
    USAGE_FIND,
    USAGE_PHASE,
    BlockedRow,
    BlockedView,
    CardView,
    DailyView,
    FindRow,
    FreeRow,
    MeView,
    PersonLine,
    PhaseCard,
    PrLine,
    PrRow,
    ReviewView,
    RoadmapRow,
    Section,
    StuckLine,
    TicketRef,
    WeekRow,
    WeekView,
    fit_lines,
    fit_sections,
    not_found,
    phase_not_found,
    render_blocked,
    render_cards,
    render_daily,
    render_find,
    render_free,
    render_me,
    render_phase,
    render_review,
    render_roadmap,
    render_stuck,
    render_tz,
    render_week,
    render_who,
    safe,
    short,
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


@pytest.mark.parametrize(
    "hidden",
    [
        "\u061c",  # ARABIC LETTER MARK (bidi)
        "\u200b",  # ZERO WIDTH SPACE
        "\u2060",  # WORD JOINER
        "\u2061",
        "\u2062",
        "\u2063",
        "\u2064",  # INVISIBLE PLUS
        "\ufeff",  # BOM / ZERO WIDTH NO-BREAK SPACE
        "\ufff9",  # INTERLINEAR ANNOTATION ANCHOR
        "\ufffb",  # INTERLINEAR ANNOTATION TERMINATOR
    ],
)
def test_safe_drops_the_hidden_characters_the_meeting_title_rule_refuses(hidden: str):
    """Review IN-01: the same hidden set as `meeting_service._TITLE_HIDDEN`, so two titles never
    look alike and no mark reorders a line; an `@` behind one is still neutralised."""
    assert safe(f"UL{hidden}-1 a{hidden}b {hidden}@ivan") == f"UL-1 ab {AT}ivan"


def test_safe_keeps_the_zero_width_joiner_and_non_joiner():
    joined = "\N{WOMAN}\u200d\N{PERSONAL COMPUTER}"  # an emoji sequence needs the joiner
    assert safe(f"{joined} a\u200cb") == f"{joined} a\u200cb"


def test_safe_drops_every_character_of_the_meeting_title_deny_list():
    from src.services.meeting_service import _TITLE_HIDDEN

    for ch in _TITLE_HIDDEN:
        assert safe(f"a{ch}b") == "ab", hex(ord(ch))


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


# ── List answers (D-08, D-11) ────────────────────────────────────────────────

LIST_LINK = "https://tracker.example/team"


def test_fit_lines_cuts_at_the_cap_and_counts_the_rest():
    rows = [f"row {i}" for i in range(20)]
    text = fit_lines("H", rows, cap=15, link=LIST_LINK, budget=BUDGET)
    assert text.split("\n") == ["H", *rows[:15], f"…and 5 more → {LIST_LINK}"]


def test_fit_lines_under_the_cap_ends_with_the_bare_link():
    rows = ["a", "b", "c"]
    assert fit_lines("H", rows, cap=15, link=LIST_LINK, budget=BUDGET) == "\n".join(
        ["H", "a", "b", "c", LIST_LINK]
    )


def test_fit_lines_stops_at_the_budget_and_counts_what_is_left():
    rows = [EMOJI * 300 + f" {i}" for i in range(15)]  # 600+ UTF-16 units each
    text = fit_lines("H", rows, cap=15, link=LIST_LINK, budget=BUDGET)
    lines = text.split("\n")
    assert u16(text) <= BUDGET
    shown = len(lines) - 2
    assert 0 < shown < 15
    assert lines[1 : 1 + shown] == rows[:shown]
    assert lines[-1] == f"…and {15 - shown} more → {LIST_LINK}"


def test_fit_lines_cuts_a_single_row_longer_than_the_budget():
    text = fit_lines("H", [EMOJI * 5000, "next"], cap=15, link=LIST_LINK, budget=BUDGET)
    lines = text.split("\n")
    assert u16(text) <= BUDGET
    assert lines[0] == "H"
    assert lines[1].startswith(EMOJI)
    assert lines[-1] == f"…and 1 more → {LIST_LINK}"


@pytest.mark.parametrize("budget", [200, 500, 1000, 4000])
def test_fit_sections_headings_are_not_rows_and_the_budget_holds(budget: int):
    sections = [
        Section("IN_PROGRESS", tuple(f"UL-{i} {EMOJI * 20}" for i in range(10))),
        Section("TODO", tuple(f"UL-{i} {EMOJI * 20}" for i in range(10, 30))),
    ]
    text = fit_sections("Week", sections, cap=15, link=LIST_LINK, budget=budget)
    lines = text.split("\n")
    assert u16(text) <= budget
    rows = [line for line in lines if line.startswith("UL-")]
    assert len(rows) <= 15
    assert lines[-1] == f"…and {30 - len(rows)} more → {LIST_LINK}"
    if budget == 4000:
        assert len(rows) == 15
        assert lines.count("IN_PROGRESS") == 1 and lines.count("TODO") == 1
    # A heading never stands without a row under it.
    for i, line in enumerate(lines[:-1]):
        if line in ("IN_PROGRESS", "TODO"):
            assert lines[i + 1].startswith("UL-")


def test_short_cuts_and_neutralises_the_title():
    ref = TicketRef("UL-1", "ask @ivan to run /deploy " + "word " * 30, "TODO")
    out = short(ref)
    assert out.startswith(f"UL-1 ask {AT}ivan to run {SLASH}deploy ")
    assert len(out) <= len("UL-1 ") + TITLE_IN_LIST
    assert out.endswith("…")


def _ref(n: int, title: str = "Work", status: str = "IN_PROGRESS") -> TicketRef:
    return TicketRef(f"UL-{n}", title, status)


def test_render_who_rows_in_the_given_order():
    people = [
        PersonLine(
            "Alice", current=(_ref(1, "Login"),), in_review=(_ref(2, "Signup", "IN_REVIEW"),)
        ),
        PersonLine("Bob", free=True, next=_ref(3, "Docs", "TODO")),
        PersonLine("Carol", blocked=(_ref(4, "Held", "BLOCKED"),), free=True),
        PersonLine("Dan", free=True),
        PersonLine("Eve"),
    ]
    text = render_who("2026-W46", people, link=LIST_LINK, budget=BUDGET)
    assert text.split("\n") == [
        "Who's on what · Week 2026-W46",
        "Alice: UL-1 Login (IN_PROGRESS); in review UL-2 Signup",
        "Bob: free · next UL-3 Docs",
        "Carol: blocked UL-4 Held; free",
        "Dan: free",
        "Eve: nothing in progress",
        LIST_LINK,
    ]


def test_render_who_neutralises_names_and_caps_people():
    people = [PersonLine(f"Ivan @boss{i}", free=True) for i in range(LIST_CAP + 3)]
    text = render_who("2026-W46", people, link=LIST_LINK, budget=BUDGET)
    lines = text.split("\n")
    assert lines[1] == f"Ivan {AT}boss0: free"
    assert len(lines) == 1 + LIST_CAP + 1
    assert lines[-1] == f"…and 3 more → {LIST_LINK}"
    assert "@" not in text


def test_render_who_stays_within_the_budget_with_emoji_titles():
    many = tuple(_ref(i, EMOJI * 60) for i in range(20))
    people = [PersonLine(f"P{i} {EMOJI}", current=many) for i in range(40)]
    text = render_who("2026-W46", people, link=LIST_LINK, budget=BUDGET)
    assert u16(text) <= BUDGET
    assert text.split("\n")[-1].startswith("…and ")


def test_render_stuck_rows_and_reasons():
    lines = [
        StuckLine(_ref(5, "Old"), days=4, assignees=("Alice",)),
        StuckLine(_ref(6, "One"), days=1, assignees=("Alice", "Bob")),
        StuckLine(
            _ref(7, "Named", "TODO"), blocker_by="Bob @x", blocker_day="2026-11-11", assignees=()
        ),
        StuckLine(_ref(8, "Both"), days=5, blocker_by="Bob", blocker_day="2026-11-10"),
    ]
    text = render_stuck(lines, link=LIST_LINK, budget=BUDGET)
    assert text.split("\n") == [
        "Stuck tickets",
        "UL-5 Old · IN_PROGRESS · stuck 4 days · Alice",
        "UL-6 One · IN_PROGRESS · stuck 1 day · Alice, Bob",
        f"UL-7 Named · TODO · daily blocker (Bob {AT}x, 2026-11-11) · Unassigned",
        "UL-8 Both · IN_PROGRESS · stuck 5 days · daily blocker (Bob, 2026-11-10) · Unassigned",
        LIST_LINK,
    ]
    assert render_stuck([], link=LIST_LINK, budget=BUDGET) == f"Nothing is stuck.\n{LIST_LINK}"


def test_render_review_header_words_and_rows():
    pr = PrRow(("UL-7", "UL-8"), "Fix @ops /deploy", "ivan-gh", "changes_requested", "pending")
    view = ReviewView(count=3, limit=5, full=False, over=False, prs=(pr,))
    assert render_review(view, link=LIST_LINK, budget=BUDGET).split("\n") == [
        "Review queue: 3 of 5",
        f"UL-7, UL-8 · Fix {AT}ops {SLASH}deploy · ivan-gh · changes requested · CI running",
        LIST_LINK,
    ]
    bare = PrRow(("UL-9",), "  ", None, "none", "none")
    view = ReviewView(count=5, limit=5, full=True, over=False, prs=(bare,))
    assert render_review(view, link=LIST_LINK, budget=BUDGET).split("\n")[:2] == [
        "Review queue: 5 of 5 · full",
        "UL-9 · (no title) · unknown author",
    ]


def test_render_daily_cuts_blockers_and_skips_the_heading_without_any():
    long = "waiting on @devops for UL-9 deploy access, see /stop " + "word " * 40
    view = DailyView(
        day="2026-11-10",
        posted=2,
        expected=3,
        missing=("Carol @c",),
        blockers=(("Alice", long),),
    )
    lines = render_daily(view, link=LIST_LINK, budget=BUDGET).split("\n")
    assert lines[:3] == [
        "Daily · 2026-11-10 · posted 2 of 3",
        f"Not posted yet: Carol {AT}c",
        "Blockers:",
    ]
    cut = lines[3].removeprefix("Alice: ")
    assert cut.startswith(f"waiting on {AT}devops for UL-9 deploy access, see {SLASH}stop word")
    assert len(cut) <= BLOCKER_MAX and cut.endswith("…")
    assert lines[4] == LIST_LINK
    quiet = DailyView(day="2026-11-10", posted=3, expected=3)
    assert render_daily(quiet, link=LIST_LINK, budget=BUDGET) == (
        f"Daily · 2026-11-10 · posted 3 of 3\n{LIST_LINK}"
    )


def test_render_daily_keeps_the_keys_a_long_blocker_cut_off():
    """D-04, review WR-02: a key after the cut is named again in parentheses, once, in order;
    a key the cut kept is not repeated, and the line names at most five lost keys."""
    long = (
        "Waiting for the backend team to finish the auth refactor and the deployment pipeline "
        "review (UL-3), then I can continue with UL-77 and ul-80, and UL-77 again"
    )
    view = DailyView(day="2026-11-10", posted=1, expected=1, blockers=(("Alice", long),))
    row = render_daily(view, link=LIST_LINK, budget=BUDGET).split("\n")[2]
    cut, keys = row.removeprefix("Alice: ").rsplit(" (", 1)
    assert len(cut) <= BLOCKER_MAX and cut.endswith("…")
    assert "UL-3" in cut
    assert keys == "UL-77, UL-80)"

    many = "word " * 40 + " ".join(f"UL-{n}" for n in range(1, 9))
    view = DailyView(day="2026-11-10", posted=1, expected=1, blockers=(("Bob", many),))
    row = render_daily(view, link=LIST_LINK, budget=BUDGET).split("\n")[2]
    assert row.endswith("(UL-1, UL-2, UL-3, UL-4, UL-5, …)")

    short_one = "Blocked on UL-9"
    view = DailyView(day="2026-11-10", posted=1, expected=1, blockers=(("Carol", short_one),))
    assert render_daily(view, link=LIST_LINK, budget=BUDGET).split("\n")[2] == (
        "Carol: Blocked on UL-9"
    )


def _emoji(i: int) -> str:
    return f"{EMOJI * 70} @x{i}"


@pytest.mark.parametrize("which", ["stuck", "review", "daily"])
def test_forty_emoji_rows_stay_within_the_budget(which: str):
    if which == "stuck":
        text = render_stuck(
            [StuckLine(_ref(i, _emoji(i)), days=9, assignees=(_emoji(i),) * 3) for i in range(40)],
            link=LIST_LINK,
            budget=BUDGET,
        )
    elif which == "review":
        prs = tuple(
            PrRow((f"UL-{i}",), _emoji(i), _emoji(i), "review_required", "failure")
            for i in range(40)
        )
        text = render_review(
            ReviewView(count=40, limit=5, full=True, over=True, prs=prs),
            link=LIST_LINK,
            budget=BUDGET,
        )
    else:
        view = DailyView(
            day="2026-11-10",
            posted=40,
            expected=80,
            missing=tuple(_emoji(i) for i in range(40)),
            blockers=tuple((_emoji(i), _emoji(i) * 3) for i in range(40)),
        )
        text = render_daily(view, link=LIST_LINK, budget=BUDGET)
    assert u16(text) <= BUDGET
    last = text.split("\n")[-1]
    assert last.startswith("…and ") and last.endswith(f" more → {LIST_LINK}")
    assert "@" not in text


def test_render_week_groups_and_empty_groups_left_out():
    view = WeekView(
        key="2026-W46",
        done=2,
        total=9,
        groups=(
            ("IN_PROGRESS", (WeekRow(_ref(1, "Build"), ("Alice", "Bob @b")),)),
            ("IN_REVIEW", ()),
            ("BLOCKED", (WeekRow(_ref(2, "Held", "BLOCKED")),)),
            ("TODO", ()),
        ),
    )
    assert render_week(view, link=LIST_LINK, budget=BUDGET).split("\n") == [
        "Week 2026-W46 · 2 of 9 done",
        "IN_PROGRESS",
        f"UL-1 Build · Alice, Bob {AT}b",
        "BLOCKED",
        "UL-2 Held · Unassigned",
        LIST_LINK,
    ]
    empty = WeekView(key="2026-W46", done=0, total=0)
    assert render_week(empty, link=LIST_LINK, budget=BUDGET) == (
        f"Week 2026-W46 · 0 of 0 done\nNo open tickets this week.\n{LIST_LINK}"
    )


def test_render_free_rows_and_empty():
    rows = [
        FreeRow(_ref(20, "Ready", "TODO"), size="M"),
        FreeRow(_ref(21, "Waits", "TODO"), ready=False, blocked_by=("UL-3", "UL-4")),
    ]
    assert render_free("2026-W46", rows, link=LIST_LINK, budget=BUDGET).split("\n") == [
        "Unassigned tickets · Week 2026-W46",
        "UL-20 Ready · size M · \N{CHECK MARK} ready",
        "UL-21 Waits · \N{BALLOT X} waits for UL-3, UL-4",
        LIST_LINK,
    ]
    assert render_free("2026-W46", [], link=LIST_LINK, budget=BUDGET) == (
        f"No unassigned tickets this week.\n{LIST_LINK}"
    )


def test_render_blocked_sections_and_empty():
    view = BlockedView(
        week_key="2026-W46",
        blocked=(
            BlockedRow(_ref(1, "Held", "BLOCKED"), ("Alice",), ("UL-9",)),
            BlockedRow(_ref(2, "Stopped", "BLOCKED")),
        ),
        waiting=(BlockedRow(_ref(3, "Next", "TODO"), blocked_by=("UL-8",)),),
    )
    assert render_blocked(view, link=LIST_LINK, budget=BUDGET).split("\n") == [
        "Blocked and waiting · Week 2026-W46",
        "Blocked",
        "UL-1 Held · Alice · waits for UL-9",
        "UL-2 Stopped · Unassigned",
        "Waiting on other tickets",
        "UL-3 Next · TODO · waits for UL-8",
        LIST_LINK,
    ]
    only_waiting = BlockedView(week_key="2026-W46", waiting=view.waiting)
    assert "Blocked\n" not in render_blocked(only_waiting, link=LIST_LINK, budget=BUDGET)
    assert render_blocked(BlockedView(week_key="2026-W46"), link=LIST_LINK, budget=BUDGET) == (
        f"Nothing is blocked this week.\n{LIST_LINK}"
    )


@pytest.mark.parametrize("which", ["week", "free", "blocked"])
def test_forty_emoji_cycle_rows_stay_within_the_budget(which: str):
    refs = [_ref(i, _emoji(i)) for i in range(40)]
    if which == "week":
        rows = tuple(WeekRow(r, (_emoji(0),) * 4) for r in refs)
        view = WeekView("2026-W46", 0, 40, (("IN_PROGRESS", rows[:20]), ("TODO", rows[20:])))
        text = render_week(view, link=LIST_LINK, budget=BUDGET)
    elif which == "free":
        rows_f = [FreeRow(r, "XL", False, tuple(f"UL-{n}" for n in range(30))) for r in refs]
        text = render_free("2026-W46", rows_f, link=LIST_LINK, budget=BUDGET)
    else:
        rows_b = tuple(BlockedRow(r, (_emoji(0),) * 4, ("UL-1", "UL-2")) for r in refs)
        text = render_blocked(
            BlockedView("2026-W46", rows_b[:20], rows_b[20:]), link=LIST_LINK, budget=BUDGET
        )
    assert u16(text) <= BUDGET
    lines = text.split("\n")
    assert len([line for line in lines if line.startswith("UL-")]) <= LIST_CAP
    last = lines[-1]
    assert last.startswith("…and ") and last.endswith(f" more → {LIST_LINK}")
    assert "@" not in text


# ── /me (D-11) ───────────────────────────────────────────────────────────────

HOME = "https://tracker.example/"


def _me(**kw) -> MeView:
    base = {
        "name": "Alice",
        "week_key": "2026-W46",
        "groups": (
            ("IN_PROGRESS", (TicketRef("UL-1", "Login @form", "IN_PROGRESS"),)),
            ("TODO", (TicketRef("UL-2", "Signup page", "TODO"),)),
        ),
        "reviews": (PrRow(("UL-3",), "Fix /deploy", "Bob", "review_required", "success"),),
        "mentions": None,
        "report": None,
    }
    base.update(kw)
    return MeView(**base)


def test_link_to_use_me_is_one_fixed_line():
    assert LINK_TO_USE_ME == "Link Telegram in Settings to use /me."


def test_render_me_in_the_team_chat_has_no_mentions_or_report():
    assert render_me(_me(), link=HOME, budget=BUDGET).split("\n") == [
        "Alice · Week 2026-W46",
        "IN_PROGRESS",
        f"UL-1 Login {AT}form",
        "TODO",
        "UL-2 Signup page",
        "Reviews waiting for you:",
        f"UL-3 · Fix {SLASH}deploy · Bob",
        HOME,
    ]


def test_render_me_in_private_adds_mentions_and_the_report_status():
    view = _me(mentions=(TicketRef("UL-4", "Ping @me", "TODO"),), report="draft")
    assert render_me(view, link=HOME, budget=BUDGET).split("\n") == [
        "Alice · Week 2026-W46",
        "Friday report: draft",
        "IN_PROGRESS",
        f"UL-1 Login {AT}form",
        "TODO",
        "UL-2 Signup page",
        "Reviews waiting for you:",
        f"UL-3 · Fix {SLASH}deploy · Bob",
        "Mentions:",
        f"UL-4 Ping {AT}me",
        HOME,
    ]


@pytest.mark.parametrize(
    ("status", "word"),
    [
        ("not_started", "not started"),
        ("draft", "draft"),
        ("submitted", "submitted"),
        ("edited_after_submit", "edited after submit"),
    ],
)
def test_render_me_words_the_report_status(status: str, word: str):
    text = render_me(_me(report=status, mentions=()), link=HOME, budget=BUDGET)
    assert f"Friday report: {word}" in text.split("\n")


def test_render_me_with_nothing_this_week():
    text = render_me(_me(groups=(), reviews=()), link=HOME, budget=BUDGET)
    assert text.split("\n") == [
        "Alice · Week 2026-W46",
        "Nothing assigned to you this week.",
        HOME,
    ]


def test_render_me_stays_within_the_budget_with_emoji_titles():
    many = tuple(TicketRef(f"UL-{i}", _emoji(i), "IN_PROGRESS") for i in range(40))
    view = _me(
        name=_emoji(0),
        groups=(("IN_PROGRESS", many),),
        reviews=tuple(
            PrRow((f"UL-{i}",), _emoji(i), _emoji(i), "review_required", "success")
            for i in range(40)
        ),
        mentions=many,
        report="draft",
    )
    text = render_me(view, link=HOME, budget=BUDGET)
    assert u16(text) <= BUDGET
    assert text.split("\n")[-1].startswith("…and ")
    assert "@" not in text


# ── /phase, /roadmap, /tz, /find (D-11, D-21) ────────────────────────────────

TZ = "\N{CYRILLIC CAPITAL LETTER TE}\N{CYRILLIC CAPITAL LETTER ZE}"
PHASE_LINK = "https://tracker.example/roadmap/9"


def _phase(**kw) -> PhaseCard:
    base = {
        "num": "9",
        "title": "Bot \N{EM DASH} queries, @cards",
        "status": "IN_PROGRESS",
        "done": 2,
        "total": 7,
        "ready": 3,
        "blocked": 2,
        "depends_on": ("8",),
        "blocks": ("10", "11"),
        "link": PHASE_LINK,
    }
    base.update(kw)
    return PhaseCard(**base)


def test_usage_lines_are_fixed_text():
    assert USAGE_PHASE == "Usage: /phase 9"
    assert USAGE_FIND == "Usage: /find text (2 to 100 characters)"
    assert FIND_MORE == "More matches: narrow the search."
    assert FIND_CAP == 10
    assert phase_not_found("99") == "Phase 99: not found"


def test_render_phase_with_every_line():
    assert render_phase(_phase()).split("\n") == [
        f"Phase 9 · Bot \N{EM DASH} queries, {AT}cards",
        "IN_PROGRESS · 2 of 7 tickets done",
        "Ready to start: 3 · Blocked: 2",
        "Depends on: 8 · Blocks: 10, 11",
        PHASE_LINK,
    ]


def test_render_phase_leaves_out_the_parts_it_does_not_have():
    card = _phase(done=0, total=0, ready=0, blocked=0, depends_on=(), blocks=("10",))
    assert render_phase(card).split("\n") == [
        f"Phase 9 · Bot \N{EM DASH} queries, {AT}cards",
        "IN_PROGRESS · 0 of 0 tickets done",
        "Blocks: 10",
        PHASE_LINK,
    ]
    bare = render_phase(_phase(ready=0, blocked=0, depends_on=(), blocks=()))
    assert bare.split("\n")[2:] == [PHASE_LINK]


def test_render_roadmap_caps_at_fifteen_phases():
    rows = [RoadmapRow(str(i), f"Theme {i} \N{EM DASH} a, b", "TODO", 1, 4) for i in range(20)]
    text = render_roadmap(rows, open_count=20, link=LIST_LINK, budget=BUDGET)
    lines = text.split("\n")
    assert lines[0] == "Roadmap · 20 open phases"
    assert lines[1] == "Phase 0 · Theme 0 \N{EM DASH} a, b · TODO · 1 of 4 done"
    assert len(lines) == 17
    assert lines[-1] == f"…and 5 more → {LIST_LINK}"


def test_render_roadmap_one_phase_and_none():
    one = render_roadmap(
        [RoadmapRow("5.2", "Run /stop", "IN_PROGRESS", 3, 8)],
        open_count=1,
        link=LIST_LINK,
        budget=BUDGET,
    )
    assert one.split("\n") == [
        "Roadmap · 1 open phase",
        f"Phase 5.2 · Run {SLASH}stop · IN_PROGRESS · 3 of 8 done",
        LIST_LINK,
    ]
    assert render_roadmap([], open_count=0, link=LIST_LINK, budget=BUDGET) == (
        f"No open phases.\n{LIST_LINK}"
    )


def test_render_tz_words_the_coverage():
    assert render_tz(34, 70, 12, link=LIST_LINK) == (
        f"{TZ} coverage (required items): Covered 34% · Planned 70% · "
        f"12 items without a ticket\n{LIST_LINK}"
    )
    assert render_tz(0, 0, 1, link=LIST_LINK).split("\n")[0].endswith("1 item without a ticket")


def _find(i: int, title: str = "Payment flow") -> FindRow:
    return FindRow(f"UL-{i}", "TODO", title, f"https://tracker.example/tickets/UL-{i}")


def test_render_find_rows_carry_their_links():
    text = render_find([_find(1, "Pay @ops"), _find(2)], more=False, budget=BUDGET)
    assert text.split("\n") == [
        f"UL-1 · TODO · Pay {AT}ops → https://tracker.example/tickets/UL-1",
        "UL-2 · TODO · Payment flow → https://tracker.example/tickets/UL-2",
    ]


def test_render_find_with_more_and_with_none():
    text = render_find([_find(i) for i in range(10)], more=True, budget=BUDGET)
    lines = text.split("\n")
    assert len(lines) == 11 and lines[-1] == FIND_MORE
    assert render_find([], more=False, budget=BUDGET) == "No tickets found."


def test_render_find_stays_within_the_budget():
    rows = [_find(i, _emoji(i)) for i in range(10)]
    assert u16(render_find(rows, more=True, budget=600)) <= 600
