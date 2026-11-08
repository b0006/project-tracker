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
  a doc is ever opened.

Bump `OUTLINE_VERSION` whenever anchors or sections change: the worker's `docs_sync` period key
includes it, so a code-only release still re-syncs the repo pages (Pitfall 6).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from markdown_it import MarkdownIt

OUTLINE_VERSION = 1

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


def slug(text: str) -> str:
    """GitHub's heading slug: lowercase, punctuation/symbols/controls dropped, spaces to `-`."""
    low = text.lower()
    kept = "".join(c for c in low if c in " -" or unicodedata.category(c) not in _REMOVE)
    return kept.replace(" ", "-")


class Slugger:
    """Unique slugs within one document: the second `x` is `x-1`, then `x-2`; the loop keeps a
    literal `x-1` heading from colliding with a generated one (github-slugger `BananaSlug`)."""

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
    lines = body_md.splitlines()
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
    lines = body_md.splitlines()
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
