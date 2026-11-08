"""Autogenerate guard: no Alembic batch mode on `tickets`, `comments` or `doc_sections` (D-29,
review WR-10; `doc_sections` since 05-02).

`alembic/env.py` sets `render_as_batch=True` so autogenerate stays SQLite-friendly for the other
tables. Batch mode rebuilds a table (CREATE new, copy, DROP old, RENAME), and the DROP takes the
FTS5 sync triggers with it: that is how 0003 silently broke ticket search.

`process_revision_directives` is wired into `env.py`. For every table in `FTS_TABLES` it:
- unwraps add/drop column and create/drop index ops, so they render as plain `op.add_column(...)`
  and friends. SQLite runs these as an in-place ALTER, with no rebuild;
- refuses everything else, such as an alter_column or a constraint change. Those need a
  hand-written migration that recreates the FTS triggers.
"""

from __future__ import annotations

from alembic.operations import ops

# Every table with FTS5 sync triggers (0013 added `doc_sections` → `doc_sections_fts`; 0014 gave
# it a second index, `doc_sections_stem_fts`).
FTS_TABLES = frozenset({"tickets", "comments", "doc_sections"})

_PLAIN_OK = (ops.AddColumnOp, ops.DropColumnOp, ops.CreateIndexOp, ops.DropIndexOp)


class BatchOnFtsTableError(RuntimeError):
    pass


def _unwrap(container: ops.OpContainer) -> None:
    out: list[ops.MigrateOperation] = []
    for op in container.ops:
        if isinstance(op, ops.ModifyTableOps) and op.table_name in FTS_TABLES:
            bad = [type(o).__name__ for o in op.ops if not isinstance(o, _PLAIN_OK)]
            if bad:
                raise BatchOnFtsTableError(
                    f"autogenerate wants {', '.join(bad)} on '{op.table_name}', which needs "
                    "Alembic batch mode. A batch rebuild drops the FTS5 triggers (D-29). "
                    "Write this migration by hand and recreate the triggers (see 0006)."
                )
            out.extend(op.ops)
        else:
            out.append(op)
    container.ops = out


def process_revision_directives(context, revision, directives) -> None:
    for script in directives:
        for container in (*script.upgrade_ops_list, *script.downgrade_ops_list):
            _unwrap(container)
