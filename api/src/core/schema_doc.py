"""The generated database schema page (Phase 11, D-05, D-10, D-12, D-18). Pure: the standard
library, `core.prisma_schema` and `core.doc_outline` only; no database, settings, network or clock
(the commit time is an input), so the same parsed schema and source always give the same bytes.

The page (`render`): a `# Database schema (<repo name>)` title, a source line linking the file and
the commit, the database line, a read-only line; `## Diagram` with one mermaid `erDiagram`;
`## Models` with a table per model; `## Enums`; and, only when present, `## Views` and
`## Composite types`. A schema with nothing in it gets the header and one "No models yet" line.

The diagram follows the escaping rules probed against the real mermaid parser (RESEARCH): every
entity name quoted, no aliases, scalar and enum fields only, `Type[]` for lists, `Unsupported` for
`Unsupported("…")`, never a `?`, a comment or a directive, a `_` after an attribute name or a
type named pk, fk or uk in any case (mermaid's lexer reads those words as key markers), and keys
`PK`, `FK`, `UK`. Relationships come from the `@relation(fields: …)` side
(RESEARCH Pattern 5); an implicit many-to-many pair is drawn once. A diagram over
`DIAGRAM_SOFT_MAX` characters drops its attribute blocks and says so; one still over `DIAGRAM_MAX`
(mermaid's `maxTextSize`) is left out with a note pointing at the tables.

Table cells and paragraphs escape `|`, backslash, `&`, `<` and `>` and fold newlines; types,
attributes and defaults go in code spans whose backtick fence is longer than any run inside
(Pitfall 12). Type links point at the type's own heading, with anchors from `doc_outline.Slugger`
fed the page's headings in order, so they equal the stored section anchors.

Bump `GENERATOR_VERSION` whenever the output changes, so a stored page is regenerated.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import quote

from .doc_outline import Slugger
from .prisma_schema import Field, Model, Schema, field_list, relation_args

GENERATOR_VERSION = 3
DIAGRAM_SOFT_MAX = 45_000
DIAGRAM_MAX = 50_000

_REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}")
_SHA = re.compile(r"[0-9a-fA-F]{7,64}")
_KEY_NAMES = frozenset({"pk", "fk", "uk"})
_LINE_BREAKS = re.compile(r"[\r\n\v\f\x1c-\x1e\x85\u2028\u2029]")
_CONTROLS = re.compile(r"[\x00-\x08\x0e-\x1b\x7f]")
_BACKTICKS = re.compile(r"`+")
# One to nine digits and `.` or `)`, then a space or the end, open an ordered list (CommonMark).
_LIST_NUMBER = re.compile(r"^(\d{1,9})([.)])(?=[ \t]|$)")

_SOFT_NOTE = (
    "The diagram shows entities and relationships only: with every field it would be too long "
    "for mermaid. The tables below list every field."
)
_MAX_NOTE = (
    "The diagram is left out: it would be longer than mermaid's 50,000-character limit. "
    "The tables below list every model and field."
)


@dataclass(frozen=True)
class SourceInfo:
    """Where the schema came from: `repo` as `owner/name` (None for a local file), the file's
    path in it, the commit sha and its time (both None for a local file)."""

    repo: str | None
    path: str
    commit_sha: str | None
    commit_at: datetime | None
    # True when `path` is a folder of `.prisma` files (Prisma's multi-file schema).
    folder: bool = False


# --- escaping -----------------------------------------------------------------------------------


def _fold(text: str) -> str:
    text = _LINE_BREAKS.sub(" ", text.replace("\t", " "))
    return _CONTROLS.sub("", text)


def md_cell(text: str | None) -> str:
    """Plain text safe in a GFM table cell: backslash, `&`, `<`, `>` and `|` escaped, newlines
    folded, control characters dropped."""
    if not text:
        return ""
    out = _fold(text).strip()
    out = out.replace("\\", "\\\\").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return out.replace("|", "\\|")


def md_paragraph(text: str) -> str:
    """Plain text safe as a one-line paragraph: `md_cell`, plus a backslash before a leading
    punctuation character, or before the `.` or `)` after a leading number (`1. Primary`, review
    IN-04), so it can never start a heading, a list, a quote or a fence."""
    out = md_cell(text)
    if out and out[0].isascii() and not out[0].isalnum() and not out[0].isspace():
        out = "\\" + out
    return _LIST_NUMBER.sub(r"\1\\\2", out, count=1)


def code_span(text: str) -> str:
    """`text` as an inline code span whose fence is longer than any backtick run inside."""
    body = _fold(text)
    if not body:
        return ""
    longest = max((len(m.group(0)) for m in _BACKTICKS.finditer(body)), default=0)
    fence = "`" * (longest + 1)
    pad = " " if body[0] in "` " or body[-1] in "` " else ""
    return f"{fence}{pad}{body}{pad}{fence}"


def _cell_code(text: str) -> str:
    """A code span for a table cell: its pipes escaped (GFM splits cells before inline parsing).
    A backslash right before a pipe would make that escape ambiguous, so such text is shown as
    escaped plain text instead."""
    if not text:
        return ""
    if "\\|" in _fold(text):
        return md_cell(text)
    return code_span(text).replace("|", "\\|")


# --- the model --------------------------------------------------------------------------------


class _Index:
    """Name lookups over a parsed schema, built once so every lookup is constant time (a hostile
    schema of 512 KB must not make the page quadratic)."""

    def __init__(self, schema: Schema) -> None:
        self.schema = schema
        self.entities = {m.name: m for m in schema.models if m.kind != "type"}
        self.types = {m.name: m for m in schema.models if m.kind == "type"}
        self.enums = {e.name: e for e in schema.enums}
        self.rel_names: dict[int, str | None] = {}
        # entity name -> (field type, relation name) -> its fields of that type, in order
        self.by_type: dict[str, dict[tuple[str, str | None], list[Field]]] = {}
        for model in self.entities.values():
            table = self.by_type.setdefault(model.name, {})
            for f in model.fields:
                if f.unsupported or f.type not in self.entities:
                    continue
                args = relation_args(f)
                name = args.name if args else None
                self.rel_names[id(f)] = name
                table.setdefault((f.type, name), []).append(f)

    def is_relation(self, f: Field) -> bool:
        return not f.unsupported and f.type in self.entities

    def is_composite(self, f: Field) -> bool:
        return not f.unsupported and f.type not in self.entities and f.type in self.types

    def back_relation(self, model: Model, f: Field) -> Field | None:
        """The field on the other side of relation field `f` of `model`: the field of the target
        with the same `@relation` name, else the only field of the target typed with `model`."""
        name = self.rel_names.get(id(f))
        same = self.by_type.get(f.type, {}).get((model.name, name), [])
        others = len(same) - (1 if f.type == model.name else 0)
        if others <= 0 or (name is None and others != 1):
            return None
        return next(g for g in same[:2] if g is not f)


def relationships(schema: Schema) -> list[str]:
    """The diagram's relationship lines (unindented), in model order then field order."""
    index = _Index(schema)
    lines: list[str] = []
    seen_many: set[tuple[str, str, str | None]] = set()
    for model in schema.models:
        if model.kind == "type":
            continue
        for f in model.fields:
            if not index.is_relation(f):
                continue
            args = relation_args(f)
            if args is not None and args.fields:
                back = index.back_relation(model, f)
                left = "|o" if f.optional else "||"
                right = "o|" if back is not None and not back.list else "o{"
                lines.append(f'"{f.type}" {left}--{right} "{model.name}" : "{f.name}"')
                continue
            if not f.list:
                continue
            back = index.back_relation(model, f)
            if back is None or not back.list:
                continue
            back_args = relation_args(back)
            if back_args is not None and back_args.fields:
                continue
            a, b = sorted((model.name, f.type))
            key = (a, b, index.rel_names.get(id(f)))
            if key in seen_many:
                continue
            seen_many.add(key)
            lines.append(f'"{model.name}" }}o--o{{ "{f.type}" : "{f.name}"')
    return lines


