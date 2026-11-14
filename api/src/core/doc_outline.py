"""The one docs outline algorithm (Phase 5, D-08). Pure: stdlib and markdown_it only, no app
imports, no database, no settings.

It turns a page's markdown into headings with GitHub-style anchors and into the sections that
`docs_service` stores in `doc_sections` (search) and serves as the page outline. The UI renders its
heading ids with a port of the same slugger (`ui/src/shared/lib/docAnchor.ts`, 05-03) and a shared
fixture test keeps the two identical, so a deep link `/docs/<path>#<anchor>` always lands.

Rules:
- headings come from the markdown-it token stream, never from a regex over lines, so a `#` line in
  fenced or indented code is never a heading (`conventions/backend-and-infra` has fenced bash
  comments such as `# 1. DB dump`);
- the slugger runs over every heading level h1-h6, so duplicate counters match GitHub; only h1-h4
  become sections;
- ADR front matter is stripped before parsing (its closing `---` would otherwise turn the last
  key into a setext h2) and read by a flat `key: value` splitter, never PyYAML (`id: 0016` would
  become the octal 14);
- the repo bundle is a fixed list of files plus the ADR glob under one root; nothing named inside
  a doc is ever opened;
- links between repo docs are rewritten when a page is read (`rewrite_links`), never in the
  stored version, so history keeps the raw source (Pitfall 7). The rewriter is string-only and
  emits only `/docs/…`, the fixed GitHub blob base, or drops the link.

Bump `OUTLINE_VERSION` whenever anchors or sections change: the worker's `docs_sync` period key
includes it, so a code-only release still re-syncs the repo pages (Pitfall 6).
"""

from __future__ import annotations

import posixpath
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote

from markdown_it import MarkdownIt

# 2: sections and spans split lines like markdown-it (`\r\n?|\n`), not `str.splitlines()` (WR-02).
# 3: a slug is cut to `SLUG_MAX` characters before the duplicate suffix (R2 WR-03).
OUTLINE_VERSION = 3

# The longest slug, in code points, before a duplicate suffix (`-1`, `-2`, …). An anchor is heading
# text in slug form, so an unbounded one would carry a whole paragraph of text outside the MCP
# untrusted markers (R2 WR-03). `ui/src/shared/lib/docAnchor.ts` cuts at the same length.
SLUG_MAX = 100

# github-slugger's removal set as Unicode general categories (RESEARCH Q2), minus " " and "-".
_REMOVE = frozenset(
    {
        "No",
        "Pd",
        "Ps",
        "Pe",
        "Pi",
        "Pf",
        "Po",
        "Sm",
        "Sc",
        "Sk",
        "So",
        "Cc",
        "Cf",
        "Co",
        "Cn",
        "Zs",
        "Zl",
        "Zp",
    }
)

_MD = MarkdownIt("commonmark").enable("table").enable("strikethrough")

_FRONT_MATTER = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.S)
# C0 controls other than tab and newline: stripped from stored sections so the search snippet
# delimiters (char(2) / char(3)) can never occur in content (Pitfall 11).
_C0 = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
# markdown-it's line breaks (its `token.map` counts these lines). `str.splitlines()` also splits on
# \v, \f, \x1c-\x1e, \x85, U+2028 and U+2029, which would shift every heading after one of them.
_LINES = re.compile(r"\r\n?|\n")


def _lines(body_md: str) -> list[str]:
    """The source lines the way markdown-it numbers them; a final newline ends the last line."""
    lines = _LINES.split(body_md)
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def slug(text: str) -> str:
    """GitHub's heading slug: lowercase, punctuation/symbols/controls dropped, spaces to `-`, then
    cut to the first `SLUG_MAX` code points (GitHub does not cut; R2 WR-03)."""
    low = text.lower()
    kept = "".join(c for c in low if c in " -" or unicodedata.category(c) not in _REMOVE)
    return kept.replace(" ", "-")[:SLUG_MAX]


class Slugger:
    """Unique slugs within one document: the second `x` is `x-1`, then `x-2`; the loop keeps a
    literal `x-1` heading from colliding with a generated one (github-slugger `BananaSlug`). The
    suffix goes after the `SLUG_MAX` cut, so an anchor is at most `SLUG_MAX` + 1 + the digits of
    the duplicate count."""

    def __init__(self) -> None:
        self._seen: dict[str, int] = {}

    def slug(self, text: str) -> str:
        base = result = slug(text)
        while result in self._seen:
            self._seen[base] += 1
            result = f"{base}-{self._seen[base]}"
        self._seen[result] = 0
        return result


