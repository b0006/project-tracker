"""Layering rules checked on the source (D-08, D-31):

- services only `flush()`: no `.commit()` or `.rollback()` call anywhere in `src/services/` (the
  REST handler, MCP tool or CLI command owns the transaction; a service undoes its own failed write
  with a savepoint, WR-13);
- the MCP package never imports the REST layer (`src.api` or a relative `..api`); both adapters
  call the same services instead;
- only `event_logger` and `notification_service` build `Notification` rows, and the event-less
  reasons `notify_user` accepts are exactly the ones the notifications CHECK allows (D-21);
- only the worker imports the Telegram client (`integrations.telegram_client`, TG-04), the two
  bell writers import nothing Telegram (D-05), and `integrations.telegram_format` is pure;
- the bot's query modules (Phase 10, ADR 0028, D-13): `core.bot_commands` and
  `integrations.telegram_cards` are pure (the stdlib and named app modules only), the read-only
  `services.telegram_query_service` imports no writer, no worker module and no Telegram client,
  and the api, MCP and CLI processes never load `worker.telegram_queries`, even transitively.
- only `ticket_service` writes `ticket_tz_links` (Phase 5.3);
- the database schema page's modules (Phase 11): `core.prisma_schema` imports only the standard
  library, `core.schema_doc` only the standard library, the parser and `core.doc_outline`;
  `services.db_schema_service` imports no HTTP client, no GitHub client and no worker module, and
  only `services.docs_service` builds `DocPage` / `DocPageVersion` rows.
- the PR store and the publications (Phase 12, D-12, D-16, D-17): only `github_service` writes
  `github_pull_requests`; only `publication_service` writes `telegram_destinations` and
  `telegram_subscriptions` (so no Telegram code does); no app module builds a destination of a
  kind other than `user_dm` or an outbound row of kind `pub`; `core.pr_digest` and
  `integrations.pr_digest_format` keep their import allow-lists; `services.pr_digest_service`
  imports no Telegram client, no bell or ticket writer and no worker module, and
  `services.publication_service` no Telegram client, no outbox and no worker module.
"""

from __future__ import annotations

import ast
import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import CheckConstraint

SRC = Path(__file__).resolve().parents[1]
SERVICES = sorted((SRC / "services").glob("*.py"))
MCP_FILES = sorted((SRC / "mcp_server").rglob("*.py"))


def _rel(p: Path) -> str:
    return str(p.relative_to(SRC))


def test_the_globs_find_the_layers():
    assert any(p.name == "user_service.py" for p in SERVICES)
    assert any(p.name == "comment_service.py" for p in SERVICES)
    assert any(p.parts[-2:] == ("tools", "users.py") for p in MCP_FILES)


@pytest.mark.parametrize("path", SERVICES, ids=_rel)
@pytest.mark.parametrize("method", ["commit", "rollback"])
def test_services_never_end_the_transaction(path: Path, method: str):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    calls = [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == method
    ]
    assert not calls, f"{_rel(path)} calls {method}() at lines {calls}"


def _is_rest(parts: list[str]) -> bool:
    """`parts` is a module path relative to `src/`, e.g. ["api", "v1", "search"]."""
    return parts[:1] == ["api"]


def _imports_rest_layer(node: ast.AST, path: Path) -> bool:
    if isinstance(node, ast.Import):
        return any(_is_rest(a.name.split(".")[1:]) for a in node.names if a.name.startswith("src."))
    if not isinstance(node, ast.ImportFrom):
        return False
    module = (node.module or "").split(".") if node.module else []
    if node.level == 0:
        return module[:1] == ["src"] and _is_rest(module[1:])
    # Resolve the relative import against the file's package inside src/: level 1 is the
    # file's own package, each extra dot goes one package up.
    package = list(path.relative_to(SRC).parent.parts)
    base = package[: len(package) - (node.level - 1)]
    if module:
        return _is_rest([*base, *module])
    # `from ... import api`
    return any(_is_rest([*base, a.name]) for a in node.names)


