"""The DM text and the team report split (Phase 6, D-08, D-10, D-21, A9..A12; RESEARCH
Pattern 7, Pitfalls 11..14): no ticket title, name, comment or report can break a message's HTML,
push it past Telegram's limit, or lose or reorder a line of the report.

`telegram_format` is pure, so these tests need no Bot API, and all but one need no database (the
Copy-and-Post check reads a real team report). The fuzz is a seeded `random.Random` loop (no
hypothesis), as the research prototyped.
"""

from __future__ import annotations

import random
import re
from datetime import date

import pytest

from src.core import report_format
from src.core.config import settings
from src.integrations.telegram_format import (
    DIGEST_MAX_LINES,
    HEAD_DONE,
    HEAD_PLANNED,
    HEAD_PROBLEMS,
    REASON_WORDS,
    DmInput,
    Line,
    RenderedPart,
    attr,
    cut_line,
    cut_words,
    digest,
    dm_line,
    esc,
    render,
    split_report,
    u16,
    visible_text,
)

BASE = "https://tracker.example"
DOT = "·"
DASH = "—"
MARKDOWN_V2 = "_*[]()~`>#+-=|{}.!"
HOSTILE_TITLES = [
    MARKDOWN_V2,
    "Fix <script> & \"x\" 'y'",
    "<b>bold</b> <a href='https://evil.example'>click</a> &amp; &lt;",
    "Починить вход через ссылку",
    "Deploy \U0001f680 and \U0001f468‍\U0001f469‍\U0001f467 family",
    "‏RTL mark שלום‎",
    "tab\there",
    "a > b < c & d",
    "</b></a>",
]

_TAG = re.compile(r"<(/?)([A-Za-z-]+)([^>]*)>")


def assert_bot_html(text: str) -> None:
    """Only the bot's own `<b>` and `<a href="…">` tags, balanced and not nested in a way
    Telegram refuses; no raw `<`, `>` or bare `&` in the text between them."""
    stack: list[str] = []
    for closing, name, rest in _TAG.findall(text):
        assert name in {"b", "a"}, text
        if closing:
            assert rest == "" and stack and stack[-1] == name, text
            stack.pop()
        else:
            if name == "b":
                assert rest == "", text
            else:
                assert re.fullmatch(r' href="[^"<>]*"', rest), text
            assert name not in stack, text
            stack.append(name)
    assert stack == [], text
    between = _TAG.sub("", text)
    assert "<" not in between and ">" not in between, text
    for amp in re.finditer("&", between):
        assert re.match(r"&(lt|gt|amp|quot);", between[amp.start() :]), text


def test_hostile_titles_render_as_their_literal_text_with_only_the_bots_tags():
    for title in HOSTILE_TITLES:
        for reason in ("assigned", "review_requested", "blocked_on_you", "mention"):
            item = DmInput(
                reason=reason,
                ticket_key="UL-7",
                ticket_title=title,
                actor_name="Ivan <i>",
                excerpt=title if reason == "mention" else None,
                pr_number=12 if reason in {"review_requested", "blocked_on_you"} else None,
            )
            line = dm_line(item, base_url=BASE)
            pr = " (PR #12)" if item.pr_number else ""
            expected = f"{REASON_WORDS[reason]} {DOT} UL-7 {title}{pr} {DASH} Ivan <i>"
            if reason == "mention":
                expected += f"\n“{title}”"
            assert visible_text(line) == expected
            assert_bot_html(line)
            assert f'<a href="{BASE}/tickets/UL-7">UL-7</a>' in line


def test_markup_in_names_and_excerpts_never_becomes_a_tag_and_hrefs_escape_quotes():
    item = DmInput(
        reason="mention",
        ticket_key='UL-1"><b>x',
        ticket_title="t",
        actor_name='<a href="https://evil.example">Mallory</a>',
        excerpt="<b>hi</b> & <i>there</i>",
    )
    line = dm_line(item, base_url=BASE)
    assert_bot_html(line)
    assert line.count("<b>") == 1  # the reason only
    assert line.count("<a ") == 1  # the key only
    assert f'href="{BASE}/tickets/UL-1&quot;&gt;&lt;b&gt;x"' in line
    assert '&lt;a href="https://evil.example"&gt;Mallory&lt;/a&gt;' in line
    assert "&lt;b&gt;hi&lt;/b&gt; &amp; &lt;i&gt;there&lt;/i&gt;" in line
    assert esc("'\"") == "'\""  # quote=False: no &#x27; for Telegram to guess at
    assert attr('a"b') == "a&quot;b"


