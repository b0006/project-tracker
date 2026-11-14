"""The pure Prisma subset parser (`core/prisma_schema.py`, Phase 11: D-05, D-18): the grammar cases
of the fixture, doc comments, comments next to strings, and the never-crash, linear-time guarantee
(T-11-07)."""

from __future__ import annotations

import random
import time
from pathlib import Path

import pytest

from src.core import prisma_schema
from src.core.prisma_schema import Field, Model, Schema, parse, relation_args

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "prisma" / "planktonic_sample.prisma"
TEXT = FIXTURE.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def schema() -> Schema:
    return parse(TEXT)


def _model(schema: Schema, name: str) -> Model:
    model = schema.model(name)
    assert model is not None, name
    return model


def _field(schema: Schema, model: str, name: str) -> Field:
    field = _model(schema, model).field(name)
    assert field is not None, f"{model}.{name}"
    return field


# --- the fixture --------------------------------------------------------------------------------


def test_fixture_models_enums_and_provider_in_file_order(schema: Schema):
    assert [m.name for m in schema.models] == [
        "User",
        "Session",
        "Workspace",
        "WorkspaceMember",
        "Channel",
        "Message",
        "Attachment",
        "Task",
        "end",
    ]
    assert {m.kind for m in schema.models} == {"model"}
    assert [e.name for e in schema.enums] == ["Uk", "WorkspaceRole", "ChannelType"]
    assert schema.provider == "postgresql"
    assert schema.skipped == 0  # the generator block is read, not skipped


def test_user_email_is_unique(schema: Schema):
    email = _field(schema, "User", "email")
    assert (email.type, email.optional, email.list) == ("String", False, False)
    assert [a.name for a in email.attributes] == ["unique"]


def test_user_telegram_chat_is_an_optional_unique_bigint_with_a_map(schema: Schema):
    f = _field(schema, "User", "telegramChat")
    assert (f.type, f.optional, f.list, f.unsupported) == ("BigInt", True, False, False)
    assert [a.name for a in f.attributes] == ["unique", "map"]
    mapped = f.attribute("map")
    assert mapped is not None
    assert mapped.args == ('"telegram_chat_id"',)
    assert mapped.raw == '@map("telegram_chat_id")'
    assert prisma_schema.string_arg(mapped.args) == "telegram_chat_id"


def test_user_memberships_is_a_list_of_workspace_members(schema: Schema):
    f = _field(schema, "User", "memberships")
    assert (f.type, f.list, f.optional) == ("WorkspaceMember", True, False)


def test_user_id_keeps_nested_parentheses_and_the_db_attribute(schema: Schema):
    f = _field(schema, "User", "id")
    assert [a.raw for a in f.attributes] == [
        "@id",
        '@default(dbgenerated("uuidv7()"))',
        "@db.Uuid",
    ]
    assert [a.name for a in f.attributes] == ["id", "default", "db.Uuid"]
    default = f.attribute("default")
    assert default is not None and default.args == ('dbgenerated("uuidv7()")',)


def test_message_embedding_is_unsupported_and_optional(schema: Schema):
    f = _field(schema, "Message", "embedding")
    assert f.unsupported is True
    assert f.optional is True
    assert f.list is False
    assert f.type == 'Unsupported("vector(1536)")'


def test_message_body_keeps_its_empty_default_and_loses_the_comment(schema: Schema):
    f = _field(schema, "Message", "body")
    assert [a.raw for a in f.attributes] == ['@default("")']
    assert all("may contain" not in a.raw for a in f.attributes)
    assert f.doc is None


def test_session_user_relation_args(schema: Schema):
    args = relation_args(_field(schema, "Session", "user"))
    assert args == prisma_schema.RelationArgs(None, ("userId",), ("id",))


def test_named_relations(schema: Schema):
    author = relation_args(_field(schema, "Message", "author"))
    assert author is not None and author.name == "author"
    assert author.fields == ("authorId",)
    parent = relation_args(_field(schema, "Message", "parent"))
    replies = relation_args(_field(schema, "Message", "replies"))
    assert parent == prisma_schema.RelationArgs("thread", ("parentId",), ("id",))
    assert replies == prisma_schema.RelationArgs("thread", (), ())
    assert relation_args(_field(schema, "Message", "body")) is None


