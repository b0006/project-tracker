"""The pure generated-page builder (`core/schema_doc.py`, Phase 11: D-05, D-10, D-12, D-18):
relationships (RESEARCH Pattern 5), the mermaid escaping rules, Markdown escaping (Pitfall 12,
T-11-08), heading anchors, determinism and the goldens, the empty state and the size fallback.

`UPDATE_SCHEMA_GOLDEN=1` rewrites the two golden files instead of comparing them (used when the
generator changes on purpose, e.g. 11-05 after the real mermaid parser asks for a fix); never set
it in CI. Review the diff of the goldens line by line before committing them.
"""

from __future__ import annotations

import os
import re
from datetime import UTC, datetime
from pathlib import Path

import pytest

from src.core import doc_outline, schema_doc
from src.core.prisma_schema import Schema, parse
from src.core.schema_doc import (
    SourceInfo,
    er_diagram,
    md_paragraph,
    page_title,
    relationships,
    render,
)

GOLDEN_UPDATE = os.environ.get("UPDATE_SCHEMA_GOLDEN") == "1"

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "prisma"
SAMPLE = FIXTURES / "planktonic_sample.prisma"
EMPTY = FIXTURES / "empty.prisma"
GOLDEN_PAGE = FIXTURES / "planktonic_sample.expected.md"
GOLDEN_ENTITIES = FIXTURES / "planktonic_sample.entities.mmd"

SHA = "0123456789abcdef0123456789abcdef01234567"
SOURCE = SourceInfo(
    "ulbi-project-group-12/planktonic",
    "apps/api/prisma/schema.prisma",
    SHA,
    datetime(2026, 11, 20, 14, 3, 27, tzinfo=UTC),
)


@pytest.fixture(scope="module")
def schema() -> Schema:
    return parse(SAMPLE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def page(schema: Schema) -> str:
    return render(schema, source=SOURCE)


@pytest.fixture(scope="module")
def diagram(schema: Schema) -> str:
    return er_diagram(schema)


def _check_golden(path: Path, actual: str) -> None:
    if GOLDEN_UPDATE:
        path.write_text(actual, encoding="utf-8")
        return
    assert actual == path.read_text(encoding="utf-8"), f"{path.name} differs from the generator"


def _section(page: str, heading: str) -> str:
    start = page.index(f"\n{heading}\n")
    level = heading.split(" ", 1)[0]
    nxt = page.find(f"\n{level} ", start + 1)
    return page[start : nxt if nxt >= 0 else len(page)]


# --- relationships ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "line",
    [
        '"User" ||--o{ "Session" : "user"',
        '"User" ||--o{ "Message" : "author"',
        '"Message" |o--o{ "Message" : "parent"',
        '"Message" |o--o| "Attachment" : "message"',
        '"Workspace" ||--o{ "WorkspaceMember" : "workspace"',
        '"Channel" ||--o{ "Message" : "channel"',
    ],
)
def test_relationships_include(schema: Schema, line: str):
    assert line in relationships(schema)


def test_implicit_many_to_many_is_drawn_once(schema: Schema):
    many = [line for line in relationships(schema) if "}o--o{" in line]
    assert many == ['"Message" }o--o{ "Task" : "tasks"']


def test_back_relation_lists_draw_nothing(schema: Schema):
    labels = {line.rsplit(" : ", 1)[1] for line in relationships(schema)}
    for back in ("sessions", "messages", "memberships", "members", "channels", "replies"):
        assert f'"{back}"' not in labels


def test_relationships_are_in_model_then_field_order(schema: Schema):
    assert relationships(schema) == [
        '"User" ||--o{ "Session" : "user"',
        '"Workspace" ||--o{ "WorkspaceMember" : "workspace"',
        '"User" ||--o{ "WorkspaceMember" : "user"',
        '"Workspace" ||--o{ "Channel" : "workspace"',
        '"Channel" ||--o{ "Message" : "channel"',
        '"User" ||--o{ "Message" : "author"',
        '"Message" |o--o{ "Message" : "parent"',
        '"Message" }o--o{ "Task" : "tasks"',
        '"Message" |o--o| "Attachment" : "message"',
    ]


def test_an_unnamed_relation_with_two_candidate_back_fields_is_one_to_many():
    s = parse(
        "model A {\n  id Int @id\n  bs B[]\n  cs B[]\n}\n"
        "model B {\n  id Int @id\n  aId Int\n  a A @relation(fields: [aId], references: [id])\n}\n"
    )
    assert relationships(s) == ['"A" ||--o{ "B" : "a"']


# --- the diagram --------------------------------------------------------------------------------