def test_the_reminder_links_the_notice_path_and_never_another_host():
    ok = dm_line(DmInput(reason="report_reminder", link="/report?cycle=2026-W46"), base_url=BASE)
    assert f'<a href="{BASE}/report?cycle=2026-W46">Open it</a>' in ok
    assert visible_text(ok) == "Friday report · Your weekly report isn't submitted yet. Open it"
    for bad in ("//evil.example/x", "https://evil.example", "javascript:alert(1)", None):
        line = dm_line(DmInput(reason="report_reminder", link=bad), base_url=BASE + "/")
        assert f'<a href="{BASE}/report">Open it</a>' in line


def test_u16_counts_utf16_code_units():
    assert u16("") == 0
    assert u16("abc") == 3
    assert u16("Ж") == 1
    assert u16("\U0001f600") == 2
    assert u16("Ж\U0001f600a") == 4


def _lines(n: int) -> list[str]:
    return [
        dm_line(
            DmInput(reason="assigned", ticket_key=f"UL-{i}", ticket_title=f"t{i}"), base_url=BASE
        )
        for i in range(1, n + 1)
    ]


def test_digest_header_and_the_line_cap():
    (one,) = _lines(1)
    assert digest([one], base_url=BASE, budget=4000) == one

    two = digest(_lines(2), base_url=BASE, budget=4000)
    assert two.split("\n")[0] == f"<b>Ulbi Tracker {DOT} 2 updates</b>"
    assert len(two.split("\n")) == 3
    assert_bot_html(two)

    many = digest(_lines(14), base_url=BASE, budget=4000)
    rows = many.split("\n")
    assert rows[0] == f"<b>Ulbi Tracker {DOT} 14 updates</b>"
    assert len(rows) == 1 + DIGEST_MAX_LINES + 1
    assert visible_text(rows[-1]) == "…and 4 more in the tracker"
    assert rows[-1].endswith(f'<a href="{BASE}">tracker</a>')
    assert_bot_html(many)
    assert digest([], base_url=BASE, budget=4000) == ""


def test_a_digest_of_long_mentions_stops_at_the_budget_and_counts_the_rest():
    budget = settings.TELEGRAM_TEXT_BUDGET
    words = " ".join(["слово"] * 100)
    lines = [
        dm_line(
            DmInput(
                reason="mention",
                ticket_key=f"UL-{i}",
                ticket_title="Ж" * 200,
                actor_name="Lead",
                excerpt=cut_words(words),
            ),
            base_url=BASE,
        )
        for i in range(10)
    ]
    assert sum(u16(visible_text(line)) for line in lines) > budget  # it would overflow

    text = digest(lines, base_url=BASE, budget=budget)

    assert u16(visible_text(text)) <= budget
    assert_bot_html(text)
    shown = sum(1 for line in lines if line in text)
    more = re.search(r"…and (\d+) more in the tracker", visible_text(text))
    assert more and 0 < shown < 10
    assert shown + int(more.group(1)) == 10
    assert visible_text(text).startswith(f"Ulbi Tracker {DOT} 10 updates\n")


_ALPHABET = (
    MARKDOWN_V2
    + "<>&\"' \t\n"
    + "abcdefghijklmnopqrstuvwxyz"
    + "абвгдежзийклмнопрстуфхцчшщъыьэюяЖ"
    + "‏‎ש"
    + "\U0001f600\U0001f680…·"
)


def _hostile(rng: random.Random, n: int) -> str:
    return "".join(rng.choice(_ALPHABET) for _ in range(n))


