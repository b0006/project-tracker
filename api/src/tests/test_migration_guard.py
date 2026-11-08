"""WR-10: nothing may put `tickets` or `comments` through Alembic batch mode (D-29): neither a
committed revision nor autogenerate, which `render_as_batch=True` would otherwise steer into it."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.autogenerate import produce_migrations, render_python_code
from alembic.operations import ops
from alembic.runtime.migration import MigrationContext

from src.core.migration_guard import (
    FTS_TABLES,
    BatchOnFtsTableError,
    process_revision_directives,
)
from src.models import Base

from .test_migrations import _ok

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
# 0003 is the historical revision that broke the triggers (0006 repaired them). It stays as it is.
_GRANDFATHERED = {"0003"}


def _revisions() -> list[Path]:
    return sorted(p for p in VERSIONS.glob("[0-9][0-9][0-9][0-9]_*.py"))


def _batch_tables(path: Path) -> list[str]:
    hits = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "batch_alter_table"
        ):
            args = [*node.args, *(k.value for k in node.keywords if k.arg == "table_name")]
            hits += [a.value for a in args[:1] if isinstance(a, ast.Constant)]
    return hits


def test_the_glob_finds_the_revisions():
    names = [p.name[:4] for p in _revisions()]
    assert "0003" in names and "0006" in names


@pytest.mark.parametrize("path", _revisions(), ids=lambda p: p.name)
def test_no_revision_batches_an_fts_table(path: Path):
    if path.name[:4] in _GRANDFATHERED:
        assert set(_batch_tables(path)) & {"tickets"}  # the detector does see the known case
        return
    bad = sorted(set(_batch_tables(path)) & FTS_TABLES)
    assert not bad, f"{path.name} uses batch_alter_table on {bad} (drops the FTS triggers)"


# ── The autogenerate hook ────────────────────────────────────────────────────


def _script(*table_ops: ops.ModifyTableOps) -> ops.MigrationScript:
    return ops.MigrationScript(
        rev_id="x",
        upgrade_ops=ops.UpgradeOps(ops=list(table_ops)),
        downgrade_ops=ops.DowngradeOps(ops=[]),
    )


def test_hook_unwraps_plain_column_ops_on_fts_tables_only():
    add = ops.AddColumnOp("tickets", sa.Column("estimate_hours", sa.Integer()))
    users = ops.ModifyTableOps("users", [ops.AlterColumnOp("users", "name", nullable=True)])
    script = _script(ops.ModifyTableOps("tickets", [add]), users)
    process_revision_directives(None, None, [script])
    assert script.upgrade_ops.ops == [add, users]


@pytest.mark.parametrize("table", ["tickets", "comments", "doc_sections"])
def test_hook_refuses_a_rebuild_on_fts_tables(table):
    alter = ops.AlterColumnOp(table, "body_md", nullable=True)
    with pytest.raises(BatchOnFtsTableError, match=table):
        process_revision_directives(None, None, [_script(ops.ModifyTableOps(table, [alter]))])


def test_autogenerate_renders_a_new_tickets_column_without_batch(tmp_path: Path):
    db = tmp_path / "head.db"
    _ok(db, "upgrade", "head")
    metadata = sa.MetaData()
    for table in Base.metadata.sorted_tables:
        table.to_metadata(metadata)
    metadata.tables["tickets"].append_column(sa.Column("estimate_hours", sa.Integer()))

    engine = sa.create_engine(f"sqlite:///{db}")
    try:
        with engine.connect() as conn:
            mc = MigrationContext.configure(
                conn,
                opts={
                    "render_as_batch": True,
                    "include_object": lambda o, name, type_, *_: (
                        not (type_ == "table" and name and ("_fts" in name))
                    ),
                },
            )
            script = produce_migrations(mc, metadata)
    finally:
        engine.dispose()

    before = render_python_code(script.upgrade_ops, render_as_batch=True)
    assert "batch_alter_table('tickets'" in before  # what env.py's setting does on its own

    process_revision_directives(None, None, [script])
    after = render_python_code(script.upgrade_ops, render_as_batch=True)
    assert "batch_alter_table" not in after
    assert re.search(r"op\.add_column\('tickets', sa\.Column\('estimate_hours'", after), after


def test_env_wires_the_hook_online_and_offline():
    env = (VERSIONS.parent / "env.py").read_text(encoding="utf-8")
    assert env.count("process_revision_directives=process_revision_directives") == 2
