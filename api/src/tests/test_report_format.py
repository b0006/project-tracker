"""The Friday report's channel format (D-04, D-09, D-12). Pure functions, no database.

The en dash is written as an escape (`\\u2013`) so ruff RUF001 stays clean.
"""

from __future__ import annotations

from datetime import date

import pytest

from src.core import report_format as rf

EN = "\u2013"
NO = "Нет"


def test_draft_line_and_one_line_title():
    assert rf.draft_line(12, "Fix  the\nlogin\tpage ") == "- UL-12 Fix the login page"
    assert rf.draft_line(7, "Review me", rf.IN_REVIEW_SUFFIX) == "- UL-7 Review me (на ревью)"
    long = rf.one_line_title("Line one\n" + "y" * 300)
    assert len(long) == rf.TITLE_LIMIT == 120
    assert long.startswith("Line one y") and long.endswith("…")
    assert rf.one_line_title("x" * 120) == "x" * 120


def test_one_line_title_takes_an_optional_limit():
    text = "Строка один\n\n" + "ж" * 300
    hint = rf.one_line_title(text, limit=200)
    assert len(hint) == 200
    assert hint.startswith("Строка один ж") and hint.endswith("…")
    assert rf.one_line_title("x" * 200, limit=200) == "x" * 200
    assert len(rf.one_line_title(text)) == rf.TITLE_LIMIT  # the default is unchanged


def test_member_block_is_plain_text_with_dashes_for_empty_sections():
    block = rf.render_member_block(
        "Иван Петров", "ivan", "- UL-12 Название  \r\n- UL-13 Ещё\r\n\r\n", "  \n", f"\n{NO}\n"
    )
    assert block == (
        "Иван Петров (@ivan)\n"
        "Что сделано:\n"
        "- UL-12 Название\n"
        "- UL-13 Ещё\n"
        "Что планируем:\n"
        "—\n"
        "Сложности:\n"
        "Нет"
    )
    assert "*" not in block and "_" not in block


@pytest.mark.parametrize(
    ("first", "last", "expected"),
    [
        (date(2026, 11, 2), date(2026, 11, 6), f"2{EN}6 ноября"),
        (date(2026, 11, 30), date(2026, 12, 4), f"30 ноября {EN} 4 декабря"),
        (date(2026, 12, 28), date(2027, 1, 1), f"28 декабря {EN} 1 января"),
    ],
)
def test_ru_range(first, last, expected):
    assert rf.ru_range(first, last) == expected


def test_months_are_genitive():
    assert len(rf.RU_MONTHS_GENITIVE) == 12
    assert rf.RU_MONTHS_GENITIVE[0] == "января" and rf.RU_MONTHS_GENITIVE[11] == "декабря"
    assert rf.EN_DASH == EN


def test_team_text():
    header = rf.team_header("2026-W45", date(2026, 11, 2), date(2026, 11, 6))
    assert header == f"Еженедельный отчёт · 2026-W45 (2{EN}6 ноября)"
    text = rf.render_team_text(header, ["A (@a)\nblock", "B (@b)\nblock"])
    assert text == f"{header}\n\nA (@a)\nblock\n\nB (@b)\nblock"
    assert rf.render_team_text(header, []) == ""


@pytest.mark.parametrize(
    ("texts", "expected"),
    [
        (("UL-12 and ul-12",), [12]),
        (("XUL-12 SOUL-5 UL-123",), [123]),
        (("(UL-7), UL-9.", "UL-7 again", "ul-1"), [7, 9, 1]),
        (("UL-12a is UL-12",), [12]),
        (("no keys here", "", "Нет"), []),
        (("UL-", "UL-x"), []),
        # API-IN-01: ASCII digits only (no Arabic-Indic or other Unicode digits, also not as the
        # digit after a key); leading zeros name the same ticket, as in `parse_ticket_ref`.
        (("UL-\u0664\u0662", "UL-\uff14\uff12", "UL-12\u0663"), []),
        (("UL-0042 then UL-42",), [42]),
        # IN-05: int() counts leading zeros toward CPython's 4300-digit limit; never a ValueError.
        (("UL-" + "0" * 5000 + "42", "UL-42"), [42]),
        (("UL-1234567890",), [1234567890]),
        (("UL-" + "9" * 5000, "UL-" + "0" * 5000 + "8" * 40), [rf._TOO_LONG]),
    ],
)
def test_find_ticket_keys(texts, expected):
    assert rf.find_ticket_keys(*texts) == expected


# ── GitHub facts in the draft (D-27, REP-06) ─────────────────────────────────


@pytest.mark.parametrize(
    ("n", "expected"),
    [
        (0, "0 дней"),
        (1, "1 день"),
        (2, "2 дня"),
        (4, "4 дня"),
        (5, "5 дней"),
        (11, "11 дней"),
        (12, "12 дней"),
        (14, "14 дней"),
        (21, "21 день"),
        (22, "22 дня"),
        (25, "25 дней"),
        (101, "101 день"),
        (111, "111 дней"),
    ],
)
def test_ru_days(n, expected):
    assert rf.ru_days(n) == expected


def test_pr_suffix():
    assert rf.pr_suffix([12]) == " (PR #12)"
    assert rf.pr_suffix([14, 12]) == " (PR #12, #14)"
    assert rf.pr_suffix([12, 12]) == " (PR #12)"
    assert rf.pr_suffix([]) == ""


def test_hint_templates():
    assert rf.REVIEW_WAIT_HINT.format(n=12, days=rf.ru_days(3)) == "PR #12 ждёт ревью 3 дня"
    assert rf.CI_FAIL_HINT.format(n=14) == "PR #14: CI падает"
