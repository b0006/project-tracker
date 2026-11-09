"""Layering rules checked on the source (D-08, D-31):

- services only `flush()`: no `.commit()` or `.rollback()` call anywhere in `src/services/` (the
  REST handler, MCP tool or CLI command owns the transaction; a service undoes its own failed write
  with a savepoint, WR-13);
- the MCP package never imports the REST layer (`src.api` or a relative `..api`); both adapters
  call the same services instead;
- only `event_logger` and `notification_service` build `Notification` rows, and the event-less
  reasons `notify_user` accepts are exactly the ones the notifications CHECK allows (D-21).
"""

from __future__ import annotations

import ast
import importlib.util
import re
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


# The CHECK that lets a notice have no ticket event (model, the flow migration `*_daily.py`, and
# through `create_all` the test DB that conftest builds). Found by its slug, so the D-27 renumber
# touches only the migration file.
_EVENTLESS_CHECK = "ck_notifications_event_or_reminder"


def _flow_migration_path() -> Path:
    (path,) = sorted((SRC.parent / "alembic" / "versions").glob("*_daily.py"))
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
    assert reasons == {"report_reminder", "member_joined", "daily_reminder"}


def test_the_model_check_is_the_flow_migration_check():
    """The model (and so the conftest `create_all` schema) carries the flow migration's CHECK."""
    spec = importlib.util.spec_from_file_location("flow_migration", _flow_migration_path())
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    assert migration._NOTIFICATIONS_CHECK == _EVENTLESS_CHECK
    assert _model_check_text() == migration._CHECK_DAILY
