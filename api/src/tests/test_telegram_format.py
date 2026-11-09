"""The DM text (Phase 6, D-08, D-10, A12; RESEARCH Pattern 7, Pitfalls 11, 12, 14): no ticket
title, name or comment can break a DM's HTML or push a digest past Telegram's limit.

`telegram_format` is pure, so these tests need no database and no Bot API. The fuzz is a seeded
`random.Random` loop (no hypothesis), as the research prototyped.
"""

from __future__ import annotations

import random
import re

import pytest

from src.core.config import settings
from src.integrations.telegram_format import (
    DIGEST_MAX_LINES,
    REASON_WORDS,
    DmInput,
    attr,
    cut_words,
    digest,
    dm_line,
    esc,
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
