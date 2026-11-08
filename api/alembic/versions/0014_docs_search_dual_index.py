"""docs search dual index: unstemmed doc_sections_fts plus porter doc_sections_stem_fts (R2 WR-02)

0013 created doc_sections_fts with `tokenize='porter unicode61'`. Porter stores English stems
("conventions" -> `convent`, "migration" -> `migrat`), and docs search puts a prefix `*` on every
term of 3+ characters (gate decision A4), so a partly typed word such as `conventi`, `migrati` or
`authenticat` matched nothing: the prefix is compared against the stems. Dropping porter alone
fixed that but broke the opposite case (round 2 WR-02): a full inflected word longer than the
stored form (`conventions` for "convention", `deployed` for "deploys") no longer matched.

So the docs keep two derived indexes over the same content, and `docs_service.search_docs`
accepts a term when either one matches it:
- `doc_sections_fts`, `tokenize='unicode61 remove_diacritics 2'`: whole lowercased words, for the
  prefix query (partly typed words, Russian inflections). `remove_diacritics 2` folds Latin
  accents (`café` finds `cafe`); it does not fold ё/е (a known gap in docs/ARCHITECTURE.md);
- `doc_sections_stem_fts`, `tokenize='porter unicode61 remove_diacritics 2'`: English stems, for
  the whole-word query (plural, past tense, -ing forms).

Both are external-content FTS5 tables on doc_sections with their own three triggers
(`doc_sections_a{i,d,u}` and `doc_sections_stem_a{i,d,u}`), refilled from doc_sections with FTS5
`rebuild` (doc_sections is the content table, so no data is lost and nothing else is read). The
`_fts` suffix keeps both and their shadow tables out of `alembic check`. tickets_fts and
comments_fts are untouched, and there is no batch mode anywhere. The previous release (0012)
has no docs at all, so it never reads these tables (_docs/MIGRATIONS.md). Mirrored in
`tests/conftest.py`. The downgrade drops the stem index and restores the 0013 tokenizer. No app
import.

Revision ID: 0014
Revises: 0013
Create Date: 2026-11-08

"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UNSTEMMED = "unicode61 remove_diacritics 2"
STEMMED = "porter unicode61 remove_diacritics 2"


def _create_index(table: str, trigger_prefix: str, tokenize: str) -> None:
    """An external-content FTS5 index on doc_sections, its three sync triggers, then a refill."""
    for suffix in ("au", "ad", "ai"):
        op.execute(f"DROP TRIGGER IF EXISTS {trigger_prefix}_{suffix}")
    op.execute(f"DROP TABLE IF EXISTS {table}")
    op.execute(
        f"CREATE VIRTUAL TABLE {table} USING fts5("
        "heading, text, content='doc_sections', content_rowid='id', "
        f"tokenize='{tokenize}')"
    )
    op.execute(
        f"""
        CREATE TRIGGER {trigger_prefix}_ai AFTER INSERT ON doc_sections BEGIN
          INSERT INTO {table}(rowid, heading, text) VALUES (new.id, new.heading, new.text);
        END
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER {trigger_prefix}_ad AFTER DELETE ON doc_sections BEGIN
          INSERT INTO {table}({table}, rowid, heading, text)
          VALUES ('delete', old.id, old.heading, old.text);
        END
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER {trigger_prefix}_au AFTER UPDATE ON doc_sections BEGIN
          INSERT INTO {table}({table}, rowid, heading, text)
          VALUES ('delete', old.id, old.heading, old.text);
          INSERT INTO {table}(rowid, heading, text) VALUES (new.id, new.heading, new.text);
        END
        """
    )
    # Refill the index from the content table (every existing section, no app code).
    op.execute(f"INSERT INTO {table}({table}) VALUES ('rebuild')")


def _drop_index(table: str, trigger_prefix: str) -> None:
    for suffix in ("au", "ad", "ai"):
        op.execute(f"DROP TRIGGER IF EXISTS {trigger_prefix}_{suffix}")
    op.execute(f"DROP TABLE IF EXISTS {table}")


def upgrade() -> None:
    _create_index("doc_sections_fts", "doc_sections", UNSTEMMED)
    _create_index("doc_sections_stem_fts", "doc_sections_stem", STEMMED)


def downgrade() -> None:
    _drop_index("doc_sections_stem_fts", "doc_sections_stem")
    _create_index("doc_sections_fts", "doc_sections", "porter unicode61")