def test_diagram_quotes_keyword_entities_and_suffixes_key_names(diagram: str):
    assert '    "end" {' in diagram
    task = diagram[diagram.index('"Task" {') :]
    task = task[: task.index("    }")]
    assert "        Int pk_\n" in task


def test_diagram_has_no_optional_marks_aliases_or_docs(diagram: str):
    for line in diagram.splitlines():
        assert "?" not in line, line
        assert re.search(r'"\s*\[', line) is None, line
        assert "///" not in line, line
    assert "A person who can sign in" not in diagram
    assert "%%" not in diagram


def test_diagram_simplifies_unsupported(diagram: str):
    assert "        Unsupported embedding\n" in diagram
    assert "vector" not in diagram


@pytest.mark.parametrize(
    ("model", "attribute"),
    [
        ("User", "String id PK"),
        ("Session", "String userId FK"),
        ("User", "String email UK"),
        ("WorkspaceMember", "String workspaceId PK, FK"),
        ("Attachment", "String messageId FK, UK"),
        ("Channel", "ChannelType type"),
    ],
)
def test_diagram_keys(diagram: str, model: str, attribute: str):
    block = diagram[diagram.index(f'"{model}" {{') :]
    block = block[: block.index("    }")]
    assert f"        {attribute}\n" in block


def test_diagram_shows_scalar_and_enum_fields_only(diagram: str):
    user = diagram[diagram.index('"User" {') :]
    user = user[: user.index("    }")]
    for relation in ("memberships", "messages", "sessions"):
        assert f" {relation}" not in user


def test_key_names_in_any_case_and_lists():
    s = parse("model K {\n  PK Int @id\n  Fk Int\n  uK String[]\n  ok Int\n}\n")
    d = er_diagram(s)
    assert "        Int PK_ PK\n" in d
    assert "        Int Fk_\n" in d
    assert "        String[] uK_\n" in d
    assert "        Int ok\n" in d


def test_type_names_like_key_markers_get_the_suffix_in_any_case():
    """Review WR-03: mermaid reads a pk/fk/uk type (any case) as a key marker."""
    s = parse(
        "enum Uk {\n  GB\n}\nenum pk {\n  A\n}\nenum FK {\n  B\n}\n"
        "model K {\n  id Int @id\n  country Uk\n  many pk[]\n  maybe FK?\n  Pk Uk\n}\n"
    )
    d = er_diagram(s)
    assert "        Uk_ country\n" in d
    assert "        pk_[] many\n" in d
    assert "        FK_ maybe\n" in d
    assert "        Uk_ Pk_\n" in d
    # The tables keep the schema's own type names (only the diagram needs the suffix).
    page = render(s, source=SOURCE)
    assert "Uk_" not in page.split("```mermaid", 1)[0]
    assert "Uk_" not in page.rsplit("```", 1)[1]


def test_the_sample_diagram_suffixes_an_enum_named_uk(diagram: str):
    workspace = diagram[diagram.index('"Workspace" {') :]
    workspace = workspace[: workspace.index("    }")]
    assert "        Uk_ country\n" in workspace


def test_an_entity_without_scalar_fields_is_a_bare_name():
    s = parse("model A {\n  bs B[]\n}\nmodel B {\n  id Int @id\n}\n")
    d = er_diagram(s)
    assert '    "A"\n' in d
    assert '"A" {' not in d


# --- Markdown escaping and links ----------------------------------------------------------------


def test_doc_comments_are_escaped_in_cells_and_paragraphs():
    s = parse(
        "/// # Models <b>x</b>\nmodel A {\n  /// a | b <script>\n  id Int @id\n"
        "  /// line one\n  /// line two\n  name String\n}\n"
    )
    page = render(s, source=SOURCE)
    assert "| a \\| b &lt;script&gt; |" in page
    assert "| line one line two |" in page
    assert "\n\\# Models &lt;b&gt;x&lt;/b&gt;\n" in page
    assert "<script>" not in page
    # The doc never became a heading: the page's headings are the generator's own.
    texts = [h.text for h in doc_outline.outline(page)]
    assert texts == [page_title(SOURCE.repo), "Diagram", "Models", "A"]


@pytest.mark.parametrize(
    ("doc", "paragraph"),
    [
        ("1. Primary account", "1\\. Primary account"),
        ("2) Second", "2\\) Second"),
        ("10. Tenth", "10\\. Tenth"),
        ("2026 was the year", "2026 was the year"),
        ("3.5 kg", "3.5 kg"),
        ("7.", "7\\."),
        ("v1. not a list", "v1. not a list"),
    ],
)
def test_a_leading_number_never_starts_an_ordered_list(doc: str, paragraph: str):
    """Review IN-04: `/// 1. Primary account` is a paragraph, not an `<ol>`."""
    assert md_paragraph(doc) == paragraph
    page = render(parse(f"/// {doc}\nmodel A {{\n  id Int @id\n}}\n"), source=SOURCE)
    assert f"\n{paragraph}\n" in page