def test_relation_name_given_as_a_keyword():
    s = parse(
        'model A {\n  id Int @id\n  b B @relation(name: "ab", fields: [bId], references: [id])\n'
        "  bId Int\n}\n"
    )
    assert relation_args(_field(s, "A", "b")) == prisma_schema.RelationArgs("ab", ("bId",), ("id",))


def test_workspace_member_composite_id(schema: Schema):
    blocks = _model(schema, "WorkspaceMember").block_attributes
    assert [(b.name, b.raw) for b in blocks] == [("id", "@@id([workspaceId, userId])")]
    assert prisma_schema.field_list(blocks[0].args) == ("workspaceId", "userId")


def test_multi_line_index_raw_text_is_whole(schema: Schema):
    blocks = _model(schema, "Message").block_attributes
    assert [b.raw for b in blocks] == [
        "@@unique([authorId, clientMsgId])",
        "@@index([channelId, seq(sort: Desc)])",
    ]
    assert prisma_schema.field_list(blocks[1].args) == ("channelId", "seq")


def test_enum_maps(schema: Schema):
    role = schema.enum("WorkspaceRole")
    assert role is not None
    assert role.mapped == "workspace_role"
    assert [(v.name, v.mapped) for v in role.values] == [
        ("OWNER", None),
        ("ADMIN", None),
        ("MEMBER", "member"),
    ]


def test_the_model_named_end_exists(schema: Schema):
    end = _model(schema, "end")
    assert [(f.name, f.type) for f in end.fields] == [("id", "Int")]


def test_user_table_map(schema: Schema):
    assert _model(schema, "User").mapped == "users"
    assert _model(schema, "Session").mapped is None


def test_views_and_composite_types_have_their_kind():
    s = parse("view V {\n  id Int @unique\n}\ntype Address {\n  city String\n}\n")
    assert [(m.name, m.kind) for m in s.models] == [("V", "view"), ("Address", "type")]


# --- doc comments -------------------------------------------------------------------------------


def test_doc_comments_attach_to_the_next_declaration(schema: Schema):
    assert _model(schema, "User").doc == "A person who can sign in."
    assert _model(schema, "Message").doc == "One chat message. `seq` only on root messages."
    assert _model(schema, "Session").doc is None
    role = schema.enum("WorkspaceRole")
    assert role is not None
    assert [v.doc for v in role.values] == [None, "Can manage members.", None]


def test_consecutive_doc_lines_join_and_attach_to_fields():
    s = parse(
        "/// First line.\n/// Second line.\nmodel A {\n  /// The key.\n  id Int @id\n"
        "  name String // not a doc\n}\n"
    )
    a = _model(s, "A")
    assert a.doc == "First line.\nSecond line."
    assert _field(s, "A", "id").doc == "The key."
    assert _field(s, "A", "name").doc is None


def test_a_trailing_triple_slash_comment_is_not_a_doc():
    s = parse("model A {\n  id Int @id /// trailing\n  b Int\n}\n")
    assert _field(s, "A", "id").doc is None
    assert _field(s, "A", "b").doc is None


# --- comments and strings -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "raw"),
    [
        ('url String @default("http://x.io/a")', '@default("http://x.io/a")'),
        ('t String @default("a // b")', '@default("a // b")'),
        ('t String @default("a // b") // gone', '@default("a // b")'),
        ('t String @default("q\\"//x") // gone', '@default("q\\"//x")'),
        ('t String @default("{}") // gone }', '@default("{}")'),
    ],
)
def test_comments_outside_strings_only(line: str, raw: str):
    s = parse(f"model A {{\n  {line}\n}}\nmodel B {{\n  id Int @id\n}}\n")
    assert [m.name for m in s.models] == ["A", "B"]
    f = s.models[0].fields[0]
    assert [a.raw for a in f.attributes] == [raw]
    assert s.skipped == 0


def test_the_fixture_defaults_with_slashes_survive(schema: Schema):
    assert [a.raw for a in _field(schema, "User", "homepage").attributes] == [
        '@default("http://x.io/a")'
    ]
    assert [a.raw for a in _field(schema, "Channel", "topic").attributes] == ['@default("a // b")']
    assert [a.raw for a in _field(schema, "User", "tz").attributes] == ['@default("Europe/Moscow")']


def test_one_line_block_and_crlf():
    s = parse("model A { id Int @id }\r\nenum E { X Y }\r\n")
    assert [(f.name, f.type) for f in _model(s, "A").fields] == [("id", "Int")]
    e = s.enum("E")
    assert e is not None and [v.name for v in e.values] == ["X"]  # one value per line


