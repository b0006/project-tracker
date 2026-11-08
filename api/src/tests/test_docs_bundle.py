"""The api image carries the repo docs bundle (Phase 5, 05-02: D-02, DOCS-01; T-05-08, T-05-10,
T-05-12).

Static checks, like `test_compose_worker.py`, because CI builds no image: the Dockerfile copies
every bundle path under `/app/repo-docs` and points `DOCS_SOURCE_DIR` at it; the root
`.dockerignore` is an allow-list that admits the api sources and the bundle and never an env file,
`_secrets`, `.git` or `.planning`; both compose files build the api from the repo root; and
`deploy.sh` ships the bundle with the release.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from src.core import doc_outline

ROOT = Path(__file__).resolve().parents[3]
DOCKERFILE = ROOT / "api" / "Dockerfile"
DOCKERIGNORE = ROOT / ".dockerignore"
PROD = ROOT / "deploy" / "compose.yml"
DEV = ROOT / "docker-compose.yml"
DEPLOY = ROOT / "deploy" / "scripts" / "deploy.sh"

BUNDLE_DIR = "/app/repo-docs"
API_SOURCES = ("api/pyproject.toml", "api/uv.lock", "api/alembic.ini", "api/alembic", "api/src")
FORBIDDEN = (".env", "_secrets", ".git", ".planning")


def _copies() -> list[tuple[str, str]]:
    """(source, destination) of every `COPY` without `--from`."""
    out = []
    for line in DOCKERFILE.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if not parts or parts[0] != "COPY" or any(p.startswith("--from") for p in parts):
            continue
        *sources, dest = parts[1:]
        out.extend((source, dest) for source in sources)
    return out


def _rules() -> list[str]:
    lines = DOCKERIGNORE.read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.startswith("#")]


def _admitted() -> list[str]:
    return [rule[1:] for rule in _rules() if rule.startswith("!")]


def _bundle_paths() -> list[str]:
    """The bundle as the image carries it: the two fixed files, the pattern-library directory and
    the ADR directory. Every `FIXED_BUNDLE` file must sit under one of them."""
    return [
        "docs/ARCHITECTURE.md",
        "docs/pattern-library",
        doc_outline.ADR_DIR,
        "_docs/MCP-SETUP.md",
    ]


def _covered(relpath: str) -> bool:
    return any(relpath == p or relpath.startswith(f"{p}/") for p in _bundle_paths())


# ── Dockerfile ───────────────────────────────────────────────────────────────


def test_the_dockerfile_copies_the_bundle_keeping_the_repo_layout():
    copies = dict(_copies())
    for relpath in _bundle_paths():
        assert copies.get(relpath) == f"{BUNDLE_DIR}/{relpath}", relpath
    for relpath in doc_outline.FIXED_BUNDLE:
        assert _covered(relpath), f"{relpath} is not copied into the image"
    assert _covered(f"{doc_outline.ADR_DIR}/0001-x.md")


def test_the_dockerfile_points_docs_source_dir_at_the_bundle():
    text = DOCKERFILE.read_text(encoding="utf-8")
    assert re.search(rf"^ENV DOCS_SOURCE_DIR={re.escape(BUNDLE_DIR)}$", text, re.M)


def test_the_dockerfile_copies_the_app_from_api_and_never_the_whole_context():
    sources = [source for source, _dest in _copies()]
    assert {
        "api/pyproject.toml",
        "api/uv.lock",
        "api/alembic.ini",
        "api/alembic",
        "api/src",
    } <= set(sources)
    assert not {".", "./", "*", "api", "api/", "docs", "docs/"} & set(sources)
    allowed = set(API_SOURCES) | set(_bundle_paths())
    assert set(sources) <= allowed, sorted(set(sources) - allowed)


# ── .dockerignore ────────────────────────────────────────────────────────────


def test_the_dockerignore_is_an_allow_list():
    rules = _rules()
    assert rules[0] == "*"
    admitted = set(_admitted())
    assert set(API_SOURCES) <= admitted
    assert set(_bundle_paths()) <= admitted
    assert admitted <= set(API_SOURCES) | set(_bundle_paths()), "nothing else may be admitted"


def test_the_dockerignore_never_admits_secrets_or_planning():
    for rule in _admitted():
        for word in FORBIDDEN:
            assert word not in rule, f"{rule!r} admits {word}"


def test_env_files_are_excluded_last_inside_the_admitted_directories():
    assert _rules()[-2:] == ["**/.env", "**/.env.*"]


# ── Build contexts and the release tarball ───────────────────────────────────


def test_both_compose_files_build_the_api_from_the_repo_root():
    prod = yaml.safe_load(PROD.read_text(encoding="utf-8"))["services"]
    dev = yaml.safe_load(DEV.read_text(encoding="utf-8"))["services"]
    assert prod["api"]["build"] == {"context": "..", "dockerfile": "api/Dockerfile"}
    assert dev["api"]["build"] == {"context": ".", "dockerfile": "api/Dockerfile"}
    # The ui image keeps its own context; the root .dockerignore never applies to it.
    assert prod["ui"]["build"]["context"] == "../ui"


def test_deploy_ships_the_bundle_and_the_dockerignore():
    text = DEPLOY.read_text(encoding="utf-8")
    tar_lines = [
        line.strip() for line in text.splitlines() if line.strip().startswith("api ui deploy")
    ]
    assert tar_lines, "the tar path list moved"
    assert all("docs _docs/MCP-SETUP.md .dockerignore" in line for line in tar_lines)
    # Only the one guide from _docs/, never the whole directory (T-05-12).
    assert not re.search(r"(^|\s)_docs(\s|$|/\s)", text)
    assert "--exclude='api/.env'" in text


def test_every_fixed_bundle_file_exists_in_the_repo():
    for relpath in doc_outline.FIXED_BUNDLE:
        assert (ROOT / relpath).is_file(), relpath
    assert list(ROOT.glob(doc_outline.ADR_GLOB)), "the repo has ADR files"
