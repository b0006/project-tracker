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

import pytest

from src.core.doc_outline import outline, read_bundle, strip_front_matter

REPO_ROOT = Path(__file__).resolve().parents[3]
CASES_PATH = REPO_ROOT / "ui/src/shared/lib/docAnchor.cases.json"
CASES = json.loads(CASES_PATH.read_text(encoding="utf-8"))
BUNDLE = read_bundle(REPO_ROOT)


def _body(raw: str) -> str:
    return strip_front_matter(raw)[1]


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
