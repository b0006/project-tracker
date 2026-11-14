"""The Prisma schema subset parser (Phase 11, D-05, D-18). Pure: the standard library only, no app
imports, no database, no settings, no clock, no network.

It reads the part of the Prisma schema language the generated Docs page shows (`schema_doc`):
`model`, `view` and `type` blocks with their field lines (name, type, `?`, `[]`,
`Unsupported("…")`) and attributes (`@id`, `@unique`, `@default(…)`, `@map(…)`,
`@relation(…)`, `@db.*` and any other, kept as raw text), block attributes (`@@id`, `@@unique`,
`@@index`, `@@map` and any other, multi-line ones joined), `enum` blocks with `@map` and `@@map`,
the datasource's `provider`, `//` comments (dropped) and `///` doc comments (kept for the next
model, enum, field or enum value; consecutive lines joined with a newline).

Rules:
- `parse` never raises for any `str`: unknown top-level text and blocks (a `generator` is read and
  ignored) are skipped and counted in `Schema.skipped`, an unclosed block ends at the end of the
  text, a stray `}` is skipped, and a block header met inside an unclosed block starts the new block;
- it runs in linear time: one scan over the text that tracks string literals (with backslash
  escapes; a string never spans lines) so that `//`, braces, brackets and parentheses count only
  outside strings, then simple passes over the lines. Every regex is anchored and has no nested or
  overlapping quantifiers; balanced argument lists are scanned by hand;
- callers cap the input at `MAX_SCHEMA_BYTES` before decoding (T-11-07).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

MAX_SCHEMA_BYTES = 512 * 1024

ModelKind = Literal["model", "view", "type"]

_HEADER = re.compile(r"(model|view|type|enum|generator|datasource)\s+([A-Za-z_][A-Za-z0-9_]*)")
_PROVIDER = re.compile(r'provider\s*=\s*"([^"\\\n]*)"')
# The next character that matters outside a string, and inside one.
_OUTSIDE = re.compile(r'[\n"/{}]')
_INSIDE = re.compile(r'[\n"\\]')

# Lexer token kinds.
_CODE, _DOC, _NL, _OPEN, _CLOSE = range(5)


@dataclass(frozen=True)
class Attribute:
    """A field attribute such as `@default(now())`: `name` without the `@` (`default`,
    `db.Uuid`), `args` the top-level comma-separated arguments as raw text (empty without
    parentheses), `raw` the whole attribute as written."""

    name: str
    args: tuple[str, ...]
    raw: str


@dataclass(frozen=True)
class BlockAttribute:
    """A block attribute such as `@@index([a, b])`: `name` without the `@@`."""

    name: str
    args: tuple[str, ...]
    raw: str


@dataclass(frozen=True)
class Field:
    name: str
    type: str  # `String`, `Message`, or the whole `Unsupported("…")` text
    optional: bool
    list: bool
    unsupported: bool
    attributes: tuple[Attribute, ...]
    doc: str | None

    def attribute(self, name: str) -> Attribute | None:
        return next((a for a in self.attributes if a.name == name), None)


@dataclass(frozen=True)
class Model:
    name: str
    kind: ModelKind
    fields: tuple[Field, ...]
    block_attributes: tuple[BlockAttribute, ...]
    doc: str | None

    def field(self, name: str) -> Field | None:
        return next((f for f in self.fields if f.name == name), None)

    @property
    def mapped(self) -> str | None:
        """The `@@map("…")` name, if any."""
        for attr in self.block_attributes:
            if attr.name == "map":
                return string_arg(attr.args)
        return None


@dataclass(frozen=True)
class EnumValue:
    name: str
    mapped: str | None
    doc: str | None


@dataclass(frozen=True)
class Enum:
    name: str
    values: tuple[EnumValue, ...]
    mapped: str | None
    doc: str | None


@dataclass(frozen=True)
class RelationArgs:
    name: str | None
    fields: tuple[str, ...]
    references: tuple[str, ...]


@dataclass(frozen=True)
class Schema:
    models: tuple[Model, ...]  # models, views and composite types in file order (`Model.kind`)
    enums: tuple[Enum, ...]
    provider: str | None
    skipped: int

    def model(self, name: str) -> Model | None:
        return next((m for m in self.models if m.name == name), None)

    def enum(self, name: str) -> Enum | None:
        return next((e for e in self.enums if e.name == name), None)


# --- small scanners -----------------------------------------------------------------------------


def _ident_end(text: str, i: int) -> int:
    """The end of the identifier `[A-Za-z_][A-Za-z0-9_]*` at `i`, or `i` when there is none."""
    n = len(text)
    if i >= n or not (text[i] == "_" or ("A" <= text[i] <= "Z") or ("a" <= text[i] <= "z")):
        return i
    j = i + 1
    while j < n and (text[j] == "_" or (text[j].isascii() and text[j].isalnum())):
        j += 1
    return j


def _skip_ws(text: str, i: int) -> int:
    n = len(text)
    while i < n and text[i] in " \t":
        i += 1
    return i


def _string_end(text: str, i: int) -> int:
    """`text[i]` is `"`: the index after the closing quote, or the end of the text."""
    n = len(text)
    j = i + 1
    while j < n:
        c = text[j]
        if c == "\\":
            j += 2
            continue
        if c == '"':
            return j + 1
        j += 1
    return n


def _balanced(text: str, i: int) -> tuple[int, bool]:
    """`text[i]` is `(`: the index after its matching `)` (strings skipped) and True, or the end
    of the text and False when it never closes."""
    n = len(text)
    depth = 0
    j = i
    while j < n:
        c = text[j]
        if c == '"':
            j = _string_end(text, j)
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return j + 1, True
        j += 1
    return n, False


def _paren_delta(text: str) -> int:
    """Opened minus closed parentheses and brackets outside strings."""
    n = len(text)
    depth = 0
    j = 0
    while j < n:
        c = text[j]
        if c == '"':
            j = _string_end(text, j)
            continue
        if c in "([":
            depth += 1
        elif c in ")]":
            depth -= 1
        j += 1
    return depth


def _split_args(inner: str) -> tuple[str, ...]:
    """Split at commas outside strings, parentheses and brackets; blank parts dropped."""
    parts: list[str] = []
    n = len(inner)
    depth = 0
    start = 0
    j = 0
    while j < n:
        c = inner[j]
        if c == '"':
            j = _string_end(inner, j)
            continue
        if c in "([":
            depth += 1
        elif c in ")]":
            depth -= 1
        elif c == "," and depth <= 0:
            parts.append(inner[start:j])
            start = j + 1
        j += 1
    parts.append(inner[start:])
    return tuple(p.strip() for p in parts if p.strip())


def unquote(text: str) -> str | None:
    """The value of a Prisma string literal (`"a\\"b"` → `a"b`), or None when `text` is not one."""
    s = text.strip()
    if len(s) < 2 or s[0] != '"' or _string_end(s, 0) != len(s) or s[-1] != '"':
        return None
    out: list[str] = []
    j = 1
    end = len(s) - 1
    while j < end:
        c = s[j]
        if c == "\\" and j + 1 < end:
            out.append(s[j + 1])
            j += 2
            continue
        out.append(c)
        j += 1
    return "".join(out)


def string_arg(args: tuple[str, ...]) -> str | None:
    """The string of `@map("x")`, `@@map(name: "x")` and the like: the first positional string
    argument, or the `name:` one."""
    for arg in args:
        value = unquote(arg)
        if value is not None:
            return value
        key, sep, rest = arg.partition(":")
        if sep and key.strip() == "name":
            return unquote(rest)
    return None


def _ident_list(text: str) -> tuple[str, ...]:
    """`[a, b(sort: Desc)]` → ("a", "b"): the leading identifier of each item."""
    s = text.strip()
    if not s.startswith("["):
        return ()
    inner = s[1:-1] if s.endswith("]") else s[1:]
    names: list[str] = []
    for item in _split_args(inner):
        end = _ident_end(item, 0)
        if end:
            names.append(item[:end])
    return tuple(names)


def field_list(args: tuple[str, ...]) -> tuple[str, ...]:
    """The field names of `@@id([a, b])`, `@@unique(fields: [a])` or `@@index([a, b(sort: Desc)])`."""
    for arg in args:
        if arg.startswith("["):
            return _ident_list(arg)
        key, sep, rest = arg.partition(":")
        if sep and key.strip() == "fields":
            return _ident_list(rest)
    return ()


def relation_args(field: Field) -> RelationArgs | None:
    """The `@relation(…)` of a field: its name (the first positional string or `name:`), its
    `fields:` and its `references:`; None when the field has no `@relation`."""
    attr = field.attribute("relation")
    if attr is None:
        return None
    name: str | None = None
    fields: tuple[str, ...] = ()
    references: tuple[str, ...] = ()
    for arg in attr.args:
        value = unquote(arg)
        if value is not None:
            if name is None:
                name = value
            continue
        key, sep, rest = arg.partition(":")
        key = key.strip()
        if not sep:
            continue
        if key == "name":
            name = unquote(rest)
        elif key == "fields":
            fields = _ident_list(rest)
        elif key == "references":
            references = _ident_list(rest)
    return RelationArgs(name, fields, references)


def _attributes(text: str, *, block: bool) -> list[tuple[str, tuple[str, ...], str]]:
    """Every `@name(args)` (or `@@name(args)` when `block`) in `text`, as (name, args, raw). Text
    that is not an attribute is passed over."""
    out: list[tuple[str, tuple[str, ...], str]] = []
    n = len(text)
    i = 0
    marker = "@@" if block else "@"
    while i < n:
        at = text.find(marker, i)
        if at < 0:
            break
        j = at + len(marker)
        if not block and j < n and text[j] == "@":
            j += 1  # a stray `@@` on a field line: kept as an attribute all the same
        end = _ident_end(text, j)
        if end == j:
            i = j
            continue
        while end < n and text[end] == ".":
            nxt = _ident_end(text, end + 1)
            if nxt == end + 1:
                break
            end = nxt
        name = text[j:end]
        args: tuple[str, ...] = ()
        stop = end
        if end < n and text[end] == "(":
            stop, closed = _balanced(text, end)
            args = _split_args(text[end + 1 : stop - 1 if closed else stop])
        out.append((name, args, text[at:stop].strip()))
        i = stop
    return out


# --- the lexer ----------------------------------------------------------------------------------


def _lex(text: str) -> list[tuple[int, str]]:
    """Tokens: code fragments (no braces, comments removed), doc comment lines, line ends and
    braces, all outside strings. A `///` comment is a doc line only when it starts its line."""
    toks: list[tuple[int, str]] = []
    n = len(text)
    i = 0
    buf: list[str] = []
    line_has_code = False
    while i < n:
        m = _OUTSIDE.search(text, i)
        stop = m.start() if m else n
        if stop > i:
            chunk = text[i:stop]
            buf.append(chunk)
            if not line_has_code and chunk.strip():
                line_has_code = True
        if m is None:
            break
        c = text[stop]
        if c == "\n":
            if buf:
                toks.append((_CODE, "".join(buf)))
                buf = []
            toks.append((_NL, ""))
            line_has_code = False
            i = stop + 1
        elif c == '"':
            j = stop + 1
            while True:
                hit = _INSIDE.search(text, j)
                if hit is None:
                    j = n
                    break
                at = hit.start()
                if text[at] == "\\":
                    # An escape skips the next character, but a string never spans lines.
                    j = at + 2 if at + 1 < n and text[at + 1] != "\n" else at + 1
                    continue
                j = at if text[at] == "\n" else at + 1
                break
            buf.append(text[stop:j])
            line_has_code = True
            i = j
        elif c == "/":
            if text.startswith("//", stop):
                end = text.find("\n", stop)
                if end < 0:
                    end = n
                if not line_has_code and text.startswith("///", stop):
                    buf = []
                    toks.append((_DOC, text[stop + 3 : end].strip()))
                i = end
            else:
                buf.append("/")
                line_has_code = True
                i = stop + 1
        else:
            if buf:
                toks.append((_CODE, "".join(buf)))
                buf = []
            toks.append((_OPEN if c == "{" else _CLOSE, c))
            line_has_code = True
            i = stop + 1
    if buf:
        toks.append((_CODE, "".join(buf)))
    return toks


def _header(text: str) -> tuple[str, str] | None:
    m = _HEADER.fullmatch(text.strip())
    return (m.group(1), m.group(2)) if m else None


def _skip_nested(toks: list[tuple[int, str]], i: int) -> int:
    """`toks[i - 1]` opened a brace: the index after its matching close (or the end)."""
    depth = 1
    n = len(toks)
    while i < n:
        kind = toks[i][0]
        if kind == _OPEN:
            depth += 1
        elif kind == _CLOSE:
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return n


# --- the parser ---------------------------------------------------------------------------------


class _Parser:
    def __init__(self) -> None:
        self.models: list[Model] = []
        self.enums: list[Enum] = []
        self.provider: str | None = None
        self.skipped = 0

    def run(self, toks: list[tuple[int, str]]) -> None:
        cur: list[str] = []
        docs: list[str] = []
        i = 0
        n = len(toks)
        while i < n:
            kind, value = toks[i]
            if kind == _CODE:
                cur.append(value)
            elif kind == _DOC:
                docs.append(value)
            elif kind == _NL:
                if "".join(cur).strip():
                    self.skipped += 1
                    docs = []
                cur = []
            elif kind == _OPEN:
                head = _header("".join(cur))
                cur = []
                if head is None:
                    self.skipped += 1
                    docs = []
                    i = _skip_nested(toks, i + 1)
                    continue
                doc = "\n".join(docs) if docs else None
                docs = []
                i, carry = self._block(toks, i + 1, head[0], head[1], doc)
                if carry:
                    cur = [carry]
                continue
            else:  # a stray close brace
                self.skipped += 1
                cur = []
                docs = []
            i += 1
        if "".join(cur).strip():
            self.skipped += 1

    def _block(
        self, toks: list[tuple[int, str]], i: int, keyword: str, name: str, doc: str | None
    ) -> tuple[int, str]:
        """Collect the block's lines up to its closing brace; returns the next token index and the
        text to carry back to the top level (a block header met inside this block)."""
        lines: list[tuple[int, str]] = []
        cur: list[str] = []
        n = len(toks)
        carry = ""
        while i < n:
            kind, value = toks[i]
            if kind == _CODE:
                cur.append(value)
            elif kind == _DOC:
                lines.append((_DOC, value))
            elif kind == _NL:
                if cur:
                    lines.append((_CODE, "".join(cur)))
                    cur = []
            elif kind == _OPEN:
                text = "".join(cur)
                cur = []
                if _header(text) is not None:
                    carry = text  # the block never closed: the next one starts here
                    break
                self.skipped += 1
                i = _skip_nested(toks, i + 1)
                continue
            else:
                if cur:
                    lines.append((_CODE, "".join(cur)))
                    cur = []
                i += 1
                break
            i += 1
        else:
            if cur:
                lines.append((_CODE, "".join(cur)))
        if keyword in ("model", "view", "type"):
            self._model(keyword, name, doc, lines)
        elif keyword == "enum":
            self._enum(name, doc, lines)
        elif keyword == "datasource":
            for kind, text in lines:
                m = _PROVIDER.match(text.strip()) if kind == _CODE else None
                if m and self.provider is None:
                    self.provider = m.group(1)
        return i, carry

    @staticmethod
    def _statements(lines: list[tuple[int, str]]) -> list[tuple[str, str | None]]:
        """(statement, doc) pairs: code lines joined while parentheses or brackets are open."""
        out: list[tuple[str, str | None]] = []
        docs: list[str] = []
        parts: list[str] = []
        depth = 0
        for kind, text in lines:
            if kind == _DOC:
                docs.append(text)
                continue
            s = text.strip()
            if not s:
                continue
            parts.append(s)
            depth += _paren_delta(s)
            if depth > 0:
                continue
            out.append((_join(parts), "\n".join(docs) if docs else None))
            parts, docs, depth = [], [], 0
        if parts:
            out.append((_join(parts), "\n".join(docs) if docs else None))
        return out

    def _model(self, kind: str, name: str, doc: str | None, lines: list[tuple[int, str]]) -> None:
        fields: list[Field] = []
        block: list[BlockAttribute] = []
        for stmt, fdoc in self._statements(lines):
            if stmt.startswith("@@"):
                block.extend(BlockAttribute(*a) for a in _attributes(stmt, block=True))
                continue
            parsed = _field(stmt, fdoc)
            if parsed is None:
                self.skipped += 1
            else:
                fields.append(parsed)
        model_kind: ModelKind = "view" if kind == "view" else "type" if kind == "type" else "model"
        self.models.append(Model(name, model_kind, tuple(fields), tuple(block), doc))

    def _enum(self, name: str, doc: str | None, lines: list[tuple[int, str]]) -> None:
        values: list[EnumValue] = []
        mapped: str | None = None
        for stmt, vdoc in self._statements(lines):
            if stmt.startswith("@@"):
                for attr_name, args, _raw in _attributes(stmt, block=True):
                    if attr_name == "map" and mapped is None:
                        mapped = string_arg(args)
                continue
            end = _ident_end(stmt, 0)
            if end == 0:
                self.skipped += 1
                continue
            value_map = None
            for attr_name, args, _raw in _attributes(stmt[end:], block=False):
                if attr_name == "map" and value_map is None:
                    value_map = string_arg(args)
            values.append(EnumValue(stmt[:end], value_map, vdoc))
        self.enums.append(Enum(name, tuple(values), mapped, doc))


def _join(parts: list[str]) -> str:
    """Join the stripped lines of one statement: no space after an opening bracket or before a
    closing one, so `@@index([\\n a,\\n b\\n])` reads `@@index([a, b])`."""
    out = parts[0]
    for part in parts[1:]:
        if out.endswith(("(", "[")) or part.startswith((")", "]")):
            out += part
        else:
            out += " " + part
    return out


def _field(stmt: str, doc: str | None) -> Field | None:
    """One field line: `name Type[]? @attr …`; None when it is not one."""
    name_end = _ident_end(stmt, 0)
    if name_end == 0:
        return None
    j = _skip_ws(stmt, name_end)
    if j == name_end:
        return None
    type_end = _ident_end(stmt, j)
    if type_end == j:
        return None
    type_text = stmt[j:type_end]
    unsupported = False
    if type_text == "Unsupported":
        k = _skip_ws(stmt, type_end)
        if k < len(stmt) and stmt[k] == "(":
            type_end, _closed = _balanced(stmt, k)
            type_text = stmt[j:type_end]
            unsupported = True
    k = type_end
    is_list = False
    optional = False
    if stmt.startswith("[]", k):
        is_list = True
        k += 2
    if k < len(stmt) and stmt[k] == "?":
        optional = True
        k += 1
    attrs = tuple(Attribute(*a) for a in _attributes(stmt[k:], block=False))
    return Field(stmt[:name_end], type_text, optional, is_list, unsupported, attrs, doc)


def parse(text: str) -> Schema:
    """The schema in `text`. Never raises; linear in the length of `text`."""
    if text.startswith("﻿"):
        text = text[1:]
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    parser = _Parser()
    parser.run(_lex(text))
    return Schema(tuple(parser.models), tuple(parser.enums), parser.provider, parser.skipped)
