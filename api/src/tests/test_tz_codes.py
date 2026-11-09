"""The pure ТЗ rules (Phase 5.3, 05.3-01 Task 2: D-01, D-02, D-06): codes, sections, sort keys,
the suggestion from linked tickets and the section titles."""

from __future__ import annotations

from itertools import permutations

import pytest

from src.core import tz_codes
from src.core.enums import STATUSES
from src.core.errors import UnprocessableError
from src.core.tz_codes import (
    code_key,
    normalise_code,
    normalise_section,
    section_of,
    spec_key,
    suggest_status,
    suggestion_differs,
)
from src.core.tz_sections import SECTION_TITLES, section_title

# 'TZ-' + 26 letters + '-99' is 32 characters; one more letter is 33.
CODE_32 = "TZ-" + "A" * 26 + "-99"
CODE_33 = "TZ-" + "A" * 27 + "-99"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("TZ-CHAT-03", "TZ-CHAT-03"),
        (" tz-chat-03 ", "TZ-CHAT-03"),
        ("\t TZ-CHAT-03\r\n", "TZ-CHAT-03"),
        ("Tz-Fe-09", "TZ-FE-09"),
        ("TZ-BE-100", "TZ-BE-100"),
        (CODE_32, CODE_32),
    ],
)
def test_normalise_code_accepts_any_case_and_surrounding_spaces(raw, expected):
    assert len(CODE_32) == 32
    assert normalise_code(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        None,
        3,
        True,
        ["TZ-CHAT-03"],
        "TZ-CHAT-3",
        "TZ-CHAT-1000",
        "TZ--03",
        "TZ-CH4T-03",
        "ТЗ-CHAT-03",  # Cyrillic ТЗ
        "tz-ﬁle-01",  # the fi ligature upper-cases to FI
        "tz-chaſ-01",  # noqa: RUF001 (long s upper-cases to S)
        "tz-bıg-01",  # noqa: RUF001 (dotless i upper-cases to I)
        "TZ-CHAT-٠٣",  # Arabic-Indic digits
        "\u00a0TZ-WS-07",  # IN-02: a no-break space is not stripped
        "\u3000TZ-WS-07",  # an ideographic space
        "TZ-WS-07\u2009",  # a thin space
        "TZ-WS-07\u0085",  # NEL
        "\x1fTZ-WS-07",  # an ASCII unit separator is not a space here
        CODE_33,
    ],
)
def test_normalise_code_refuses_everything_else_without_echoing_it(raw):
    assert len(CODE_33) == 33
    with pytest.raises(UnprocessableError) as exc:
        normalise_code(raw)
    assert exc.value.code == "invalid_tz_code"
    assert exc.value.status_code == 422
    if isinstance(raw, str) and raw.strip():
        assert raw.strip() not in exc.value.detail
        assert raw.strip().upper() not in exc.value.detail


def test_two_codes_that_differ_only_in_leading_zeros_stay_distinct():
    assert normalise_code("TZ-FE-09") != normalise_code("TZ-FE-009")
    assert code_key("TZ-FE-09") != code_key("TZ-FE-009")


def test_code_key_orders_numerically_and_breaks_ties_by_the_code():
    codes = ["TZ-FE-10", "TZ-FE-100", "TZ-FE-09", "TZ-FE-009", "TZ-BE-01"]
    assert sorted(codes, key=code_key) == [
        "TZ-BE-01",
        "TZ-FE-009",
        "TZ-FE-09",
        "TZ-FE-10",
        "TZ-FE-100",
    ]
    assert code_key("TZ-FE-09") < code_key("TZ-FE-10") < code_key("TZ-FE-100")
    assert section_of("TZ-CHAT-03") == "CHAT"


