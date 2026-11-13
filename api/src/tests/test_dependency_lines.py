"""The `**Зависимости.**` line parser (Phase 9 D-11, D-13): pure, no database."""

from __future__ import annotations

import pytest

from src.core.dependency_lines import parse_body


@pytest.mark.parametrize(
    ("body", "needs", "unblocks"),
    [
        (
            "**Зависимости.** Нужны: UL-141, UL-142, UL-207 (лента). Разблокирует: UL-160.",
            [141, 142, 207],
            [160],
        ),
        ("- **Зависимости.** Нужен: UL-7 (готов).", [7], []),
        ("**Зависимости.** Нужны UL-4 и UL-5 (готовы).", [4, 5], []),
        ("**Зависимости.** Нужна UL-9 / UL-10.", [9, 10], []),
        (
            "**Зависимости.** Нужны UL-4, UL-5 (готовы) и UL-8 (Postgres для `prisma`).",
            [4, 5, 8],
            [],
        ),
        ("Intro.\n\n**Зависимости.** Нужно: UL-3, UL-3.\n\nTail.", [3], []),
    ],
)
def test_plain_items_become_needs(body: str, needs: list[int], unblocks: list[int]):
    parsed = parse_body(body)
    assert parsed.needs == needs
    assert parsed.ambiguous == []
    if unblocks:
        assert parsed.unblocks == unblocks


@pytest.mark.parametrize(
    "body",
    [
        "",
        None,
        "No dependency here.",
        "- apps/api/README.md «Dependency rules»: зависимости только через catalog:",
        "**Зависимости** Нужны: UL-4.",
    ],
)
def test_no_anchor_is_no_dependency_line(body):
    parsed = parse_body(body)
    assert parsed.needs == []
    assert [f.reason for f in parsed.info] == ["no_dependency_line"]


def test_a_prose_item_is_never_a_need():
    parsed = parse_body("**Зависимости.** Нужны: UL-4, контракт из UL-101.")
    assert parsed.needs == [4]
    assert [(f.reason, f.keys) for f in parsed.ambiguous] == [("prose_item", [101])]


def _reasons(findings) -> list[tuple[str, list[int]]]:
    return [(f.reason, f.keys) for f in findings]


def test_keys_after_the_first_semicolon_are_ambiguous():
    parsed = parse_body("**Зависимости.** Нужны: UL-61; источники — UL-95.")
    assert parsed.needs == [61]
    assert _reasons(parsed.ambiguous) == [("keys_after_semicolon", [95])]


def test_a_key_in_parentheses_is_info_never_a_need():
    parsed = parse_body("**Зависимости.** Нужен UL-185 (API afterSeq есть с UL-183).")  # noqa: RUF001
    assert parsed.needs == [185]
    assert parsed.ambiguous == []
    assert _reasons(parsed.info) == [("key_in_parentheses", [183])]


def test_a_hedged_item_is_ambiguous_and_the_plain_ones_still_link():
    parsed = parse_body(
        "**Зависимости.** Нужны: прод-compose из UL-162 или dev-compose из UL-123, UL-207."
    )
    assert parsed.needs == [207]
    assert _reasons(parsed.ambiguous) == [("hedged_item", [162, 123])]


@pytest.mark.parametrize(
    "item",
    ["кроме UL-5", "без UL-5 не начинать", "UL-5 если успеем", "желательно UL-5", "UL-5…UL-9"],
)
def test_negations_hedges_and_ranges_are_hedged_items(item: str):
    parsed = parse_body(f"**Зависимости.** Нужны: UL-2, {item}.")
    assert parsed.needs == [2]
    assert [f.reason for f in parsed.ambiguous] == ["hedged_item"]


@pytest.mark.parametrize(
    ("body", "needs", "ambiguous"),
    [
        ("**Зависимости.** Нужны: UL-7 (опционально), UL-8.", [8], [("hedged_item", [7])]),
        ("**Зависимости.** Нужны: UL-7 (или UL-9), UL-8.", [8], [("hedged_item", [7, 9])]),
        ("**Зависимости.** Нужен UL-7 (не обязательно).", [], [("hedged_item", [7])]),
        ("**Зависимости.** Нужен UL-7 (необязательно).", [], [("hedged_item", [7])]),
        ("**Зависимости.** Нужен UL-7 (либо UL-9).", [], [("hedged_item", [7, 9])]),
        ("**Зависимости.** Нужен UL-7 (по возможности).", [], [("hedged_item", [7])]),
        ("**Зависимости.** Нужен UL-7 (вместо UL-9).", [], [("hedged_item", [7, 9])]),
        ("**Зависимости.** Нужен UL-7 (желательно, если успеем).", [], [("hedged_item", [7])]),
    ],
)
def test_a_hedge_in_a_plain_items_parentheses_makes_it_ambiguous(body, needs, ambiguous):
    """CR-01: the hedge check reads the whole item, parentheses included, before an item counts
    as plain; an alternative key named in the parentheses is a suggestion too, never a link."""
    parsed = parse_body(body)
    assert parsed.needs == needs
    assert _reasons(parsed.ambiguous) == ambiguous
    assert parsed.info == []