# --- robustness ---------------------------------------------------------------------------------


def _hostile_inputs() -> list[tuple[str, str]]:
    rng = random.Random(1102)
    cases = [
        ("empty", ""),
        ("stray-close", "}"),
        ("model-without-name", "model {"),
        ("unclosed-model", "model A {"),
        ("unclosed-attribute", "model A { id Int @id("),
        ("unterminated-string", 'model A {\n  t String @default("abc\n  id Int @id\n}\n'),
        ("parens-10000", "(" * 10_000),
        ("parens-in-model", "model A {\n  x Int @default(" + "(" * 10_000 + "\n}\n"),
        ("nul-and-c1", "model A {\n  id\x00 Int @id\x85\x9b\n}\x00\n" + "\x01\x02\x7f\x90"),
        ("only-docs", "/// a\n/// b\n"),
        ("escape-at-end", 'model A { t String @default("\\'),
        ("braces", "{{{{}}}}}}}{{{"),
        ("deep-nesting", "model A {" + "{" * 5_000),
    ]
    for k in range(20):
        raw = bytes(rng.randrange(256) for _ in range(2_000))
        cases.append((f"random-{k}", raw.decode("utf-8", errors="replace")))
    for k in range(5):
        chars = 'model enum {}()[]@"/\\\n ?A1_=,:'
        cases.append((f"grammar-soup-{k}", "".join(rng.choice(chars) for _ in range(3_000))))
    return cases


@pytest.mark.parametrize(
    ("label", "text"), _hostile_inputs(), ids=lambda v: v if len(v) < 30 else ""
)
def test_parse_never_raises(label: str, text: str):
    result = parse(text)
    assert isinstance(result, Schema), label


def test_parse_survives_the_fixture_cut_anywhere():
    for i in range(0, len(TEXT), 97):
        assert isinstance(parse(TEXT[:i]), Schema)
        assert isinstance(parse(TEXT[i:]), Schema)


def test_an_unclosed_model_keeps_its_fields_and_the_next_block():
    s = parse("model A {\n  id Int @id\nmodel B {\n  id Int @id\n}\n")
    assert [m.name for m in s.models] == ["A", "B"]
    assert [f.name for f in _model(s, "A").fields] == ["id"]


def _timed(text: str) -> float:
    start = time.perf_counter()
    parse(text)
    return time.perf_counter() - start


def test_a_512_kb_model_with_20000_fields_parses_in_under_2_s():
    body = "".join(f'  f{i:05d} String @map("m")\n' for i in range(20_000))
    text = "model Big {\n" + body + "}\n"
    assert 500 * 1024 < len(text.encode()) <= prisma_schema.MAX_SCHEMA_BYTES
    assert _timed(text) < 2.0
    assert len(_model(parse(text), "Big").fields) == 20_000


def test_a_512_kb_line_of_open_indexes_parses_in_under_2_s():
    unit = "@@index(["
    line = unit * (prisma_schema.MAX_SCHEMA_BYTES // len(unit) - 2)
    text = "model A {\n" + line + "\n}\n"
    assert len(text.encode()) <= prisma_schema.MAX_SCHEMA_BYTES
    assert _timed(text) < 2.0
    result = parse(text)
    assert [m.name for m in result.models] == ["A"]


def test_a_512_kb_string_and_comment_mix_parses_in_under_2_s():
    unit = 'x String @default("a // b \\" {") // } {\n'
    text = "model A {\n" + unit * (prisma_schema.MAX_SCHEMA_BYTES // len(unit) - 1) + "}\n"
    assert _timed(text) < 2.0


# --- unknown text -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "junk",
    ["foo bar {}", "datasource", "foo bar {\n  nested { x }\n}", "}", "plugin x { a = 1 }"],
)
def test_unknown_top_level_text_is_counted_and_does_not_hide_the_next_model(junk: str):
    s = parse(f"{junk}\nmodel A {{\n  id Int @id\n}}\n")
    assert s.skipped >= 1
    assert [m.name for m in s.models] == ["A"]
    assert [f.name for f in _model(s, "A").fields] == ["id"]


def test_unknown_lines_inside_a_model_are_counted():
    s = parse("model A {\n  id Int @id\n  ??? what\n  name\n}\n")
    assert [f.name for f in _model(s, "A").fields] == ["id"]
    assert s.skipped == 2
