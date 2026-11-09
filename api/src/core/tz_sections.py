"""The ТЗ section titles (Phase 5.3, D-02). Pure: no I/O and no service import.

Sections are derived from the item codes, not stored in a table. The titles are the spec's own
headings (`ulbitv/sources/tz-slack-analog.md`), kept in Russian like the item texts. Two are
composed over several headings: CICD («CI/CD и тесты») holds the tests item under «Технические
требования», the «CI/CD» items and two process items under «Начальные этапы разработки», and
PROCESS («ИИ и процесс разработки») the items under the heading on AI's role in the project
and «Начальные этапы разработки» (RESEARCH Q10). A section this module does not know shows its code as title.
"""

from __future__ import annotations

SECTION_TITLES: dict[str, str] = {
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


def section_title(code: str) -> str:
    """The Russian title of a section, or the code itself for a section not listed here."""
    return SECTION_TITLES.get(code, code)