def test_a_quoted_name_in_the_parentheses_is_not_a_hedge():
    parsed = parse_body("**Зависимости.** Нужны: UL-87 («Не беспокоить» и рабочие часы).")  # noqa: RUF001
    assert parsed.needs == [87]
    assert parsed.ambiguous == []
    assert parsed.need_items == {87: "UL-87 («Не беспокоить» и рабочие часы)"}  # noqa: RUF001


def test_a_key_less_item_and_a_prose_item_are_ambiguous():
    assert _reasons(
        parse_body("**Зависимости.** Нужны: основные тикеты фазы 13 на проде.").ambiguous
    ) == [("no_key_item", [])]
    parsed = parse_body("**Зависимости.** Нужны: контракт из UL-101.")
    assert parsed.needs == []
    assert _reasons(parsed.ambiguous) == [("prose_item", [101])]


def test_explicit_none_is_info():
    parsed = parse_body("**Зависимости.** Ничего не ждёт. Разблокирует: UL-6.")
    assert parsed.needs == [] and parsed.ambiguous == []
    assert _reasons(parsed.info) == [("explicit_none", [])]
    assert parsed.unblocks == [6]
    assert _reasons(parse_body("**Зависимости.** Ничего не нужно.").info) == [("explicit_none", [])]


def test_a_line_without_a_capitalised_needs_word_is_no_needs_clause():
    parsed = parse_body(
        "**Зависимости.** Бесплатный CodeRabbit нужен публичный репозиторий (UL-9). "
        "Разблокирует правило ревью."
    )
    assert parsed.needs == []
    assert _reasons(parsed.ambiguous) == [("no_needs_clause", [9])]


def test_keys_in_other_sentences_are_mentioned_elsewhere():
    parsed = parse_body(
        "**Зависимости.** Нужны: UL-141. Тексты — см. правило в UL-139. Разблокирует: UL-160. "
        "Потом код переезжает в UL-183."
    )
    assert parsed.needs == [141]
    assert parsed.unblocks == [160]
    assert _reasons(parsed.info) == [("mentioned_elsewhere", [139, 183])]


def test_several_dependency_lines_link_nothing():
    parsed = parse_body("**Зависимости.** Нужны: UL-4.\n- **Зависимости.** Нужен UL-5.")
    assert parsed.needs == []
    assert _reasons(parsed.ambiguous) == [("several_dependency_lines", [4, 5])]


def test_unblock_ranges_are_kept_as_text_never_expanded():
    parsed = parse_body(
        "**Зависимости.** Ничего не ждёт. Разблокирует: распределение UL-6…UL-12, UL-103–UL-107, "  # noqa: RUF001
        "ревью для UL-9 / UL-10."
    )
    assert parsed.unblock_ranges == ["UL-6…UL-12", "UL-103–UL-107"]  # noqa: RUF001
    assert parsed.unblocks == [9, 10]


def test_a_claim_after_a_semicolon_in_the_needs_sentence_is_not_a_need():
    parsed = parse_body("**Зависимости.** Нужны: UL-1; Разблокирует: UL-2.")
    assert parsed.needs == [1]
    assert parsed.ambiguous == []
    assert parsed.unblocks == [2]


def test_lower_case_and_non_bold_forms_are_never_anchors():
    parsed = parse_body("**Зависимости.** Макет не нужен UL-4.")
    assert parsed.needs == []
    assert [f.reason for f in parsed.ambiguous] == ["no_needs_clause"]


def test_keys_are_whole_and_excerpts_are_short():
    parsed = parse_body("**Зависимости.** Нужны: XUL-12, UL-1234567890, " + "слово " * 60 + "UL-5.")
    assert parsed.needs == []
    assert all(len(f.text) <= 160 for f in parsed.ambiguous)


@pytest.mark.parametrize(
    ("line", "needs", "suggested", "unblocks"),
    [
        ("Нужны: UL-7, т. е. UL-8.", [7], [8], []),  # noqa: RUF001
        ("Нужны: UL-7, т.е. UL-8; Разблокирует: UL-9.", [7], [8], [9]),  # noqa: RUF001
        ("Нужны: UL-7, см. UL-8. Разблокирует: UL-9.", [7], [8], [9]),
        ("Нужны: UL-7 и т. д. Потом UL-5.", [7], [5], []),
    ],
)
def test_keys_after_an_abbreviation_are_suggestions_never_needs(
    line: str, needs: list[int], suggested: list[int], unblocks: list[int]
):
    """IN-04: a `.` after `т. д.` or `см.` ends no sentence. The clause stops before the
    abbreviation, and the keys from there to the real sentence end are ambiguous suggestions,
    never links and never hidden in the info bucket."""
    parsed = parse_body(f"**Зависимости.** {line}")
    assert parsed.needs == needs
    assert _reasons(parsed.ambiguous) == [("keys_after_abbreviation", suggested)]
    assert parsed.info == []
    assert parsed.unblocks == unblocks


def test_an_abbreviation_after_the_needs_sentence_changes_nothing():
    parsed = parse_body("**Зависимости.** Нужны: UL-141. Тексты — см. правило в UL-139.")
    assert parsed.needs == [141]
    assert parsed.ambiguous == []
    assert _reasons(parsed.info) == [("mentioned_elsewhere", [139])]