def test_a_default_holding_backticks_gets_a_longer_fence():
    s = parse('model A {\n  id Int @id\n  t String @default("a``b")\n  u String @default("`")\n}\n')
    page = render(s, source=SOURCE)
    assert '| ```@default("a``b")``` |' in page
    assert '| ``@default("`")`` |' in page


def test_code_span_pads_text_at_a_backtick_edge():
    assert schema_doc.code_span("`x`") == "`` `x` ``"
    assert schema_doc.code_span("a\nb") == "`a b`"
    assert schema_doc.code_span("") == ""


def test_a_pipe_in_an_attribute_is_escaped_in_its_cell():
    s = parse('model A {\n  id Int @id\n  t String @default("a|b")\n}\n')
    assert '| `@default("a\\|b")` |' in render(s, source=SOURCE)


def test_type_cells_link_their_heading(page: str):
    message = _section(page, "### Message")
    assert "| parent | [`Message`](#message) | yes |" in message
    assert "| replies | [`Message[]`](#message) | — |" in message
    assert "| tasks | [`Task[]`](#task) | — |" in message
    channel = _section(page, "### Channel")
    assert "| type | [`ChannelType`](#channeltype) | no |" in channel


def test_the_unsupported_type_cell_shows_the_whole_text(page: str):
    message = _section(page, "### Message")
    assert '| embedding | `Unsupported("vector(1536)")` | yes |' in message


def test_a_model_named_like_a_section_links_the_suffixed_anchor():
    s = parse("model Models {\n  id Int @id\n}\nmodel B {\n  id Int @id\n  m Models\n}\n")
    page = render(s, source=SOURCE)
    assert "| m | [`Models`](#models-1) | no |" in page


def test_every_link_target_is_a_heading_anchor(page: str):
    anchors = {h.anchor for h in doc_outline.outline(page)}
    targets = set(re.findall(r"\]\(#([^)]+)\)", page))
    assert targets
    assert targets <= anchors


# --- the goldens, determinism, the header ---------------------------------------------------------


def test_render_equals_the_golden_page(page: str):
    _check_golden(GOLDEN_PAGE, page)


def test_the_entities_diagram_equals_its_golden(schema: Schema):
    _check_golden(GOLDEN_ENTITIES, er_diagram(schema, with_attributes=False))


def test_render_is_deterministic(schema: Schema, page: str):
    assert render(parse(SAMPLE.read_text(encoding="utf-8")), source=SOURCE) == page
    assert render(schema, source=SOURCE) == page


def test_the_page_shape(page: str):
    lines = page.splitlines()
    assert lines[0] == "# Database schema (planktonic)"
    base = "https://github.com/ulbi-project-group-12/planktonic"
    assert lines[2] == (
        f"Generated from [`apps/api/prisma/schema.prisma`]({base}/blob/{SHA}/apps/api/prisma/"
        f"schema.prisma) at commit [`0123456`]({base}/commit/{SHA}), 2026-11-20 14:03 UTC."
    )
    assert lines[4] == "Database: postgresql · 9 models · 3 enums"
    headings = [line for line in lines if line.startswith("## ")]
    assert headings == ["## Diagram", "## Models", "## Enums"]
    assert page.count("```mermaid\nerDiagram\n") == 1
    assert "## Views" not in page
    assert "## Composite types" not in page
    user = _section(page, "### User")
    assert "\nTable: `users`\n" in user
    assert "| Field | Type | Null | Attributes | Description |" in user
    assert "\nPrimary key: `@@id([workspaceId, userId])`\n" in _section(page, "### WorkspaceMember")
    message = _section(page, "### Message")
    assert "\nIndexes: `@@index([channelId, seq(sort: Desc)])`\n" in message
    assert "\nUnique: `@@unique([authorId, clientMsgId])`\n" in message
    role = _section(page, "### WorkspaceRole")
    assert "| Value | Mapped to | Description |" in role
    assert "| MEMBER | `member` |  |" in role
    assert "| ADMIN |  | Can manage members. |" in role
    assert page.endswith("\n") and not page.endswith("\n\n")