def strip_front_matter(raw: str) -> tuple[dict[str, str], str]:
    """Split a leading `---` … `---` block from the body. Every value stays a string."""
    m = _FRONT_MATTER.match(raw)
    if m is None:
        return {}, raw
    front: dict[str, str] = {}
    for line in m.group(1).splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip():
            front[key.strip()] = value.strip()
    return front, raw[m.end() :]


@dataclass(frozen=True)
class Heading:
    anchor: str
    text: str
    level: int
    line: int  # first source line of the heading (0-based, from token.map)
    end: int  # first source line after the heading (a setext heading spans two lines)


def _plain(inline: Any) -> str:
    # The heading's text as GitHub's textContent sees it: text and inline code in order, line
    # breaks as "\n" (the slugger drops them as Cc); image alt text and raw HTML excluded.
    out: list[str] = []
    for t in inline.children or []:
        if t.type in ("text", "code_inline"):
            out.append(t.content)
        elif t.type in ("softbreak", "hardbreak"):
            out.append("\n")
    return "".join(out)


def outline(body_md: str) -> list[Heading]:
    """Every heading h1-h6 in document order, with its unique anchor."""
    tokens = _MD.parse(body_md)
    slugger = Slugger()
    out: list[Heading] = []
    for i, t in enumerate(tokens):
        if t.type != "heading_open":
            continue
        text = _plain(tokens[i + 1])
        start, end = t.map if t.map else (0, 0)
        out.append(Heading(slugger.slug(text), text, int(t.tag[1]), start, end))
    return out


@dataclass(frozen=True)
class SectionRow:
    anchor: str
    heading: str
    level: int
    position: int
    text: str


def _clean(value: str) -> str:
    return _C0.sub("", value)


def sections(body_md: str, *, title: str) -> list[SectionRow]:
    """The searchable sections: one per h1-h4 heading, its text running to the next heading of any
    level, plus a level-0 row (anchor "", heading = the page title) for the text before the first
    heading, kept when that text is not blank or the page has no h1 (so the title is searchable)."""
    lines = _lines(body_md)
    heads = outline(body_md)
    out: list[SectionRow] = []
    first_line = heads[0].line if heads else len(lines)
    top = "\n".join(lines[:first_line]).strip()
    if top or not any(h.level == 1 for h in heads):
        out.append(SectionRow("", _clean(title), 0, 0, _clean(top)))
    for i, h in enumerate(heads):
        if h.level > 4:
            continue
        stop = heads[i + 1].line if i + 1 < len(heads) else len(lines)
        text = "\n".join(lines[h.end : stop]).strip()
        out.append(SectionRow(h.anchor, _clean(h.text), h.level, len(out), _clean(text)))
    return out


def section_span(body_md: str, anchor: str) -> str | None:
    """The markdown of one section: from its heading line up to the next heading of the same or a
    higher level (so a section includes its subsections). None when no heading has that anchor."""
    lines = _lines(body_md)
    heads = outline(body_md)
    for i, h in enumerate(heads):
        if h.anchor != anchor:
            continue
        stop = next((n.line for n in heads[i + 1 :] if n.level <= h.level), len(lines))
        return "\n".join(lines[h.line : stop]).strip("\n")
    return None


# ── Paths and the repo bundle (D-01, D-03) ────────────────────────────────────

PATH_RE = re.compile(r"^[a-z0-9-]+(/[a-z0-9-]+){0,3}$")
PATH_MAX = 200
REPO_ROOTS = ("conventions", "tracker", "guides")
# Phase 11 (D-12): the root of the generated pages (the database schema page,
# `generated/db-schema`), written only by `docs_service.write_generated_page`.
GENERATED_ROOT = "generated"
# Roots no team page may use: the repo docs and the generated pages (D-12). The UI mirrors the
# list in `ui/src/shared/lib/docAnchor.ts`.
RESERVED_ROOTS = (*REPO_ROOTS, GENERATED_ROOT)


def is_valid_path(path: str) -> bool:
    return len(path) <= PATH_MAX and PATH_RE.fullmatch(path) is not None


# Repo file (relative to the bundle root) → page path, in tree order.
FIXED_BUNDLE: dict[str, str] = {
    "docs/pattern-library/frontend.md": "conventions/frontend",
    "docs/pattern-library/backend-and-infra.md": "conventions/backend-and-infra",
    "docs/ARCHITECTURE.md": "tracker/architecture",
    "_docs/MCP-SETUP.md": "guides/mcp-setup",
}
# One page per numbered ADR file; the README index never matches (the tree replaces it).
ADR_GLOB = "docs/adr/[0-9][0-9][0-9][0-9]-*.md"
ADR_DIR = "docs/adr"
ADR_ROOT = "tracker/adr"
_ADR_STEM = re.compile(r"^[0-9]{4}-[a-z0-9-]+$")
_REVERSE = {v: k for k, v in FIXED_BUNDLE.items()}