@pytest.mark.parametrize("seed", [6, 7, 2026])
def test_fuzzed_digests_stay_within_the_budget_with_balanced_tags(seed: int):
    rng = random.Random(seed)
    budget = settings.TELEGRAM_TEXT_BUDGET
    for _ in range(200):
        lines = []
        for _ in range(rng.randint(1, 15)):
            reason = rng.choice(sorted(REASON_WORDS))
            item = DmInput(
                reason=reason,
                ticket_key=f"UL-{rng.randint(1, 99999)}",
                ticket_title=_hostile(rng, rng.randint(1, 500)),
                actor_name=_hostile(rng, rng.randint(0, 200)) or None,
                excerpt=cut_words(_hostile(rng, rng.randint(0, 600))) or None,
                pr_number=rng.choice([None, rng.randint(1, 5000)]),
                link=rng.choice(["/report", "/report?cycle=2026-W46", "//evil", None]),
                # The meeting fields (Phase 7): drawn for every reason, used by the meeting ones.
                meeting_title=rng.choice([None, _hostile(rng, rng.randint(1, 120))]),
                when=rng.choice([None, _hostile(rng, rng.randint(1, 60))]),
                call_url=rng.choice(
                    [None, "https://m.example/" + _hostile(rng, 30), "javascript:x", "http://x"]
                ),
                detail=rng.choice([None, _hostile(rng, rng.randint(0, 400))]),
                lead=rng.choice([None, "24h", "15m"]),
            )
            line = dm_line(item, base_url=BASE)
            assert_bot_html(line)
            lines.append(line)
        text = digest(lines, base_url=BASE, budget=budget)
        assert u16(visible_text(text)) <= budget
        assert_bot_html(text)
        # It shows the first lines, whole and in order, and counts exactly the rest.
        more = re.search(r"\n?\u2026and (\d+) more in the <a [^>]*>tracker</a>$", text)
        rest = int(more.group(1)) if more else 0
        body = text[: more.start()] if more else text
        if len(lines) > 1:
            header = f"<b>Ulbi Tracker {DOT} {len(lines)} updates</b>"
            assert body.startswith(header)
            body = body[len(header) + 1 :]
        assert body == "\n".join(lines[: len(lines) - rest])


# ── meeting DMs (Phase 7, D-22, D-34; T-07-41) ──────────────────────────────────────────────

MEETING_WORDS = {
    "meeting_created": "New meeting",
    "meeting_changed": "Meeting moved",
    "meeting_cancelled": "Meeting cancelled",
    "meeting_reminder": "Reminder",
    "meeting_rsvp": "Can't make it",
}


def test_the_five_meeting_reasons_have_their_words():
    assert {r: REASON_WORDS[r] for r in MEETING_WORDS} == MEETING_WORDS


def test_a_hostile_meeting_title_and_call_link_render_escaped():
    item = DmInput(
        reason="meeting_created",
        meeting_title='<b>x</b> & "y"',
        when="Thu 12 Nov 20:00",
        call_url='https://meet.example.com/a?b=1&c="2"',
        link="/meetings?occ=1:2026-11-12",
    )
    line = dm_line(item, base_url=BASE)
    assert_bot_html(line)
    assert line == (
        f'<b>New meeting</b> {DOT} &lt;b&gt;x&lt;/b&gt; &amp; "y" {DOT} Thu 12 Nov 20:00'
        f' {DOT} <a href="https://meet.example.com/a?b=1&amp;c=&quot;2&quot;">Join</a>'
        f' {DOT} <a href="{BASE}/meetings?occ=1:2026-11-12">Open</a>'
    )
    assert visible_text(line) == (
        f'New meeting {DOT} <b>x</b> & "y" {DOT} Thu 12 Nov 20:00 {DOT} Join {DOT} Open'
    )


@pytest.mark.parametrize(
    "call_url",
    [
        "javascript:alert(1)",
        "http://x",
        "HTTPS://meet.example.com/a",
        "https://meet.example.com/a b",
        " https://meet.example.com/a",
        "data:text/html,<b>x</b>",
        "",
    ],
)
def test_only_an_https_call_link_becomes_join(call_url: str):
    item = DmInput(reason="meeting_reminder", meeting_title="Retro", call_url=call_url)
    line = dm_line(item, base_url=BASE)
    assert_bot_html(line)
    assert "Join" not in line
    assert "javascript:" not in line
    assert "<a" not in line