@pytest.mark.parametrize("path", MCP_FILES, ids=_rel)
def test_mcp_never_imports_the_rest_layer(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    bad = [node.lineno for node in ast.walk(tree) if _imports_rest_layer(node, path)]
    assert not bad, f"{_rel(path)} imports src.api at lines {bad}"


# Every non-test module of the app, for the event/notification writer rule below.
APP_FILES = sorted(p for p in SRC.rglob("*.py") if "tests" not in p.relative_to(SRC).parts)


def _imported_modules(tree: ast.AST, path: Path) -> list[tuple[int, list[str]]]:
    """(line, module path relative to `src/`) of every import in `tree`, relative ones resolved;
    `from pkg import name` also yields `pkg.name` (it may be a module). Imports from outside the
    app keep their full dotted path."""
    package = list(path.relative_to(SRC).parent.parts)
    found: list[tuple[int, list[str]]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                parts = alias.name.split(".")
                found.append((node.lineno, parts[1:] if parts[0] == "src" else ["<ext>", *parts]))
        elif isinstance(node, ast.ImportFrom):
            module = node.module.split(".") if node.module else []
            if node.level == 0:
                if module[:1] != ["src"]:
                    found.append((node.lineno, ["<ext>", *module]))
                    continue
                base = module[1:]
            else:
                base = [*package[: len(package) - (node.level - 1)], *module]
            found.append((node.lineno, base))
            found.extend((node.lineno, [*base, a.name]) for a in node.names)
    return found


TELEGRAM_CLIENT = ["integrations", "telegram_client"]


@pytest.mark.parametrize("path", APP_FILES, ids=_rel)
def test_only_the_worker_imports_the_telegram_client(path: Path):
    """TG-04 layering: the Bot API client (and with it the token) lives only in the worker; a
    request path, a service or MCP can never call Telegram."""
    rel = path.relative_to(SRC).parts
    if rel[:1] == ("worker",) or list(rel) == ["integrations", "telegram_client.py"]:
        return
    tree = ast.parse(path.read_text(encoding="utf-8"))
    bad = [line for line, mod in _imported_modules(tree, path) if mod[:2] == TELEGRAM_CLIENT]
    assert not bad, f"{_rel(path)} imports integrations.telegram_client at lines {bad}"


def test_the_api_processes_never_load_the_telegram_client_even_transitively():
    """deploy IN-03: the api imports a few worker modules (runners, scheduler, health, jobs), so
    the per-file rule above cannot see a client import that arrives through one of them. Load
    every api entry point in a fresh interpreter and check the client module never loaded."""
    probe = (
        "import sys\n"
        "import src.main, src.mcp_server.server, src.cli\n"
        "loaded = sorted(m for m in sys.modules if m.startswith('src.'))\n"
        "assert 'src.integrations.telegram_client' not in sys.modules, loaded\n"
        "assert 'src.worker.telegram' not in sys.modules, loaded\n"
        "assert 'src.worker.telegram_outbox' not in sys.modules, loaded\n"
        "assert 'src.worker.telegram_queries' not in sys.modules, loaded\n"
        "print('ok')\n"
    )
    r = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=SRC.parent,
        capture_output=True,
        text=True,
        timeout=120,
        env={**os.environ, "TELEGRAM_BOT_TOKEN": ""},
    )
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr[-2000:]


def test_the_telegram_client_rule_sees_the_worker():
    users = [
        p
        for p in APP_FILES
        if any(
            mod[:2] == TELEGRAM_CLIENT
            for _, mod in _imported_modules(ast.parse(p.read_text(encoding="utf-8")), p)
        )
    ]
    assert users, "nothing imports telegram_client: the rule checks nothing"
    assert all(p.relative_to(SRC).parts[0] == "worker" for p in users)
    assert SRC / "worker" / "loop.py" in users


@pytest.mark.parametrize("name", ["event_logger.py", "notification_service.py"])
def test_the_bell_writers_import_nothing_telegram(name: str):
    """D-05: the bell is the source and knows nothing of Telegram; the fan-out reads it."""
    path = SRC / "services" / name
    tree = ast.parse(path.read_text(encoding="utf-8"))
    bad = [
        (line, ".".join(mod))
        for line, mod in _imported_modules(tree, path)
        if any("telegram" in part for part in mod)
    ]
    assert not bad, f"services/{name} imports Telegram modules: {bad}"


def test_telegram_format_is_pure():
    """`integrations/telegram_format.py` imports nothing from the app (only the stdlib)."""
    path = SRC / "integrations" / "telegram_format.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    mods = _imported_modules(tree, path)
    assert mods, "telegram_format imports nothing at all: the rule checks nothing"
    bad = [(line, ".".join(mod)) for line, mod in mods if mod[:1] != ["<ext>"]]
    assert not bad, f"telegram_format imports from the app: {bad}"
    allowed = {"__future__", "html", "re", "dataclasses"}
    assert {mod[1] for _, mod in mods} <= allowed


def _app_and_stdlib(name: str) -> tuple[set[tuple[str, ...]], set[str]]:
    """The app modules (each as its first two path parts) and the stdlib top-level modules that
    `name` (a path under `src/`) imports."""
    path = SRC / name
    mods = _imported_modules(ast.parse(path.read_text(encoding="utf-8")), path)
    assert mods, f"{name} imports nothing at all: the rule checks nothing"
    app = {tuple(mod[:2]) for _, mod in mods if mod[:1] != ["<ext>"]}
    ext = {mod[1] for _, mod in mods if mod[:1] == ["<ext>"]}
    return app, ext


def test_bot_commands_is_pure():
    """Phase 10 (D-01, D-10): the command parser does no I/O and imports no service."""
    app, ext = _app_and_stdlib("core/bot_commands.py")
    assert app, "bot_commands imports no app module: the rule checks nothing"
    assert app <= {("core", "errors"), ("core", "ticket_keys")}, app
    assert ext <= {"__future__", "re", "dataclasses"}, ext


def test_prisma_schema_is_pure():
    """Phase 11 (D-05, D-18): the schema parser imports only the standard library: no settings,
    no database, no network, no clock."""
    app, ext = _app_and_stdlib("core/prisma_schema.py")
    assert not app, app
    assert ext <= {"__future__", "re", "dataclasses", "typing"}, ext


def test_schema_doc_is_pure():
    """Phase 11 (D-05, D-12): the page builder imports only the standard library, the parser and
    the docs outline (for the anchors); the commit time is an input, never the clock."""
    app, ext = _app_and_stdlib("core/schema_doc.py")
    assert app, "schema_doc imports no app module: the rule checks nothing"
    assert app <= {("core", "prisma_schema"), ("core", "doc_outline")}, app
    assert ext <= {"__future__", "re", "dataclasses", "datetime", "urllib"}, ext
    source = (SRC / "core" / "schema_doc.py").read_text(encoding="utf-8")
    assert ".now(" not in source and "time.time" not in source


def test_telegram_cards_is_pure():
    """Phase 10 (D-08, D-13): the answers' text builders import only the stdlib, the shared
    format helpers, the command list and the pure ticket key rule (review WR-02)."""
    app, ext = _app_and_stdlib("integrations/telegram_cards.py")
    assert app, "telegram_cards imports no app module: the rule checks nothing"
    assert app <= {
        ("integrations", "telegram_format"),
        ("core", "bot_commands"),
        ("core", "report_format"),
        ("core", "ticket_keys"),
    }, app
    allowed = {"__future__", "re", "dataclasses", "collections", "typing", "unicodedata"}
    assert ext <= allowed, ext


# What the read-only query service must never import (D-05, D-13, BOTQ-05): a writer of tickets,
# events, notices, mail or Telegram rows, a worker module, or the Bot API client.
QUERY_SERVICE_FORBIDDEN = [
    ["services", "event_logger"],
    ["services", "notification_service"],
    ["services", "ticket_service"],
    ["services", "email_service"],
    ["services", "telegram_outbox_service"],
    TELEGRAM_CLIENT,
]


def test_the_query_service_imports_no_writer_and_no_client():
    path = SRC / "services" / "telegram_query_service.py"
    mods = _imported_modules(ast.parse(path.read_text(encoding="utf-8")), path)
    assert any(mod[:1] == ["services"] for _, mod in mods), "no service import: checks nothing"
    bad = [
        (line, ".".join(mod))
        for line, mod in mods
        if mod[:1] == ["worker"] or any(mod[: len(f)] == f for f in QUERY_SERVICE_FORBIDDEN)
    ]
    assert not bad, f"telegram_query_service imports a writer, the worker or the client: {bad}"


WRITER = SRC / "services" / "event_logger.py"
# The one other Notification writer: event-less bell notices such as the report reminder (D-06).
# It may build Notification rows only, never ActivityEvent rows.
NOTICE_WRITER = SRC / "services" / "notification_service.py"


def _constructs(tree: ast.AST, names: set[str]) -> list[int]:
    """Line numbers of `Name(...)` / `models.Name(...)` calls for any of `names`."""
    lines = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            name = (
                f.id
                if isinstance(f, ast.Name)
                else f.attr
                if isinstance(f, ast.Attribute)
                else None
            )
            if name in names:
                lines.append(node.lineno)
    return lines


@pytest.mark.parametrize("path", APP_FILES, ids=_rel)
def test_only_log_event_writes_events_and_notifications(path: Path):
    """CLAUDE.md invariant and MENT-01 (03-VERIFICATION item 5): `ActivityEvent` and
    `Notification` rows are built only in `services/event_logger.py`, so mentions, reasons and
    fan-out can never be bypassed by a hand-written row. The one exception is
    `services/notification_service.py`, which may build event-less `Notification` rows (the
    report reminder, D-06) but never `ActivityEvent` rows."""
    if path == WRITER:
        return
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = {"ActivityEvent"} if path == NOTICE_WRITER else {"ActivityEvent", "Notification"}
    bad = _constructs(tree, names)
    assert not bad, f"{_rel(path)} builds {'/'.join(sorted(names))} rows at lines {bad}"


def test_the_writer_rule_sees_the_writer():
    tree = ast.parse(WRITER.read_text(encoding="utf-8"))
    assert _constructs(tree, {"Notification"}), "event_logger no longer builds Notification rows"
    assert _constructs(tree, {"ActivityEvent"})


def test_the_writer_rule_sees_the_notice_writer():
    assert NOTICE_WRITER in APP_FILES
    tree = ast.parse(NOTICE_WRITER.read_text(encoding="utf-8"))
    assert _constructs(tree, {"Notification"}), "notification_service no longer builds rows"
    assert not _constructs(tree, {"ActivityEvent"})


# The CHECK that lets a notice have no ticket event (model, the migration that last set it, the
# calendar migration `*_calendar.py`, and through `create_all` the test DB that conftest builds).
# Found by its slug, so a renumber touches only the migration file.
_EVENTLESS_CHECK = "ck_notifications_event_or_reminder"


def _check_migration_path() -> Path:
    """The migration that last set the notifications CHECK (Phase 7: the calendar one)."""
    (path,) = sorted((SRC.parent / "alembic" / "versions").glob("*_calendar.py"))
    return path


def _model_check_text() -> str:
    from src.models import Notification

    checks = [
        c
        for c in Notification.__table__.constraints
        if isinstance(c, CheckConstraint) and c.name == _EVENTLESS_CHECK
    ]
    assert len(checks) == 1, f"Notification has {len(checks)} {_EVENTLESS_CHECK} constraints"
    return str(checks[0].sqltext)


def test_eventless_reasons_mirror_the_notifications_check():
    """D-21, D-16, T-05.1-48: `notify_user` accepts exactly the reasons the DB lets through
    without an event, so neither can drift: a reason the service sends but the CHECK refuses would
    fail at flush, and a reason the CHECK allows but the service refuses is a hole for
    hand-written rows."""
    from src.services.notification_service import EVENTLESS_REASONS

    reasons = set(re.findall(r"'([^']*)'", _model_check_text()))
    assert reasons == set(EVENTLESS_REASONS)
    assert reasons == {
        "report_reminder",
        "member_joined",
        "daily_reminder",
        "meeting_created",
        "meeting_changed",
        "meeting_cancelled",
        "meeting_reminder",
        "meeting_rsvp",
    }
    # Each fits `notifications.reason` (String(20)).
    assert all(len(r) <= 20 for r in reasons)


def test_the_model_check_is_the_flow_migration_check():
    """The model (and so the conftest `create_all` schema) carries the CHECK of the migration
    that last set it (the calendar migration, Phase 7 D-21)."""
    spec = importlib.util.spec_from_file_location("check_migration", _check_migration_path())
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    assert migration._NOTIFICATIONS_CHECK == _EVENTLESS_CHECK
    assert _model_check_text() == migration._CHECK_CALENDAR
    from src.services.notification_service import MEETING_REASONS

    assert set(migration.MEETING_REASONS) == set(MEETING_REASONS)


# ── ТЗ links: only `ticket_service` writes `ticket_tz_links` (Phase 5.3, IN-07) ──

TZ_LINK_WRITER = SRC / "services" / "ticket_service.py"


def _sql_write_re(table: str) -> re.Pattern[str]:
    return re.compile(
        r"\b(insert\s+(or\s+\w+\s+)?into|replace\s+into|delete\s+from|update)\s+\"?"
        + re.escape(table)
        + r"\b",
        re.IGNORECASE,
    )


_SQL_WRITE = _sql_write_re("ticket_tz_links")


_TZ_LINK = ("TicketTzLink", "ticket_tz_links")
_WRITE_WORDS = ("insert", "update", "delete")


def _mentions(node: ast.AST, words: tuple[str, str]) -> bool:
    text = ast.unparse(node)
    return any(word in text for word in words)


def _mentions_tz_link(node: ast.AST) -> bool:
    return _mentions(node, _TZ_LINK)


def _link_writes(tree: ast.AST, model: str, table: str) -> list[int]:
    """Line numbers that write the link table `table` (model `model`):
    - a `<model>(...)` row;
    - a call whose name has insert, update or delete in it (`insert`, an aliased
      `sqlite_insert`, `bulk_insert_mappings`, ...) with the model or its table in an argument or
      in the receiver (`<model>.__table__.delete()`);
    - in a module that names the model at all, a session's `delete(obj)` (`await
      db.delete(link)`), since the object's type is not visible here (R2 IN-04);
    - a SQL string that names the table after INSERT INTO, REPLACE INTO, DELETE FROM or UPDATE.
    """
    words = (model, table)
    sql_write = _sql_write_re(table)
    lines = _constructs(tree, {model})
    names_the_model = any(
        (isinstance(node, ast.Name) and node.id == model)
        or (isinstance(node, ast.alias) and node.name == model)
        for node in ast.walk(tree)
    )
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            name = (
                f.id
                if isinstance(f, ast.Name)
                else f.attr
                if isinstance(f, ast.Attribute)
                else None
            )
            if name is None or not any(word in name.lower() for word in _WRITE_WORDS):
                continue
            receiver = f.value if isinstance(f, ast.Attribute) else None
            on_the_model = any(
                _mentions(a, words) for a in [*node.args, *(k.value for k in node.keywords)]
            ) or (receiver is not None and _mentions(receiver, words))
            session_delete = (
                names_the_model
                and name == "delete"
                and receiver is not None
                and len(node.args) == 1
                and not node.keywords
            )
            if on_the_model or session_delete:
                lines.append(node.lineno)
        elif (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and sql_write.search(node.value)
        ):
            lines.append(node.lineno)
    return sorted(set(lines))


def _tz_link_writes(tree: ast.AST) -> list[int]:
    """Line numbers that write `ticket_tz_links` (see `_link_writes`)."""
    return _link_writes(tree, *_TZ_LINK)


_TZ_LINK_WRITE_FORMS = {
    "row": "db.add(TicketTzLink(ticket_id=1, tz_item_id=2))",
    "insert": "await db.execute(insert(TicketTzLink).values(ticket_id=1))",
    "aliased-insert": (
        "from sqlalchemy.dialects.sqlite import insert as sqlite_insert\n"
        "await db.execute(sqlite_insert(TicketTzLink).values(ticket_id=1))"
    ),
    "update": "await db.execute(sa.update(TicketTzLink).values(tz_item_id=3))",
    "delete": "await db.execute(delete(TicketTzLink).where(TicketTzLink.ticket_id == 1))",
    "table-insert": "await db.execute(TicketTzLink.__table__.insert().values(ticket_id=1))",
    "table-delete": "await db.execute(TicketTzLink.__table__.delete())",
    "bulk": "db.bulk_insert_mappings(TicketTzLink, [{'ticket_id': 1}])",
    "session-delete": (
        "from ..models import TicketTzLink\n"
        "link = await db.get(TicketTzLink, (1, 2))\n"
        "await db.delete(link)"
    ),
    "sql": "await db.execute(text('DELETE FROM ticket_tz_links WHERE ticket_id = 1'))",
}


@pytest.mark.parametrize("source", _TZ_LINK_WRITE_FORMS.values(), ids=_TZ_LINK_WRITE_FORMS)
def test_the_tz_link_rule_catches_every_write_form(source: str):
    """R2 IN-04: each form of a `ticket_tz_links` write the codebase uses elsewhere is caught."""
    assert _tz_link_writes(ast.parse(source)), source


@pytest.mark.parametrize(
    "source",
    [
        "await db.execute(select(TicketTzLink.tz_item_id).where(TicketTzLink.ticket_id == 1))",
        "await db.delete(ticket)",  # a module that never names TicketTzLink
        "await ticket_service.update_ticket(db, actor=a, ticket=t, patch={'tz_refs': refs})",
    ],
    ids=["read", "other-delete", "through-ticket-service"],
)
def test_the_tz_link_rule_lets_reads_and_other_writes_pass(source: str):
    assert not _tz_link_writes(ast.parse(source)), source


@pytest.mark.parametrize("path", APP_FILES, ids=_rel)
def test_only_ticket_service_writes_tz_links(path: Path):
    """CLAUDE.md invariant (ТЗ): links change only through `ticket_service` (`create_ticket` /
    `update_ticket` with `tz_refs`), which logs exactly one `TZ_CHANGE` per change; nothing else
    writes `ticket_tz_links`, the importer included (it calls `update_ticket`)."""
    if path == TZ_LINK_WRITER:
        return
    bad = _tz_link_writes(ast.parse(path.read_text(encoding="utf-8")))
    assert not bad, f"{_rel(path)} writes ticket_tz_links at lines {bad}"


def test_the_tz_link_rule_sees_the_writer():
    assert TZ_LINK_WRITER in APP_FILES
    lines = _tz_link_writes(ast.parse(TZ_LINK_WRITER.read_text(encoding="utf-8")))
    assert len(lines) >= 2, "ticket_service no longer builds or deletes TicketTzLink rows"


# ── Dependency links: only `ticket_service` writes `ticket_links` (Phase 9, D-06) ──
# The same rule as the ТЗ links, for `TicketLink` / `ticket_links`. The substring match cannot
# confuse the table with its neighbours: `ticket_tz_links` and `ticket_git_links` do not contain
# `ticket_links`, and `TicketTzLink` / `TicketGitLink` do not contain `TicketLink`.

DEP_LINK_WRITER = SRC / "services" / "ticket_service.py"
_DEP_LINK = ("TicketLink", "ticket_links")


def _dep_link_writes(tree: ast.AST) -> list[int]:
    """Line numbers that write `ticket_links` (see `_link_writes`)."""
    return _link_writes(tree, *_DEP_LINK)


_DEP_LINK_WRITE_FORMS = {
    "row": "db.add(TicketLink(ticket_id=1, depends_on_id=2))",
    "insert": "await db.execute(insert(TicketLink).values(ticket_id=1))",
    "aliased-insert": (
        "from sqlalchemy.dialects.sqlite import insert as sqlite_insert\n"
        "await db.execute(sqlite_insert(TicketLink).values(ticket_id=1))"
    ),
    "update": "await db.execute(sa.update(TicketLink).values(depends_on_id=3))",
    "delete": "await db.execute(delete(TicketLink).where(TicketLink.ticket_id == 1))",
    "table-insert": "await db.execute(TicketLink.__table__.insert().values(ticket_id=1))",
    "table-delete": "await db.execute(TicketLink.__table__.delete())",
    "bulk": "db.bulk_insert_mappings(TicketLink, [{'ticket_id': 1}])",
    "session-delete": (
        "from ..models import TicketLink\n"
        "link = await db.get(TicketLink, (1, 2))\n"
        "await db.delete(link)"
    ),
    "sql": "await db.execute(text('DELETE FROM ticket_links WHERE ticket_id = 1'))",
    "sql-insert": "await db.execute(text('INSERT OR IGNORE INTO ticket_links VALUES (1, 2)'))",
}


@pytest.mark.parametrize("source", _DEP_LINK_WRITE_FORMS.values(), ids=_DEP_LINK_WRITE_FORMS)
def test_the_dependency_link_rule_catches_every_write_form(source: str):
    """Each form of a `ticket_links` write the codebase uses elsewhere is caught."""
    assert _dep_link_writes(ast.parse(source)), source


@pytest.mark.parametrize(
    "source",
    [
        "await db.execute(select(TicketLink.depends_on_id).where(TicketLink.ticket_id == 1))",
        "await db.execute(select(Ticket).join(TicketLink, TicketLink.ticket_id == Ticket.id))",
        "await db.delete(ticket)",  # a module that never names TicketLink
        "await db.execute(delete(TicketTzLink).where(TicketTzLink.ticket_id == 1))",
        "await db.execute(delete(TicketGitLink).where(TicketGitLink.ticket_id == 1))",
        "await db.execute(text('DELETE FROM ticket_tz_links WHERE ticket_id = 1'))",
        "await db.execute(text('DELETE FROM ticket_git_links WHERE ticket_id = 1'))",
        "await ticket_service.update_ticket(db, actor=a, ticket=t, patch={'depends_on': refs})",
        "await ticket_service.add_dependency(db, actor=a, ticket=t, depends_on_ref=ref)",
    ],
    ids=[
        "read",
        "join",
        "other-delete",
        "tz-link-delete",
        "git-link-delete",
        "tz-link-sql",
        "git-link-sql",
        "through-update-ticket",
        "through-add-dependency",
    ],
)
def test_the_dependency_link_rule_lets_reads_and_other_writes_pass(source: str):
    assert not _dep_link_writes(ast.parse(source)), source


@pytest.mark.parametrize("path", APP_FILES, ids=_rel)
def test_only_ticket_service_writes_ticket_links(path: Path):
    """CLAUDE.md invariant (dependencies, Phase 9 D-06): links change only through
    `ticket_service` (`create_ticket` / `update_ticket` with `depends_on`, and the single-link
    helpers that call `update_ticket`), which checks the rights and logs exactly one
    `DEPENDENCY_CHANGE` per change; nothing else writes `ticket_links`."""
    if path == DEP_LINK_WRITER:
        return
    bad = _dep_link_writes(ast.parse(path.read_text(encoding="utf-8")))
    assert not bad, f"{_rel(path)} writes ticket_links at lines {bad}"


def test_the_dependency_link_rule_sees_the_writer():
    assert DEP_LINK_WRITER in APP_FILES
    lines = _dep_link_writes(ast.parse(DEP_LINK_WRITER.read_text(encoding="utf-8")))
    assert len(lines) >= 2, "ticket_service no longer builds or deletes TicketLink rows"


# ── The database schema page's service and the docs writer (Phase 11, 11-04) ─────────────────

DB_SCHEMA_SERVICE = SRC / "services" / "db_schema_service.py"
DOCS_WRITER = SRC / "services" / "docs_service.py"


def test_the_db_schema_service_imports_no_http_client_and_no_worker():
    mods = _imported_modules(
        ast.parse(DB_SCHEMA_SERVICE.read_text(encoding="utf-8")), DB_SCHEMA_SERVICE
    )
    assert any(mod[:2] == ["services", "docs_service"] for _, mod in mods), "checks nothing"
    bad = [
        (line, ".".join(mod))
        for line, mod in mods
        if mod[:1] == ["worker"]
        or mod[:2] == ["<ext>", "httpx"]
        or mod[:2] == ["integrations", "github_client"]
    ]
    assert not bad, f"db_schema_service imports a client or the worker: {bad}"


@pytest.mark.parametrize("path", APP_FILES, ids=_rel)
def test_only_docs_service_builds_doc_pages_and_versions(path: Path):
    """Generated pages, repo pages and team pages all come from `docs_service`, so the read-only
    rule, the reserved roots and the section rebuild can never be bypassed."""
    if path == DOCS_WRITER:
        return
    bad = _constructs(ast.parse(path.read_text(encoding="utf-8")), {"DocPage", "DocPageVersion"})
    assert not bad, f"{_rel(path)} builds DocPage/DocPageVersion rows at lines {bad}"


def test_the_doc_page_rule_sees_the_writer():
    tree = ast.parse(DOCS_WRITER.read_text(encoding="utf-8"))
    assert _constructs(tree, {"DocPage"}) and _constructs(tree, {"DocPageVersion"})


# ── PR store and publications (Phase 12) ──────────────────────────────────────────────────────
# The one-writer rules use `_link_writes`. The names cannot be confused with their neighbours:
# no other model or table contains `GithubPullRequest`, `github_pull_requests`,
# `TelegramDestination`, `telegram_destinations`, `TelegramSubscription` or
# `telegram_subscriptions`, and an outbox row's `destination_id` names neither.

PR_STORE_WRITER = SRC / "services" / "github_service.py"
PUBLICATION_WRITER = SRC / "services" / "publication_service.py"
_ONE_WRITER = {
    "pr-store": (("GithubPullRequest", "github_pull_requests"), PR_STORE_WRITER),
    "destinations": (("TelegramDestination", "telegram_destinations"), PUBLICATION_WRITER),
    "subscriptions": (("TelegramSubscription", "telegram_subscriptions"), PUBLICATION_WRITER),
}


def _write_forms(model: str, table: str) -> dict[str, str]:
    """Each form of a write the codebase uses elsewhere, for `model` / `table`."""
    return {
        "row": f"db.add({model}(id=1))",
        "insert": f"await db.execute(insert({model}).values(id=1))",
        "aliased-insert": (
            "from sqlalchemy.dialects.sqlite import insert as sqlite_insert\n"
            f"await db.execute(sqlite_insert({model}).values(id=1))"
        ),
        "update": f"await db.execute(sa.update({model}).values(id=3))",
        "delete": f"await db.execute(delete({model}).where({model}.id == 1))",
        "table-insert": f"await db.execute({model}.__table__.insert().values(id=1))",
        "table-delete": f"await db.execute({model}.__table__.delete())",
        "bulk": f"db.bulk_insert_mappings({model}, [{{'id': 1}}])",
        "session-delete": (
            f"from ..models import {model}\nrow = await db.get({model}, 1)\nawait db.delete(row)"
        ),
        "sql": f"await db.execute(text('DELETE FROM {table} WHERE id = 1'))",
        "sql-insert": f"await db.execute(text('INSERT OR IGNORE INTO {table} VALUES (1)'))",
        "sql-update": f"await db.execute(text('UPDATE {table} SET id = 2'))",
    }


_ONE_WRITER_FORMS = [
    pytest.param(names, source, id=f"{rule}-{form}")
    for rule, (names, _writer) in _ONE_WRITER.items()
    for form, source in _write_forms(*names).items()
]


@pytest.mark.parametrize(("names", "source"), _ONE_WRITER_FORMS)
def test_the_publication_and_pr_store_rules_catch_every_write_form(
    names: tuple[str, str], source: str
):
    assert _link_writes(ast.parse(source), *names), source


_ONE_WRITER_PASSES = {
    "pr-store": [
        "await db.execute(select(GithubPullRequest).where(GithubPullRequest.state == 'open'))",
        "await db.execute(select(Ticket).join(GithubPullRequest, GithubPullRequest.id == 1))",
        "await github_service.record_pr_snapshot(db, snap, now=now, source='webhook')",
        "await github_service.digest_prs(db, since_id=0, now=now)",
        "await github_service.prune_pull_requests(db, now=now)",
        "await db.delete(ticket)",  # a module that never names the model
    ],
    "destinations": [
        "await db.execute(select(TelegramDestination).where(TelegramDestination.user_id == 1))",
        "await db.execute(update(OutboundTelegram).values(destination_id=None))",
        "await publication_service.ensure_user_dm(db, user_id=1, now=now)",
        "await db.delete(ticket)",
    ],
    "subscriptions": [
        "await db.execute(select(TelegramSubscription.id).where(TelegramSubscription.enabled))",
        "await db.execute(select(OutboundTelegram).join(TelegramSubscription, x == y))",
        "await publication_service.sync_user_subscriptions(db, topic=t, user_ids=[], now=now)",
        "await publication_service.record_state(db, sub, state, now=now, queued=False)",
        "await db.delete(ticket)",
    ],
}


@pytest.mark.parametrize(
    ("names", "source"),
    [
        pytest.param(_ONE_WRITER[rule][0], source, id=f"{rule}-{i}")
        for rule, sources in _ONE_WRITER_PASSES.items()
        for i, source in enumerate(sources)
    ],
)
def test_the_publication_and_pr_store_rules_let_reads_and_calls_pass(
    names: tuple[str, str], source: str
):
    assert not _link_writes(ast.parse(source), *names), source


@pytest.mark.parametrize("path", APP_FILES, ids=_rel)
def test_only_github_service_writes_the_pr_store(path: Path):
    """D-12: `github_pull_requests` is written only by `github_service` (the snapshot writer and
    the prune), so the webhook, the reconcile and the digest all see one store."""
    if path == PR_STORE_WRITER:
        return
    bad = _link_writes(ast.parse(path.read_text(encoding="utf-8")), *_ONE_WRITER["pr-store"][0])
    assert not bad, f"{_rel(path)} writes github_pull_requests at lines {bad}"


@pytest.mark.parametrize("path", APP_FILES, ids=_rel)
def test_only_publication_service_writes_destinations_and_subscriptions(path: Path):
    """D-16, D-17: destinations and subscriptions have one writer; Telegram code (the bot's
    commands, the outbox, the worker's Telegram step) only reads them."""
    if path == PUBLICATION_WRITER:
        return
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for rule in ("destinations", "subscriptions"):
        bad = _link_writes(tree, *_ONE_WRITER[rule][0])
        assert not bad, f"{_rel(path)} writes {_ONE_WRITER[rule][0][1]} at lines {bad}"


@pytest.mark.parametrize("rule", list(_ONE_WRITER))
def test_the_publication_and_pr_store_rules_see_the_writer(rule: str):
    names, writer = _ONE_WRITER[rule]
    assert writer in APP_FILES
    lines = _link_writes(ast.parse(writer.read_text(encoding="utf-8")), *names)
    assert lines, f"{_rel(writer)} no longer writes {names[1]}"


def _kind(call: ast.Call) -> ast.expr | None:
    return next((k.value for k in call.keywords if k.arg == "kind"), None)


def _is_constant(node: ast.expr | None, value: str) -> bool:
    return isinstance(node, ast.Constant) and node.value == value


def _chat_publications(tree: ast.AST) -> list[int]:
    """Line numbers that could queue a publication to a chat (D-12, D-17: only `user_dm` has a
    sender and a bind flow):
    - a `TelegramDestination(...)` row, or a `.values(...)` on a statement over
      `TelegramDestination`, whose `kind` is anything but the constant `user_dm` (a chat kind,
      a variable, or no kind at all);
    - an `OutboundTelegram(...)` row or any `.values(...)` whose `kind` is the constant `pub`."""
    lines: list[int] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else None
        kind = _kind(node)
        receiver = f.value if isinstance(f, ast.Attribute) else None
        destination = name == "TelegramDestination" or (
            name == "values"
            and receiver is not None
            and _mentions(receiver, ("TelegramDestination", "telegram_destinations"))
        )
        if destination and not _is_constant(kind, "user_dm"):
            lines.append(node.lineno)
        if name in ("OutboundTelegram", "values") and _is_constant(kind, "pub"):
            lines.append(node.lineno)
    return sorted(set(lines))


_CHAT_PUBLICATION_FORMS = {
    "channel": "db.add(TelegramDestination(kind='channel', chat_id=-100123))",
    "team-chat": "db.add(models.TelegramDestination(kind='team_chat', chat_id=-100124))",
    "variable-kind": "db.add(TelegramDestination(kind=kind, chat_id=chat))",
    "no-kind": "db.add(TelegramDestination(chat_id=chat))",
    "insert-channel": "await db.execute(insert(TelegramDestination).values(kind='channel'))",
    "pub-row": "db.add(OutboundTelegram(kind='pub', destination_id=3, topic='pr_digest'))",
    "pub-values": "await db.execute(sqlite_insert(OutboundTelegram).values(kind='pub'))",
}


@pytest.mark.parametrize("source", _CHAT_PUBLICATION_FORMS.values(), ids=_CHAT_PUBLICATION_FORMS)
def test_the_no_chat_publication_rule_catches_every_form(source: str):
    assert _chat_publications(ast.parse(source)), source


@pytest.mark.parametrize(
    "source",
    [
        "db.add(TelegramDestination(kind='user_dm', user_id=1))",
        "sqlite_insert(TelegramDestination).values(kind='user_dm', user_id=1, binding_gen=0)",
        "db.add(OutboundTelegram(kind='dm', user_id=1))",
        "await db.execute(sqlite_insert(OutboundTelegram).values(kind='dm', topic='pr_digest'))",
        "await db.execute(select(TelegramDestination).where(TelegramDestination.kind == 'channel'))",
    ],
    ids=["user-dm-row", "user-dm-insert", "dm-row", "dm-values", "read"],
)
def test_the_no_chat_publication_rule_lets_dms_and_reads_pass(source: str):
    assert not _chat_publications(ast.parse(source)), source


@pytest.mark.parametrize("path", APP_FILES, ids=_rel)
def test_no_app_module_queues_a_publication_to_a_chat(path: Path):
    """D-12, D-17 (T-12-21): a chat destination has no bind flow yet, so no code may build one
    or queue a `pub` row; `queue_publication` refuses them at runtime too."""
    bad = _chat_publications(ast.parse(path.read_text(encoding="utf-8")))
    assert not bad, f"{_rel(path)} builds a chat destination or a pub row at lines {bad}"


def test_the_no_chat_publication_rule_sees_the_user_dm_writer():
    """The rule really looks at the one destination writer: its `user_dm` insert is the form the
    rule inspects, and a `kind` changed there would be caught."""
    source = PUBLICATION_WRITER.read_text(encoding="utf-8")
    assert 'kind="user_dm"' in source
    assert _chat_publications(ast.parse(source.replace('kind="user_dm"', 'kind="channel"')))


# Rule 38 (security audit flag 1): only `telegram_outbox_service.queue_publication` queues a
# publication, so its topic, kind and destination checks can never be bypassed. A publication row
# is an outbox row that carries a `topic` or a `destination_id` (anything but the constant None).

PUBLICATION_QUEUE = SRC / "services" / "telegram_outbox_service.py"
_OUTBOX_NAMES = ("OutboundTelegram", "outbound_telegram")


def _publication_rows(tree: ast.AST) -> list[int]:
    lines: list[int] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else None
        receiver = f.value if isinstance(f, ast.Attribute) else None
        outbox = name == "OutboundTelegram" or (
            name == "values" and receiver is not None and _mentions(receiver, _OUTBOX_NAMES)
        )
        if not outbox:
            continue
        for k in node.keywords:
            if k.arg in ("topic", "destination_id") and not _is_constant_none(k.value):
                lines.append(node.lineno)
    return sorted(set(lines))


def _is_constant_none(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and node.value is None


_PUBLICATION_ROW_FORMS = {
    "row": "db.add(OutboundTelegram(kind='dm', user_id=1, topic='pr_digest'))",
    "row-destination": "db.add(models.OutboundTelegram(kind='dm', destination_id=d))",
    "insert": "await db.execute(sqlite_insert(OutboundTelegram).values(kind='dm', topic=t))",
    "update": "await db.execute(update(OutboundTelegram).values(destination_id=3))",
}


@pytest.mark.parametrize("source", _PUBLICATION_ROW_FORMS.values(), ids=_PUBLICATION_ROW_FORMS)
def test_the_publication_queue_rule_catches_every_form(source: str):
    assert _publication_rows(ast.parse(source)), source


@pytest.mark.parametrize(
    "source",
    [
        "db.add(OutboundTelegram(kind='dm', user_id=1))",
        "await db.execute(update(OutboundTelegram).values(destination_id=None))",
        "await db.execute(select(OutboundTelegram).where(OutboundTelegram.topic == 'pr_digest'))",
        "await db.execute(sqlite_insert(TelegramSubscription).values(topic=t, destination_id=d))",
        "await telegram_outbox_service.queue_publication(db, subscription=s, body=b, now=now)",
    ],
    ids=["dm-row", "set-null", "read", "subscription", "call"],
)
def test_the_publication_queue_rule_lets_dms_reads_and_calls_pass(source: str):
    assert not _publication_rows(ast.parse(source)), source


@pytest.mark.parametrize("path", APP_FILES, ids=_rel)
def test_only_the_outbox_service_queues_a_publication(path: Path):
    """CLAUDE.md rule 38: a publication (an outbox row with a topic or a destination) is queued
    only by `telegram_outbox_service.queue_publication`."""
    if path == PUBLICATION_QUEUE:
        return
    bad = _publication_rows(ast.parse(path.read_text(encoding="utf-8")))
    assert not bad, f"{_rel(path)} writes an outbox row with a topic or destination at {bad}"


def test_the_publication_queue_rule_sees_the_writer():
    tree = ast.parse(PUBLICATION_QUEUE.read_text(encoding="utf-8"))
    assert _publication_rows(tree), "queue_publication no longer writes a topic row"


def _named_app_modules(name: str) -> set[tuple[str, ...]]:
    """`_app_and_stdlib`'s app modules without the bare package of a `from ..pkg import x`
    (its `x` is listed on its own)."""
    app, _ext = _app_and_stdlib(name)
    return {mod for mod in app if len(mod) == 2}


def test_pr_digest_is_pure():
    """D-02, D-07: the selection rules import only the standard library: no settings, no
    database, no network, no clock (`now` and `since` are inputs)."""
    app, ext = _app_and_stdlib("core/pr_digest.py")
    assert not app, app
    assert ext <= {"__future__", "dataclasses", "datetime", "re", "typing"}, ext


def test_pr_digest_format_is_pure():
    """D-04, D-07: the digest's text is built from the selection with the shared escaping and
    budget helpers only."""
    app = _named_app_modules("integrations/pr_digest_format.py")
    _, ext = _app_and_stdlib("integrations/pr_digest_format.py")
    assert app, "pr_digest_format imports no app module: the rule checks nothing"
    assert app <= {
        ("integrations", "telegram_format"),
        ("integrations", "telegram_cards"),
        ("core", "pr_digest"),
    }, app
    assert ext <= {"__future__", "dataclasses", "datetime", "typing"}, ext


PR_DIGEST_SERVICE = SRC / "services" / "pr_digest_service.py"
PR_DIGEST_FORBIDDEN = [
    TELEGRAM_CLIENT,
    ["services", "notification_service"],
    ["services", "event_logger"],
    ["services", "ticket_service"],
]
PUBLICATION_FORBIDDEN = [TELEGRAM_CLIENT, ["services", "telegram_outbox_service"]]


def _forbidden_imports(path: Path, forbidden: list[list[str]]) -> list[tuple[int, str]]:
    mods = _imported_modules(ast.parse(path.read_text(encoding="utf-8")), path)
    return [
        (line, ".".join(mod))
        for line, mod in mods
        if mod[:1] == ["worker"] or any(mod[: len(f)] == f for f in forbidden)
    ]


def test_the_pr_digest_service_imports_no_client_no_bell_writer_and_no_worker():
    """D-08, D-16: the digest job queues through the outbox and the publication service only;
    it never calls Telegram, never writes a bell notice, an event or a ticket."""
    mods = _imported_modules(
        ast.parse(PR_DIGEST_SERVICE.read_text(encoding="utf-8")), PR_DIGEST_SERVICE
    )
    assert any(mod[:2] == ["services", "publication_service"] for _, mod in mods), (
        "pr_digest_service no longer goes through publication_service"
    )
    bad = _forbidden_imports(PR_DIGEST_SERVICE, PR_DIGEST_FORBIDDEN)
    assert not bad, f"pr_digest_service imports a client, a bell writer or the worker: {bad}"


def test_the_publication_service_imports_no_client_no_outbox_and_no_worker():
    """D-12, D-16: the one writer of destinations and subscriptions makes no Telegram call and
    queues nothing itself (the outbox imports it, never the other way round)."""
    mods = _imported_modules(
        ast.parse(PUBLICATION_WRITER.read_text(encoding="utf-8")), PUBLICATION_WRITER
    )
    assert any(mod[:1] == ["models"] for _, mod in mods), "checks nothing"
    bad = _forbidden_imports(PUBLICATION_WRITER, PUBLICATION_FORBIDDEN)
    assert not bad, f"publication_service imports a client, the outbox or the worker: {bad}"