def _key_sets(model: Model) -> tuple[set[str], set[str]]:
    """The model's primary key fields (`@@id`) and foreign key fields (`@relation(fields: …)`)."""
    primary: set[str] = set()
    foreign: set[str] = set()
    for attr in model.block_attributes:
        if attr.name == "id":
            primary.update(field_list(attr.args))
    for g in model.fields:
        args = relation_args(g)
        if args is not None:
            foreign.update(args.fields)
    return primary, foreign


def _keys(f: Field, primary: set[str], foreign: set[str]) -> str:
    keys: list[str] = []
    if f.attribute("id") is not None or f.name in primary:
        keys.append("PK")
    if f.name in foreign:
        keys.append("FK")
    if f.attribute("unique") is not None:
        keys.append("UK")
    return ", ".join(keys)


def er_diagram(schema: Schema, *, with_attributes: bool = True) -> str:
    """The mermaid `erDiagram` source, ending with a newline."""
    index = _Index(schema)
    out = ["erDiagram"]
    for model in schema.models:
        if model.kind == "type":
            continue
        attrs: list[str] = []
        if with_attributes:
            primary, foreign = _key_sets(model)
            for f in model.fields:
                if index.is_relation(f) or index.is_composite(f):
                    continue
                type_name = "Unsupported" if f.unsupported else f.type
                # mermaid's ER lexer reads a pk/fk/uk word (any case) as a key marker before an
                # attribute word, so a type named like one (an `enum Uk`) needs the same suffix
                # as a field name, or the whole diagram fails to parse (review WR-03).
                if type_name.lower() in _KEY_NAMES:
                    type_name += "_"
                if f.list:
                    type_name += "[]"
                name = f.name + "_" if f.name.lower() in _KEY_NAMES else f.name
                keys = _keys(f, primary, foreign)
                attrs.append(f"        {type_name} {name}" + (f" {keys}" if keys else ""))
        if attrs:
            out.append(f'    "{model.name}" {{')
            out.extend(attrs)
            out.append("    }")
        else:
            out.append(f'    "{model.name}"')
    out.extend(f"    {line}" for line in relationships(schema))
    return "\n".join(out) + "\n"