def test_an_off_site_link_never_becomes_open():
    for link in ("//evil.example/x", "https://evil.example", "/meetings?occ=1 x", "meetings"):
        line = dm_line(DmInput(reason="meeting_created", link=link), base_url=BASE)
        assert "Open" not in line and "<a" not in line, link


@pytest.mark.parametrize("reason", sorted(MEETING_WORDS))
def test_each_meeting_reason_with_every_field_missing_is_a_sane_line(reason: str):
    line = dm_line(DmInput(reason=reason), base_url=BASE)
    assert_bot_html(line)
    assert line == f"<b>{esc(MEETING_WORDS[reason])}</b> {DOT} A meeting"
    assert "None" not in line and "\n" not in line


def test_the_15_minute_lead_reads_in_15_minutes_and_the_24h_one_adds_nothing():
    base = {"reason": "meeting_reminder", "meeting_title": "Retro", "when": "Thu 12 Nov 20:00"}
    soon = dm_line(DmInput(**base, lead="15m"), base_url=BASE)
    day = dm_line(DmInput(**base, lead="24h"), base_url=BASE)
    assert soon == f"<b>Reminder</b> {DOT} Retro {DOT} in 15 minutes {DOT} Thu 12 Nov 20:00"
    assert day == f"<b>Reminder</b> {DOT} Retro {DOT} Thu 12 Nov 20:00"
    # The lead belongs to reminders only.
    moved = dm_line(DmInput(**{**base, "reason": "meeting_changed"}, lead="15m"), base_url=BASE)
    assert "15 minutes" not in moved


def test_an_rsvp_alert_names_who_and_why_on_a_second_line_cut_on_a_word():
    item = DmInput(
        reason="meeting_rsvp",
        meeting_title="Retro",
        when="Thu 12 Nov 20:00",
        detail="Olya: At work until 21:00",
    )
    line = dm_line(item, base_url=BASE)
    assert line == (
        f"<b>Can't make it</b> {DOT} Retro {DOT} Thu 12 Nov 20:00\nOlya: At work until 21:00"
    )
    long = DmInput(reason="meeting_rsvp", detail="Olya: " + "busy " * 80)  # 406 characters
    second = dm_line(long, base_url=BASE).split("\n", 1)[1]
    assert len(second) <= 300 and second.endswith("…")
    assert second == cut_words(long.detail)
    hostile = dm_line(DmInput(reason="meeting_rsvp", detail="<b>Olya</b> & co"), base_url=BASE)
    assert_bot_html(hostile)
    assert hostile.endswith("\n&lt;b&gt;Olya&lt;/b&gt; &amp; co")


# ── the team report splitter (D-21, A9, A10, A11; Pitfalls 11, 13) ───────────

HEADER = report_format.team_header("2026-W46", date(2026, 11, 9), date(2026, 11, 13))
GRIN = "\U0001f600"  # outside the BMP: 2 UTF-16 units
_PREFIX = re.compile(r"^\((\d+)/(\d+)\)\n")


def _block(name: str, user: str, done: str = "- UL-1 A", planned: str = "", problems: str = "Нет"):
    return report_format.render_member_block(name, user, done, planned, problems)


def _strip_prefix(plain: str, k: int, n: int) -> str:
    if k == 1:
        assert not plain.startswith("(1/"), plain[:20]
        return plain
    prefix = f"({k}/{n})\n"
    assert plain.startswith(prefix), plain[:20]
    return plain[len(prefix) :]


def _check_parts(header: str, blocks: list[str], budget: int) -> list[RenderedPart]:
    """Every invariant a split must keep, for any report."""
    team_text = report_format.render_team_text(header, blocks)
    rendered = render(split_report(header, blocks, budget))
    n = len(rendered)
    assert n >= 1
    bodies = []
    for k, part in enumerate(rendered, 1):
        assert u16(part.plain) <= budget
        assert u16(part.plain) <= 4096
        assert visible_text(part.html) == part.plain
        assert_bot_html(part.html)
        # Telegram trims a message's ends: a part must start and end with visible text.
        assert part.plain == part.plain.strip(), repr(part.plain[-20:])
        bodies.append(_strip_prefix(part.plain, k, n))
    joined = "\n".join(bodies)
    # Nothing lost and nothing reordered: only whitespace may differ at the cuts.
    assert "".join(joined.split()) == "".join(team_text.split())
    # Every original line that fits a part arrives whole, in order.
    digits = max(2, len(str(n)))
    room = budget - u16(f"({'9' * digits}/{'9' * digits})\n")
    wanted = [line for line in team_text.split("\n") if line.strip() and u16(line) <= room]
    got = iter(joined.split("\n"))
    for line in wanted:
        assert any(line == g for g in got), line[:60]
    return rendered