def test_views_and_composite_types_get_their_sections():
    s = parse(
        'model A {\n  id Int @id\n  addr Address\n}\nview V {\n  id Int @unique\n  @@map("v_a")\n}\n'
        "type Address {\n  city String\n}\n"
    )
    page = render(s, source=SOURCE)
    headings = [line for line in page.splitlines() if line.startswith("## ")]
    assert headings == ["## Diagram", "## Models", "## Views", "## Composite types"]
    assert "\nView: `v_a`\n" in page
    assert "| addr | [`Address`](#address) | no |" in page
    assert "Database: postgresql" not in page  # no datasource in this text
    assert "Database: unknown · 1 model · 0 enums · 1 view · 1 composite type" in page
    assert '    "V" {' in page
    assert '"Address"' not in er_diagram(s)


@pytest.mark.parametrize(
    "source",
    [
        SourceInfo("ulbi-project-group-12/planktonic", "apps/x.prisma", "zzz", None),
        SourceInfo("a/b/c", "apps/x.prisma", SHA, None),
        SourceInfo("evil.com/../x", "apps/x.prisma", SHA, None),
        SourceInfo("ulbi-project-group-12/planktonic", "apps/x.prisma", SHA + "z", None),
    ],
)
def test_bad_repo_or_sha_renders_plain_text(source: SourceInfo):
    header = render(parse(""), source=source).split("\n\n")[1]
    assert "](" not in header
    assert "https://" not in header
    assert "`apps/x.prisma`" in header
    assert f"`{source.commit_sha[:7]}`" in header


def test_link_path_segments_are_url_quoted():
    source = SourceInfo("o/r", "a dir/(x)/s.prisma", SHA, None)
    header = render(parse(""), source=source).split("\n\n")[1]
    assert f"https://github.com/o/r/blob/{SHA}/a%20dir/%28x%29/s.prisma)" in header


def test_a_schema_folder_links_to_the_tree():
    """Prisma's multi-file schema: the source line links the folder (`tree/`), not a blob."""
    source = SourceInfo("o/r", "apps/api/prisma/schema", SHA, None, folder=True)
    header = render(parse(""), source=source).split("\n\n")[1]
    assert f"https://github.com/o/r/tree/{SHA}/apps/api/prisma/schema)" in header
    assert "/blob/" not in header


def test_page_title():
    assert page_title("ulbi-project-group-12/planktonic") == "Database schema (planktonic)"
    assert page_title(None) == "Database schema (local file)"


def test_a_naive_commit_time_is_taken_as_utc():
    source = SourceInfo("o/r", "s.prisma", SHA, datetime(2026, 1, 2, 3, 4))
    assert ", 2026-01-02 03:04 UTC." in render(parse(""), source=source)


# --- the empty state and the size fallback --------------------------------------------------------


def test_the_empty_schema_says_no_models_yet():
    page = render(parse(EMPTY.read_text(encoding="utf-8")), source=SOURCE)
    assert page.startswith("# Database schema (planktonic)\n")
    assert "No models yet in `apps/api/prisma/schema.prisma` at `0123456`." in page
    assert "## Diagram" not in page
    assert "```mermaid" not in page
    assert "Database: postgresql · 0 models · 0 enums" in page


def _many_models(count: int, fields: int, name_width: int = 4) -> Schema:
    parts = []
    for i in range(count):
        body = "".join(f"  f{j:02d} String\n" for j in range(fields))
        parts.append(f"model M{i:0{name_width}d} {{\n  id Int @id\n{body}}}\n")
    return parse("".join(parts))


def _fenced(page: str) -> list[str]:
    return re.findall(r"```mermaid\n(.*?)```", page, flags=re.S)


def test_a_large_schema_gets_an_entities_only_diagram():
    s = _many_models(400, 30)
    assert len(er_diagram(s)) > schema_doc.DIAGRAM_SOFT_MAX
    page = render(s, source=SOURCE)
    diagrams = _fenced(page)
    assert len(diagrams) == 1
    assert diagrams[0] == er_diagram(s, with_attributes=False)
    assert " {" not in diagrams[0]
    assert "entities and relationships only" in _section(page, "## Diagram")
    assert len(diagrams[0]) <= schema_doc.DIAGRAM_MAX
    assert "### M0399" in page  # the tables keep every model


def test_a_huge_schema_leaves_the_diagram_out_and_points_at_the_tables():
    s = _many_models(3_000, 0, name_width=24)
    assert len(er_diagram(s, with_attributes=False)) > schema_doc.DIAGRAM_MAX
    page = render(s, source=SOURCE)
    assert _fenced(page) == []
    note = _section(page, "## Diagram")
    assert "left out" in note
    assert "tables below" in note


@pytest.mark.parametrize("count", [1, 50, 400, 1_500])
def test_every_emitted_diagram_fits_the_cap(count: int):
    for diagram in _fenced(render(_many_models(count, 30), source=SOURCE)):
        assert len(diagram) <= schema_doc.DIAGRAM_MAX