# --- the page ---------------------------------------------------------------------------------


def page_title(repo: str | None) -> str:
    if repo is None:
        return "Database schema (local file)"
    name = repo.rsplit("/", 1)[-1] or repo
    return f"Database schema ({name})"


def _links_ok(source: SourceInfo) -> bool:
    repo, sha = source.repo, source.commit_sha
    if repo is None or sha is None or not _REPO.fullmatch(repo) or not _SHA.fullmatch(sha):
        return False
    return repo.rsplit("/", 1)[-1] not in (".", "..")


def _when(at: datetime) -> str:
    utc = at.astimezone(UTC) if at.tzinfo else at
    return utc.strftime("%Y-%m-%d %H:%M UTC")


def _source_line(source: SourceInfo) -> str:
    path = code_span(source.path)
    sha = source.commit_sha
    if sha is None:
        return f"Generated from the local file {path}."
    if _links_ok(source):
        base = f"https://github.com/{source.repo}"
        quoted = "/".join(quote(part, safe="") for part in source.path.split("/"))
        kind = "tree" if source.folder else "blob"
        line = f"Generated from [{path}]({base}/{kind}/{sha}/{quoted}) "
        line += f"at commit [{code_span(sha[:7])}]({base}/commit/{sha})"
    else:
        line = f"Generated from {path}"
        if source.repo is not None:
            line += f" in {code_span(source.repo)}"
        line += f" at commit {code_span(sha[:7])}"
    if source.commit_at is not None:
        line += f", {_when(source.commit_at)}"
    return line + "."


