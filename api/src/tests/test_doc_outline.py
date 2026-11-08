"""The server half of the shared anchor fixture (D-08) and bundle-wide anchor checks.

`ui/src/shared/lib/docAnchor.cases.json` is read here and by `docAnchor.test.ts`, which renders
each case through the UI's `Markdown` in docs mode. Both must yield the same anchors, so a heading
link copied in the browser lands on the section the server stores, Cyrillic included.

The fixture is static: a later heading edit in a repo doc does not fail here (the bundle-wide
checks below still parse the live files). When a bundled file is added (a new ADR), add its case
the way the others were made: strip the front matter, keep the source lines of every heading
`outline()` finds, joined by blank lines, and store `outline()`'s anchors for them.
"""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import unquote

import pytest
from markdown_it import MarkdownIt

from src.core.doc_outline import (
    GITHUB_BLOB,
    outline,
    read_bundle,
    rewrite_links,
    section_span,
    sections,
    strip_front_matter,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
CASES_PATH = REPO_ROOT / "ui/src/shared/lib/docAnchor.cases.json"
CASES = json.loads(CASES_PATH.read_text(encoding="utf-8"))
BUNDLE = read_bundle(REPO_ROOT)


_MD = MarkdownIt("commonmark").enable("table").enable("strikethrough")


def _body(raw: str) -> str:
    return strip_front_matter(raw)[1]


def _hrefs(body_md: str) -> list[str]:
    out: list[str] = []
    stack = list(_MD.parse(body_md))
    while stack:
        t = stack.pop(0)
        if t.type == "link_open":
            out.append(str(t.attrGet("href")))
        stack[:0] = list(t.children or [])
    return out


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_fixture_case_anchors_match_the_server(case: dict) -> None:
    assert [h.anchor for h in outline(case["markdown"])] == case["anchors"]


def test_every_bundled_file_has_a_case() -> None:
    names = {c["name"] for c in CASES}
    missing = [f.relpath for f in BUNDLE if f.relpath not in names]
    assert BUNDLE, "the repo bundle is empty"
    assert not missing, (
        f"docAnchor.cases.json has no case for {missing}; add one per file (see this module's "
        "docstring for how the cases are built)"
    )


@pytest.mark.parametrize("file", BUNDLE, ids=[f.relpath for f in BUNDLE])
def test_section_anchors_are_unique_in_every_bundled_file(file) -> None:
    anchors = [h.anchor for h in outline(_body(file.raw)) if h.level <= 4]
    assert len(anchors) == len(set(anchors))


PAGE_ANCHORS = {f.path: {h.anchor for h in outline(_body(f.raw))} for f in BUNDLE}


def _unresolved(file) -> str | None:
    """None when every link of `file` (after `rewrite_links`) lands, else the first broken href."""
    body = _body(file.raw)
    own = PAGE_ANCHORS[file.path]
    for href in _hrefs(rewrite_links(file.relpath, body)):
        target, _, fragment = href.partition("#")
        fragment = unquote(fragment)
        if href.startswith("/docs/"):
            path = target.removeprefix("/docs/")
            if path not in PAGE_ANCHORS or (fragment and fragment not in PAGE_ANCHORS[path]):
                return href
        elif href == "/docs":
            continue
        elif href.startswith("#"):
            if fragment not in own:
                return href
        elif href.startswith(GITHUB_BLOB):
            if not (REPO_ROOT / unquote(target.removeprefix(GITHUB_BLOB))).is_file():
                return href
        elif not href.startswith(("http://", "https://", "mailto:")):
            return href
    return None


@pytest.mark.parametrize("file", BUNDLE, ids=[f.relpath for f in BUNDLE])
def test_every_link_in_every_bundled_doc_resolves(file) -> None:
    broken = _unresolved(file)
    assert broken is None, f"{file.relpath}: the link {broken} does not resolve"


# ── Line splitting matches markdown-it (WR-02) ───────────────────────────────

_SEPARATORS = ["\u2028", "\u2029", "\x85", "\x0b", "\x0c", "\x1c", "\x1d", "\x1e"]


@pytest.mark.parametrize("sep", _SEPARATORS, ids=[f"U+{ord(c):04X}" for c in _SEPARATORS])
def test_unicode_line_separators_do_not_shift_sections(sep: str) -> None:
    body = f"# Title\n\nintro{sep}more\n\n## Second\n\nsecond body\n\n## Third\n\nthird body\n"
    rows = {r.anchor: r for r in sections(body, title="Title")}
    assert rows["second"].text == "second body"
    assert rows["third"].text == "third body"
    assert section_span(body, "second") == "## Second\n\nsecond body"
    assert section_span(body, "third") == "## Third\n\nthird body"


@pytest.mark.parametrize("newline", ["\n", "\r\n", "\r"], ids=["lf", "crlf", "cr"])
def test_every_markdown_newline_style_gives_the_same_sections(newline: str) -> None:
    body = newline.join(["# T", "", "intro", "", "## A", "", "a text", "", "### B", "b", ""])
    rows = [(r.anchor, r.text) for r in sections(body, title="T")]
    assert rows == [("t", "intro"), ("a", "a text"), ("b", "b")]
    assert section_span(body, "a").replace("\r\n", "\n").replace("\r", "\n") == (
        "## A\n\na text\n\n### B\nb"
    )