def test_split_section_heads_match_the_report_format():
    # telegram_format repeats them (it imports nothing from the app); they must not drift.
    assert {HEAD_DONE, HEAD_PLANNED, HEAD_PROBLEMS} == {
        report_format.HEAD_DONE,
        report_format.HEAD_PLANNED,
        report_format.HEAD_PROBLEMS,
    }


async def test_split_copy_and_post_agree_on_a_seeded_two_member_report(client, alice, bob, login):
    """The posted text is exactly the copied one (D-21, A9): render_team_text(header, blocks) is
    team_text, and the one part's plain text is team_text itself."""
    from src.core.db import SessionLocal
    from src.services import report_service
    from src.services.authz import SYSTEM

    from .test_reports import FRIDAY_W46, _travel
    from .test_reports_team import _submit

    with _travel(FRIDAY_W46):
        await _submit(client, await login(client, alice.username), problems="Alice <b> & блокер")
        await _submit(client, await login(client, bob.username))
        async with SessionLocal() as db:
            team = await report_service.team_report(db, actor=SYSTEM, now=FRIDAY_W46)
    assert len(team.blocks) == 2
    assert team.header == HEADER
    assert report_format.render_team_text(team.header, team.blocks) == team.team_text
    (part,) = render(split_report(team.header, team.blocks, settings.TELEGRAM_TEXT_BUDGET))
    assert part.plain == team.team_text
    assert "Alice &lt;b&gt; &amp; блокер" in part.html


def test_split_a_short_report_is_one_part_with_bold_heads():
    blocks = [_block("Alice", "alice"), _block("Bob <x>", "bob", problems="Ждём & ревью")]
    (part,) = _check_parts(HEADER, blocks, 4000)
    assert part.plain == report_format.render_team_text(HEADER, blocks)
    assert not part.plain.startswith("(")
    lines = part.html.split("\n")
    assert lines[0] == f"<b>{HEADER}</b>"
    assert "<b>Alice (@alice)</b>" in lines
    assert "<b>Bob &lt;x&gt; (@bob)</b>" in lines
    for head in (HEAD_DONE, HEAD_PLANNED, HEAD_PROBLEMS):
        assert lines.count(f"<b>{head}</b>") == 2
    assert "- UL-1 A" in lines  # section lines stay plain
    assert "Ждём &amp; ревью" in lines


def test_split_three_blocks_that_do_not_fit_split_on_block_boundaries():
    blocks = [
        _block(f"Member {i}", f"m{i}", done="\n".join(f"- UL-{i}{j} " + "x" * 60 for j in range(5)))
        for i in range(3)
    ]
    budget = 600  # header + one block fits, two blocks do not
    rendered = _check_parts(HEADER, blocks, budget)
    assert len(rendered) == 3
    assert rendered[0].plain == HEADER + "\n\n" + blocks[0]
    assert rendered[1].plain == "(2/3)\n" + blocks[1]
    assert rendered[2].plain == "(3/3)\n" + blocks[2]
    assert rendered[1].html.startswith("(2/3)\n<b>Member 1 (@m1)</b>\n")


def test_split_one_block_over_the_budget_splits_on_line_boundaries():
    done = "\n".join(f"- UL-{j} " + "задача " * 12 for j in range(40))
    blocks = [_block("Alice", "alice", done=done)]
    rendered = _check_parts(HEADER, blocks, 1000)
    assert len(rendered) > 3
    sent_lines = [line for p in rendered for line in p.plain.split("\n")]
    for line in blocks[0].split("\n"):
        assert line in sent_lines  # every line arrives whole