def adr_path(stem: str) -> str:
    return f"{ADR_ROOT}/{stem}"


def is_adr_relpath(relpath: str) -> bool:
    head, _, name = relpath.rpartition("/")
    return head == ADR_DIR and name.endswith(".md") and _ADR_STEM.fullmatch(name[:-3]) is not None


def repo_relpath(path: str) -> str | None:
    """The repo file a repo page path comes from, or None for any other path."""
    if path in _REVERSE:
        return _REVERSE[path]
    head, _, stem = path.rpartition("/")
    if head == ADR_ROOT and _ADR_STEM.fullmatch(stem):
        return f"{ADR_DIR}/{stem}.md"
    return None


@dataclass(frozen=True)
class BundleFile:
    relpath: str  # e.g. "docs/adr/0016-worker-container-and-migrate-one-shot.md"
    path: str  # the page path, e.g. "tracker/adr/0016-worker-container-and-migrate-one-shot"
    raw: str


def _read_inside(root: Path, relpath: str) -> str | None:
    candidate = root / relpath
    if not candidate.is_file():
        return None
    # A symlink out of the bundle is never followed (T-05-01).
    if not candidate.resolve().is_relative_to(root):
        return None
    return candidate.read_text(encoding="utf-8")


def read_bundle(root: Path) -> list[BundleFile]:
    """The fixed files, then the ADRs by filename, read as UTF-8 from under `root`. A missing fixed
    file is skipped here (05-02's sync refuses a partial bundle before any write)."""
    root = root.resolve()
    out: list[BundleFile] = []
    for relpath, path in FIXED_BUNDLE.items():
        raw = _read_inside(root, relpath)
        if raw is not None:
            out.append(BundleFile(relpath, path, raw))
    for file in sorted(root.glob(ADR_GLOB)):
        relpath = f"{ADR_DIR}/{file.name}"
        if not is_adr_relpath(relpath):
            continue
        raw = _read_inside(root, relpath)
        if raw is not None:
            out.append(BundleFile(relpath, adr_path(file.name[:-3]), raw))
    return out


def repo_position(relpath: str) -> int:
    """Tree order of a repo page: the fixed files by their `FIXED_BUNDLE` index, ADRs by number."""
    if relpath in FIXED_BUNDLE:
        return list(FIXED_BUNDLE).index(relpath)
    return int(relpath.rpartition("/")[2][:4])


# ── ADR front matter (D-03, D-14, gate decision "ADR front matter") ──────────

ADR_STATUSES = ("accepted", "proposed")
_SUPERSEDED = re.compile(r"^superseded by ([0-9]{4})$")


@dataclass(frozen=True)
class AdrMeta:
    number: str  # the filename's four digits, kept as a string ("0016")
    title: str
    status: str  # accepted | proposed | superseded
    superseded_by_number: str | None


def adr_meta(relpath: str, front: dict[str, str]) -> AdrMeta:
    """An ADR's number (from the filename, never from `id:`), title and status. An unknown status
    or a missing title raises ValueError naming the file, so the sync fails instead of storing a
    wrong page."""
    name = relpath.rpartition("/")[2]
    title = front.get("title", "").strip()
    if not title:
        raise ValueError(f"{relpath}: the ADR front matter has no title")
    raw = " ".join(front.get("status", "").split()).lower()
    if raw in ADR_STATUSES:
        return AdrMeta(name[:4], title, raw, None)
    m = _SUPERSEDED.match(raw)
    if m:
        return AdrMeta(name[:4], title, "superseded", m.group(1))
    raise ValueError(
        f"{relpath}: unknown ADR status {front.get('status', '')!r} "
        "(expected accepted, proposed or 'superseded by NNNN')"
    )


# ── Links between repo docs (D-17, gate decision "Links", RESEARCH Q8) ───────

GITHUB_BLOB = "https://github.com/ulbi-project-group-12/project-tracker/blob/main/"
ADR_INDEX = f"{ADR_DIR}/README.md"
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
# An inline link `[text](target "title")`; the text may hold one level of nested brackets.
_INLINE_LINK = re.compile(
    r"(?P<bang>!?)\[(?P<text>(?:\\.|[^\[\]\\]|\[(?:\\.|[^\[\]\\])*\])*)\]"
    r"\((?P<sp1>[ \t]*)(?P<target><[^<>\n]*>|[^\s()<>]+)"
    r"(?P<title>[ \t\n]+(?:\"[^\"\n]*\"|'[^'\n]*'|\([^)\n]*\)))?(?P<sp2>[ \t]*)\)"
)
_REF_DEF = re.compile(r"^(?P<head> {0,3}\[[^\]]+\]:[ \t]*)(?P<target><[^<>\n]*>|\S+)(?P<rest>.*)$")
_CODE_SPAN = re.compile(r"(?<!`)(`+)(?!`).+?(?<!`)\1(?!`)", re.S)
_DROP = object()