def test_spec_key_puts_a_section_without_spec_lines_last():
    keys = [
        spec_key(None, "TZ-AA-01"),
        spec_key(190, "TZ-FE-01"),
        spec_key(31, "TZ-WS-02"),
        spec_key(31, "TZ-WS-01"),
        spec_key(44, "TZ-CHAT-10"),
        spec_key(44, "TZ-CHAT-02"),
    ]
    assert [k[-1] for k in sorted(keys)] == [
        "TZ-WS-01",
        "TZ-WS-02",
        "TZ-CHAT-02",
        "TZ-CHAT-10",
        "TZ-FE-01",
        "TZ-AA-01",
    ]
    assert spec_key(None, "TZ-AA-01") > spec_key(10**9, "TZ-ZZ-999")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("chat", "CHAT"), (" CHAT ", "CHAT"), ("Kanban", "KANBAN")],
)
def test_normalise_section_upper_cases_ascii_letters(raw, expected):
    assert normalise_section(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "ch at",
        "ЧАТ",
        "C1",
        5,
        None,
        "chıt",  # noqa: RUF001 (a dotless i)
        "A" * 33,
        "\u00a0CHAT",  # IN-02: a no-break space is not stripped
        "CHAT\u3000",
    ],
)
def test_normalise_section_refuses_anything_else(raw):
    with pytest.raises(UnprocessableError) as exc:
        normalise_section(raw)
    assert exc.value.code == "invalid_input"


@pytest.mark.parametrize(
    ("statuses", "expected"),
    [
        ([], "NOT_STARTED"),
        (["WONTFIX"], "NOT_STARTED"),
        (["DONE"], "DONE"),
        (["DONE", "WONTFIX"], "DONE"),
        (["DONE", "TODO"], "IN_PROGRESS"),
        (["BLOCKED"], "IN_PROGRESS"),
        (["IN_REVIEW", "BACKLOG"], "IN_PROGRESS"),
        (["IDEA", "BACKLOG", "TODO"], "NOT_STARTED"),
    ],
)
def test_suggest_status_follows_the_d06_table_in_any_order(statuses, expected):
    for order in permutations(statuses):
        assert suggest_status(order) == expected
    assert suggest_status(iter(statuses)) == expected


def test_suggest_status_is_never_dropped_and_order_free():
    for order in permutations(["DONE", "TODO", "WONTFIX", "BLOCKED"]):
        assert suggest_status(order) == "IN_PROGRESS"
    for status in STATUSES:
        assert suggest_status([status]) != "DROPPED"
        assert suggest_status([status, status]) != "DROPPED"
    assert set(STATUSES) >= tz_codes.TICKET_STARTED


def test_suggestion_differs_only_when_not_dropped_and_not_equal():
    for suggested in ("NOT_STARTED", "IN_PROGRESS", "DONE"):
        assert suggestion_differs("DROPPED", suggested) is False
        assert suggestion_differs(suggested, suggested) is False
    assert suggestion_differs("DONE", "DONE") is False
    assert suggestion_differs("NOT_STARTED", "IN_PROGRESS") is True
    assert suggestion_differs("DONE", "IN_PROGRESS") is True


def test_the_constants_match_the_decisions():
    assert tz_codes.TZ_STATUSES == ("NOT_STARTED", "IN_PROGRESS", "DONE", "DROPPED")
    assert tz_codes.MAX_TZ_REFS == 30
    assert tz_codes.MAX_CODE_LEN == 32
    assert {"IN_PROGRESS", "IN_REVIEW", "BLOCKED", "DONE"} == tz_codes.TICKET_STARTED


def test_section_title_pins_the_16_d02_titles():
    assert SECTION_TITLES == {
        "WS": "Рабочие пространства и проекты",
        "CHAT": "Командное общение",
        "TASK": "Задачи прямо из обсуждений",
        "KANBAN": "Канбан внутри проекта",
        "GH": "Интеграция с GitHub",  # noqa: RUF001 (a Russian preposition)
        "STANDUP": "Асинхронные стендапы",
        "DEC": "Договоренности и решения команды",
        "AI": "ИИ как помощник команды",
        "NOTIF": "Уведомления и личный кабинет",
        "VOICE": "Задание со звездочкой: голосовые комнаты",  # noqa: RUF001 (a Russian preposition)
        "CICD": "CI/CD и тесты",
        "PROCESS": "ИИ и процесс разработки",
        "FE": "Frontend",
        "BE": "Backend",
        "PROD": "Продакшн",
        "PRODUCT": "Продуктовые требования",
    }
    assert len(SECTION_TITLES) == 16
    for code, title in SECTION_TITLES.items():
        assert section_title(code) == title


def test_section_title_of_an_unknown_section_is_its_code():
    assert section_title("ZZ") == "ZZ"
    assert section_title("NEWSECTION") == "NEWSECTION"
