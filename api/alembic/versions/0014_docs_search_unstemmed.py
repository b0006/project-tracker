"""docs search unstemmed: rebuild doc_sections_fts with `unicode61 remove_diacritics 2` (05 WR-01)

0013 created doc_sections_fts with `tokenize='porter unicode61'`. Porter stores English stems
("conventions" -> `convent`, "migration" -> `migrat`), and docs search puts a prefix `*` on every
term of 3+ characters (gate decision A4), so a partly typed word such as `conventi`, `migrati` or
`authenticat` matched nothing: the prefix is compared against the stems. Without porter the
index keeps whole lowercased words and the prefix `*` covers inflections in English and Russian
alike. `remove_diacritics 2` folds Latin accents (`café` finds `cafe`); it does not fold ё/е
(a known gap in docs/ARCHITECTURE.md).

Only the derived docs index changes: the external-content FTS5 table is dropped with its three
triggers, re-created with the new tokenizer and refilled from doc_sections with FTS5 `rebuild`
(doc_sections is the content table, so no data is lost and nothing else is read). tickets_fts
and comments_fts are untouched, and there is no batch mode anywhere. The previous release's code
works on this schema (same table, same columns; _docs/MIGRATIONS.md). Mirrored in
`tests/conftest.py`. The downgrade restores the 0013 tokenizer the same way. No app import.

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

_TRIGGERS = ("doc_sections_au", "doc_sections_ad", "doc_sections_ai")


def _recreate(tokenize: str) -> None:
    for trigger in _TRIGGERS:
        op.execute(f"DROP TRIGGER IF EXISTS {trigger}")
    op.execute("DROP TABLE IF EXISTS doc_sections_fts")
    op.execute(
        "CREATE VIRTUAL TABLE doc_sections_fts USING fts5("
        "heading, text, content='doc_sections', content_rowid='id', "
        f"tokenize='{tokenize}')"
    )
    op.execute(
        """
        CREATE TRIGGER doc_sections_ai AFTER INSERT ON doc_sections BEGIN
          INSERT INTO doc_sections_fts(rowid, heading, text) VALUES (new.id, new.heading, new.text);
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER doc_sections_ad AFTER DELETE ON doc_sections BEGIN
          INSERT INTO doc_sections_fts(doc_sections_fts, rowid, heading, text)
          VALUES ('delete', old.id, old.heading, old.text);
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER doc_sections_au AFTER UPDATE ON doc_sections BEGIN
          INSERT INTO doc_sections_fts(doc_sections_fts, rowid, heading, text)
          VALUES ('delete', old.id, old.heading, old.text);
          INSERT INTO doc_sections_fts(rowid, heading, text) VALUES (new.id, new.heading, new.text);
        END
        """
    )
    # Refill the index from the content table (every existing section, no app code).
    op.execute("INSERT INTO doc_sections_fts(doc_sections_fts) VALUES ('rebuild')")


def upgrade() -> None:
    _recreate("unicode61 remove_diacritics 2")


def downgrade() -> None:
    _recreate("porter unicode61")