def page_path_for(relpath: str) -> str | None:
    """The page path of a bundled repo file, or None."""
    if relpath in FIXED_BUNDLE:
        return FIXED_BUNDLE[relpath]
    if is_adr_relpath(relpath):
        return adr_path(relpath.rpartition("/")[2][:-3])
    return None


def _new_target(source_relpath: str, target: str, base: str) -> str | object | None:
    """The rewritten target, `_DROP` for a link that leaves the repo, None to keep it as is."""
    if not target or target.startswith(("#", "/")) or _SCHEME.match(target):
        return None
    path, hash_, fragment = target.partition("#")
    path = path.partition("?")[0]
    if not path:
        return None
    rel = posixpath.normpath(posixpath.join(posixpath.dirname(source_relpath), unquote(path)))
    if rel == ".." or rel.startswith("../") or rel.startswith("/"):
        return _DROP
    suffix = f"#{fragment}" if hash_ and fragment else ""
    if rel == ADR_INDEX:
        return f"{base}/docs"
    page = page_path_for(rel)
    if page is not None:
        return f"{base}/docs/{page}{suffix}"
    return f"{GITHUB_BLOB}{quote(rel)}{suffix}"


def _link_hrefs(tokens: list[Any]) -> set[str]:
    out: set[str] = set()
    stack = list(tokens)
    while stack:
        t = stack.pop()
        if t.type == "link_open":
            href = t.attrGet("href")
            if isinstance(href, str):
                out.add(href)
        stack.extend(t.children or [])
    return out


def _unangle(target: str) -> str:
    return target[1:-1] if target.startswith("<") and target.endswith(">") else target


def rewrite_links(source_relpath: str, body_md: str, *, base: str = "") -> str:
    """Rewrite the relative links of one repo doc to their in-app targets (RESEARCH Q8):
    a bundled file → `{base}/docs/<path>` (+ the original `#fragment`), the ADR index →
    `{base}/docs`, any other repo file → its GitHub blob URL, a target outside the repo → plain
    text. `http(s):`, `mailto:` and `#…` links are unchanged. Only targets markdown-it reports as
    real links (or reference definitions) are touched, outside fenced code and code spans."""
    env: dict[str, Any] = {}
    tokens = _MD.parse(body_md, env)
    hrefs = _link_hrefs(tokens)
    ref_lines = {
        ref["map"][0]: ref["href"]
        for ref in (env.get("references") or {}).values()
        if isinstance(ref, dict) and ref.get("map")
    }
    code_lines: set[int] = set()
    for t in tokens:
        if t.type in ("fence", "code_block", "html_block") and t.map:
            code_lines.update(range(t.map[0], t.map[1]))

    def inline(m: re.Match[str]) -> str:
        if m.group("bang"):
            return m.group(0)
        raw = _unangle(m.group("target"))
        if _MD.normalizeLink(raw) not in hrefs:
            return m.group(0)
        new = _new_target(source_relpath, raw, base)
        if new is None:
            return m.group(0)
        if new is _DROP:
            return m.group("text")
        title = m.group("title") or ""
        return f"[{m.group('text')}]({m.group('sp1')}{new}{title}{m.group('sp2')})"

    def rewrite_chunk(chunk: str) -> str:
        spans: list[str] = []

        def hide(m: re.Match[str]) -> str:
            spans.append(m.group(0))
            return f"\x00{len(spans) - 1}\x00"

        masked = _CODE_SPAN.sub(hide, chunk)
        done = _INLINE_LINK.sub(inline, masked)
        return re.sub(r"\x00(\d+)\x00", lambda m: spans[int(m.group(1))], done)

    lines = body_md.split("\n")
    out: list[str] = []
    chunk: list[str] = []
    for i, line in enumerate(lines):
        if i in code_lines:
            if chunk:
                out.append(rewrite_chunk("\n".join(chunk)))
                chunk = []
            out.append(line)
            continue
        if i in ref_lines:
            m = _REF_DEF.match(line)
            if m and _MD.normalizeLink(_unangle(m.group("target"))) == ref_lines[i]:
                new = _new_target(source_relpath, _unangle(m.group("target")), base)
                if new is _DROP:
                    continue  # a definition cannot keep text; the reference renders as plain text
                if new is not None:
                    line = f"{m.group('head')}{new}{m.group('rest')}"
        chunk.append(line)
    if chunk:
        out.append(rewrite_chunk("\n".join(chunk)))
    return "\n".join(out)