def test_split_a_4500_character_line_splits_at_a_space():
    words = " ".join(f"слово{j}" for j in range(700))
    assert len(words) > 4500
    blocks = [_block("Alice", "alice", problems=words)]
    rendered = _check_parts(HEADER, blocks, 4000)
    assert len(rendered) == 2
    cut = rendered[0].plain.split("\n")[-1]
    rest = _strip_prefix(rendered[1].plain, 2, 2)
    assert cut + " " + rest == words  # cut at a space; that one space is the only loss
    assert cut.endswith(tuple("0123456789")) and rest.startswith("слово")
    piece = cut_line(Line(words, bold=True), 1000)
    assert all(u16(p.text) <= 1000 and p.bold for p in piece)
    assert " ".join(p.text for p in piece) == words


def test_split_a_line_with_no_space_splits_at_a_code_point_and_keeps_every_emoji_whole():
    line = "a" + GRIN * 2300  # 4601 UTF-16 units, an odd offset so a naive cut would split a pair
    blocks = [_block("Alice", "alice", problems=line)]
    rendered = _check_parts(HEADER, blocks, 4000)
    assert len(rendered) == 2
    pieces = [rendered[0].plain.split("\n")[-1], _strip_prefix(rendered[1].plain, 2, 2)]
    assert "".join(pieces) == line
    for p in pieces:
        p.encode("utf-16-le").decode("utf-16-le")  # no lone surrogate anywhere
        assert set(p) <= {"a", GRIN}
    for room in (1, 2, 3, 7, 999):
        cut = cut_line(Line(line), room)
        assert "".join(c.text for c in cut) == line
        assert all(u16(c.text) <= max(room, 2) for c in cut)


def test_split_no_blocks_gives_no_parts():
    assert split_report(HEADER, [], 4000) == []
    assert render([]) == []


def test_split_blank_lines_inside_a_section_never_start_or_end_a_part():
    problems = "\n\n".join(f"Пункт {j}: " + "ы" * 150 for j in range(30))
    blocks = [_block("Alice", "alice", problems=problems), _block("Bob", "bob")]
    _check_parts(HEADER, blocks, 700)


def _fuzz_text(rng: random.Random, n: int) -> str:
    """Report text: Cyrillic, emoji, the HTML specials, tabs, blank lines and long runs with no
    space, normalised as a submit stores it."""
    pieces = []
    while sum(len(p) for p in pieces) < n:
        kind = rng.random()
        if kind < 0.05:
            pieces.append("\n\n")
        elif kind < 0.25:
            pieces.append("\n")
        elif kind < 0.3:
            pieces.append(
                rng.choice([GRIN, "\U0001f468‍\U0001f469‍\U0001f467", "ы"]) * rng.randint(1, 900)
            )
        elif kind < 0.35:
            pieces.append(f"- UL-{rng.randint(1, 999)} ")
        else:
            pieces.append(_hostile(rng, rng.randint(1, 40)).replace("\n", " "))
    return report_format.normalize_section("".join(pieces)[:n])


@pytest.mark.parametrize("seed", [11, 12, 13, 14])
def test_split_fuzzed_reports_keep_every_invariant(seed: int):
    """2000 seeded reports (4 seeds x 500): up to 9 members, sections up to SECTION_MAX and
    members up to TOTAL_MAX; budgets from 500 to 4096."""
    from src.services.report_service import SECTION_MAX, TOTAL_MAX

    rng = random.Random(seed)
    for case in range(500):
        budget = rng.choice([settings.TELEGRAM_TEXT_BUDGET, 4096, 500, rng.randint(500, 4096)])
        big = case % 50 == 0  # a few reports near the real maximum
        blocks = []
        for i in range(rng.randint(1, 9 if big else 4)):
            cap = SECTION_MAX if big or rng.random() < 0.1 else 400
            sections = [_fuzz_text(rng, rng.randint(0, cap)) for _ in range(3)]
            while sum(len(s) for s in sections) > TOTAL_MAX:
                sections = [s[: len(s) // 2] for s in sections]
            name = _hostile(rng, rng.randint(1, 30)).replace("\n", " ").strip() or "N"
            blocks.append(_block(name, f"user{i}", *sections))
        _check_parts(HEADER, blocks, budget)