def _count(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def _database_line(schema: Schema) -> str:
    kinds = [m.kind for m in schema.models]
    parts = [
        f"Database: {md_cell(schema.provider) or 'unknown'}",
        _count(kinds.count("model"), "model"),
        _count(len(schema.enums), "enum"),
    ]
    if kinds.count("view"):
        parts.append(_count(kinds.count("view"), "view"))
    if kinds.count("type"):
        parts.append(_count(kinds.count("type"), "composite type"))
    return " · ".join(parts)


class _Anchors:
    """Heading anchors in page order, the way `doc_outline.outline` computes them."""

    def __init__(self) -> None:
        self._slugger = Slugger()
        self.by_name: dict[str, str] = {}

    def heading(self, text: str, *, name: str | None = None) -> str:
        anchor = self._slugger.slug(text)
        if name is not None:
            self.by_name.setdefault(name, anchor)
        return anchor


def _type_cell(anchors: _Anchors, f: Field) -> str:
    text = f.type + ("[]" if f.list else "")
    if not f.unsupported and f.type in anchors.by_name:
        return f"[{_cell_code(text)}](#{anchors.by_name[f.type]})"
    return _cell_code(text)


def _null_cell(f: Field) -> str:
    if f.list:
        return "—"
    return "yes" if f.optional else "no"


def _row(cells: list[str]) -> str:
    return "| " + " | ".join(cells) + " |"


def _model_section(anchors: _Anchors, model: Model) -> list[str]:
    out = [f"### {model.name}", ""]
    if model.doc:
        out += [md_paragraph(model.doc), ""]
    mapped = model.mapped
    if mapped is not None and model.kind != "type":
        label = "View" if model.kind == "view" else "Table"
        out += [f"{label}: {code_span(mapped)}", ""]
    if model.fields:
        out.append(_row(["Field", "Type", "Null", "Attributes", "Description"]))
        out.append("|---|---|---|---|---|")
        for f in model.fields:
            attrs = " ".join(a.raw for a in f.attributes)
            out.append(
                _row(
                    [
                        md_cell(f.name),
                        _type_cell(anchors, f),
                        _null_cell(f),
                        _cell_code(attrs),
                        md_cell(f.doc),
                    ]
                )
            )
        out.append("")
    else:
        out += ["No fields.", ""]
    groups = (("index", "Indexes"), ("unique", "Unique"), ("id", "Primary key"))
    for name, label in groups:
        raws = [code_span(a.raw) for a in model.block_attributes if a.name == name]
        if raws:
            out += [f"{label}: " + ", ".join(raws), ""]
    known = {"index", "unique", "id", "map"}
    others = [code_span(a.raw) for a in model.block_attributes if a.name not in known]
    if others:
        out += ["Other: " + ", ".join(others), ""]
    return out


def _diagram_section(schema: Schema) -> list[str]:
    full = er_diagram(schema)
    if len(full) <= DIAGRAM_SOFT_MAX:
        return ["```mermaid", full + "```", ""]
    entities = er_diagram(schema, with_attributes=False)
    if len(entities) <= DIAGRAM_MAX:
        return [_SOFT_NOTE, "", "```mermaid", entities + "```", ""]
    return [_MAX_NOTE, ""]


def render(schema: Schema, *, source: SourceInfo) -> str:
    """The whole page as Markdown, ending with a newline. Deterministic."""
    title = page_title(source.repo)
    anchors = _Anchors()
    anchors.heading(title)
    out = [f"# {title}", "", _source_line(source), "", _database_line(schema), ""]
    out += [
        "Read-only: the tracker generates this page from the schema file and refreshes it "
        "after a push to the schema.",
        "",
    ]
    if not schema.models and not schema.enums:
        where = code_span(source.path)
        at = f" at {code_span(source.commit_sha[:7])}" if source.commit_sha else ""
        out.append(f"No models yet in {where}{at}.")
        return "\n".join(out) + "\n"

    index = _Index(schema)
    groups = [
        ("Models", [m for m in schema.models if m.kind == "model"]),
        ("Views", [m for m in schema.models if m.kind == "view"]),
        ("Composite types", [m for m in schema.models if m.kind == "type"]),
    ]
    # The anchors first, in the page's heading order, so a link can point forward.
    has_diagram = bool(index.entities)
    if has_diagram:
        anchors.heading("Diagram")
    order: list[tuple[str, list[str]]] = [("Models", [m.name for m in groups[0][1]])]
    order.append(("Enums", [e.name for e in schema.enums]))
    order += [(label, [m.name for m in models]) for label, models in groups[1:]]
    for label, names in order:
        if names:
            anchors.heading(label)
            for name in names:
                anchors.heading(name, name=name)

    if has_diagram:
        out += ["## Diagram", "", *_diagram_section(schema)]
    by_label = dict(groups)
    for label, names in order:
        if not names:
            continue
        out += [f"## {label}", ""]
        if label == "Enums":
            for enum in schema.enums:
                out += [f"### {enum.name}", ""]
                if enum.doc:
                    out += [md_paragraph(enum.doc), ""]
                if enum.mapped is not None:
                    out += [f"Database type: {code_span(enum.mapped)}", ""]
                if enum.values:
                    out.append(_row(["Value", "Mapped to", "Description"]))
                    out.append("|---|---|---|")
                    for value in enum.values:
                        mapped = _cell_code(value.mapped) if value.mapped else ""
                        out.append(_row([md_cell(value.name), mapped, md_cell(value.doc)]))
                    out.append("")
                else:
                    out += ["No values.", ""]
            continue
        for model in by_label[label]:
            out += _model_section(anchors, model)
    while out and out[-1] == "":
        out.pop()
    return "\n".join(out) + "\n"
