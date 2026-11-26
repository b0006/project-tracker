"""The repo docs reach the tracker once per change (Phase 5, 05-02: D-02, DOCS-01).

The worker's `docs_sync` job runs `docs_service.sync_repo_docs` once per bundle key (a hash of the
bundled files plus `OUTLINE_VERSION`); `python -m src.cli docs-sync` forces a sync. A broken bundle
fails before any write and archives nothing (Pitfall 5).

Every test syncs a copy of the real bundle in `tmp_path` (never the real `docs/` tree) and never
hardcodes the ADR count.
"""

from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import func, select

from src.core import doc_outline
from src.core.config import docs_source_dir, settings
from src.core.db import SessionLocal
from src.models import DocPage, DocPageVersion, DocSection, ScheduledRun
from src.services import docs_service
from src.worker import scheduler

from .test_reports import _travel

REPO = Path(__file__).resolve().parents[3]
API_ROOT = REPO / "api"
NOW = datetime(2026, 11, 11, 9, tzinfo=UTC)  # a Wednesday: only prune and docs_sync are due


def _copy_bundle(dest: Path) -> Path:
    """The real bundle (fixed files + the ADR glob) under `dest`, keeping the relative paths."""
    relpaths = [
        *doc_outline.FIXED_BUNDLE,
        *(f"{doc_outline.ADR_DIR}/{p.name}" for p in REPO.glob(doc_outline.ADR_GLOB)),
    ]
    for relpath in relpaths:
        target = dest / relpath
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / relpath, target)
    return dest


def _adr_files(root: Path) -> list[Path]:
    return sorted(root.glob(doc_outline.ADR_GLOB))


def _adr_page_path(file: Path) -> str:
    return doc_outline.adr_path(file.name[:-3])


@pytest.fixture(autouse=True)
def _fresh_memo():
    docs_service.clear_bundle_key_memo()
    yield
    docs_service.clear_bundle_key_memo()


@pytest.fixture
def bundle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = _copy_bundle(tmp_path / "bundle")
    monkeypatch.setattr(settings, "DOCS_SOURCE_DIR", str(root))
    return root


async def _tick(now: datetime = NOW) -> list[scheduler.RunOutcome]:
    with _travel(now):
        outcomes = await scheduler.run_due(SessionLocal, now=now, stop=asyncio.Event())
    return [o for o in outcomes if o.job == "docs_sync"]


async def _runs() -> list[tuple[str, str, int]]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(ScheduledRun.period_key, ScheduledRun.status, ScheduledRun.attempts)
            .where(ScheduledRun.job == "docs_sync")
            .order_by(ScheduledRun.id)
        )
        return [tuple(r) for r in rows]


async def _pages() -> dict[str, DocPage]:
    async with SessionLocal() as db:
        return {p.path: p for p in (await db.execute(select(DocPage))).scalars()}


async def _version_count(path: str | None = None) -> int:
    async with SessionLocal() as db:
        stmt = select(func.count()).select_from(DocPageVersion)
        if path is not None:
            stmt = stmt.join(DocPage, DocPage.id == DocPageVersion.page_id).where(
                DocPage.path == path
            )
        return (await db.execute(stmt)).scalar_one()


def _expected_paths(root: Path) -> set[str]:
    return set(doc_outline.FIXED_BUNDLE.values()) | {_adr_page_path(f) for f in _adr_files(root)}


# ── The worker job ───────────────────────────────────────────────────────────


def test_docs_sync_is_the_last_registered_db_job():
    # Network jobs may follow it (Phase 11's db_schema_refresh, which reads its page's root), and
    # so may Phase 12's hourly pr_digest, a DB job that reads no doc page.
    db_jobs = [name for name, job in scheduler.JOBS.items() if job.kind == "db"]
    assert db_jobs[db_jobs.index("docs_sync") + 1 :] == ["pr_digest"]
    names = list(scheduler.JOBS)
    assert names.index("docs_sync") < names.index("db_schema_refresh")
    job = scheduler.JOBS["docs_sync"]
    assert (job.kind, job.needs) == ("db", None)


async def test_the_first_tick_syncs_and_records_the_bundle_key(bundle: Path):
    (outcome,) = await _tick()
    key = docs_service.bundle_key(bundle)
    assert (outcome.status, outcome.period_key) == ("done", key)
    assert len(key) == 12 and all(c in "0123456789abcdef" for c in key)
    assert await _runs() == [(key, "done", 1)]

    pages = await _pages()
    assert set(pages) == _expected_paths(bundle)
    assert all(p.source == "repo" and p.archived_at is None for p in pages.values())
    async with SessionLocal() as db:
        refs = set((await db.execute(select(DocPageVersion.source_ref))).scalars())
    assert refs == {key}


async def test_a_second_tick_with_the_same_files_is_a_no_op(bundle: Path):
    await _tick()
    versions = await _version_count()
    revisions = {p: page.revision for p, page in (await _pages()).items()}

    assert await _tick() == []
    assert len(await _runs()) == 1
    assert await _version_count() == versions
    assert {p: page.revision for p, page in (await _pages()).items()} == revisions


async def test_an_edited_adr_gives_a_new_key_and_one_new_version(bundle: Path):
    (first,) = await _tick()
    adr = _adr_files(bundle)[0]
    path = _adr_page_path(adr)
    before = await _version_count()
    adr.write_text(adr.read_text(encoding="utf-8") + "\n\nAn added paragraph.\n", encoding="utf-8")

    (second,) = await _tick()
    assert second.status == "done"
    assert second.period_key != first.period_key
    assert second.period_key == docs_service.bundle_key(bundle)
    assert await _version_count() == before + 1
    assert await _version_count(path) == 2
    page = (await _pages())[path]
    assert (page.current_version, page.revision) == (2, 2)
    assert [r[0] for r in await _runs()] == [first.period_key, second.period_key]


async def test_a_vanished_adr_is_archived_and_its_return_unarchives_it(bundle: Path):
    await _tick()
    adr = _adr_files(bundle)[-1]
    path = _adr_page_path(adr)
    saved = adr.read_bytes()
    adr.unlink()

    (gone,) = await _tick()
    assert gone.status == "done"
    pages = await _pages()
    assert pages[path].archived_at is not None
    assert pages[path].revision == 2
    assert [p for p, page in pages.items() if page.archived_at is not None] == [path]

    # The same bytes again give the first bundle key, whose period is already done: the worker
    # skips it (the rollback case, Pitfall 6). A release that brings the file back alongside any
    # other change syncs, and so does the CLI (deploy/README.md "Rollback and removal").
    adr.write_bytes(saved)
    assert await _tick() == []
    assert (await _pages())[path].archived_at is not None
    other = bundle / "docs/pattern-library/frontend.md"
    other.write_text(other.read_text(encoding="utf-8") + "\nA new line.\n", encoding="utf-8")
    (back,) = await _tick()
    assert back.status == "done"
    page = (await _pages())[path]
    assert page.archived_at is None
    assert (page.current_version, page.revision) == (1, 3)  # same content: no new version
    assert await _version_count(path) == 1


async def test_a_missing_fixed_file_fails_the_run_and_archives_nothing(bundle: Path):
    await _tick()
    (bundle / "docs/ARCHITECTURE.md").unlink()

    (outcome,) = await _tick()
    assert outcome.status == "failed"
    assert outcome.error is not None and "DocsBundleError" in outcome.error
    assert all(page.archived_at is None for page in (await _pages()).values())
    runs = await _runs()
    assert [(status, attempts) for _key, status, attempts in runs] == [("done", 1), ("failed", 1)]


async def test_a_missing_fixed_file_on_an_empty_tracker_creates_nothing(bundle: Path):
    (bundle / "_docs/MCP-SETUP.md").unlink()
    (outcome,) = await _tick()
    assert outcome.status == "failed"
    assert await _pages() == {}


async def test_an_empty_adr_set_next_to_repo_adr_pages_is_refused(bundle: Path):
    await _tick()
    for adr in _adr_files(bundle):
        adr.unlink()
    async with SessionLocal() as db:
        with pytest.raises(docs_service.DocsBundleError, match="no ADR file"):
            await docs_service.sync_repo_docs(db, root=bundle, source_ref="x")
        await db.rollback()
    (outcome,) = await _tick()
    assert outcome.status == "failed"
    assert all(page.archived_at is None for page in (await _pages()).values())


async def test_an_unreadable_bundle_file_is_one_recorded_failed_run(bundle: Path):
    """IN-01: a non-UTF-8 bundle file used to make the due check raise on every tick (no claim,
    no attempt cap, no `failed` row). It now gets an `unreadable-…` period whose run fails with
    the reason, once; a fixed file is a new key again."""
    target = bundle / "docs/ARCHITECTURE.md"
    good = target.read_bytes()
    target.write_bytes(b"# Broken \xff\xfe\n")
    key = docs_service.bundle_key(bundle)
    assert key.startswith("unreadable-") and len(key) <= 64
    (outcome,) = await _tick()
    assert (outcome.status, outcome.period_key) == ("failed", key)
    async with SessionLocal() as db:
        error = (
            await db.execute(select(ScheduledRun.error).where(ScheduledRun.period_key == key))
        ).scalar_one()
    assert "cannot be read" in (error or "")
    assert await _pages() == {}
    target.write_bytes(good)
    (outcome,) = await _tick()
    assert outcome.status == "done" and not outcome.period_key.startswith("unreadable-")


async def test_a_bad_adr_status_is_a_bundle_error_with_the_file_name(bundle: Path):
    """IN-06: `adr_meta`'s ValueError is a `DocsBundleError`, like every broken bundle, so the CLI
    prints the reason instead of a traceback and the worker records it."""
    adr = _adr_files(bundle)[0]
    adr.write_text(adr.read_text(encoding="utf-8").replace("status: accepted", "status: maybe", 1))
    async with SessionLocal() as db:
        with pytest.raises(docs_service.DocsBundleError, match=adr.name):
            await docs_service.sync_repo_docs(db, root=bundle, source_ref="x")
        await db.rollback()


async def test_a_duplicate_adr_number_or_a_dangling_supersede_is_a_bundle_error(bundle: Path):
    """IN-07: both used to pass the fail-closed sync silently."""
    first = _adr_files(bundle)[0]
    twin = first.with_name(first.name[:5] + "another-decision.md")
    twin.write_text(first.read_text(encoding="utf-8"), encoding="utf-8")
    async with SessionLocal() as db:
        with pytest.raises(docs_service.DocsBundleError, match="share the number"):
            await docs_service.sync_repo_docs(db, root=bundle, source_ref="x")
        await db.rollback()
    twin.unlink()
    text = first.read_text(encoding="utf-8")
    first.write_text(text.replace("status: accepted", "status: superseded by 0999", 1))
    async with SessionLocal() as db:
        with pytest.raises(docs_service.DocsBundleError, match="0999"):
            await docs_service.sync_repo_docs(db, root=bundle, source_ref="x")
        await db.rollback()
    assert await _pages() == {}


async def test_a_team_page_is_never_touched_by_the_sync(bundle: Path):
    now = datetime(2026, 11, 1, tzinfo=UTC)
    async with SessionLocal() as db:
        page = DocPage(
            path="team-notes",
            title="Team notes",
            source="team",
            kind="page",
            visibility="lead",
            spec_labels=[],
            current_version=1,
            revision=4,
            created_at=now,
            updated_at=now,
        )
        db.add(page)
        await db.flush()
        db.add(
            DocPageVersion(
                page_id=page.id,
                version=1,
                title="Team notes",
                body_md="# Team notes\n\n## Agenda\n\nThings.\n",
                visibility="lead",
                spec_labels=[],
                created_at=now,
            )
        )
        await db.commit()

    (outcome,) = await _tick()
    assert outcome.status == "done"
    team = (await _pages())["team-notes"]
    assert (team.revision, team.current_version, team.updated_at) == (4, 1, now)
    assert team.archived_at is None
    assert await _version_count("team-notes") == 1


def test_the_outline_version_is_part_of_the_key(bundle: Path, monkeypatch: pytest.MonkeyPatch):
    key = docs_service.bundle_key(bundle)
    assert docs_service.bundle_key(bundle) == key  # memoized, same answer
    monkeypatch.setattr(doc_outline, "OUTLINE_VERSION", doc_outline.OUTLINE_VERSION + 1)
    assert docs_service.bundle_key(bundle) != key


def test_the_key_follows_the_content_not_the_memo(bundle: Path):
    key = docs_service.bundle_key(bundle)
    target = bundle / "docs/pattern-library/frontend.md"
    target.write_text(target.read_text(encoding="utf-8") + "\nmore\n", encoding="utf-8")
    assert docs_service.bundle_key(bundle) != key


async def test_rebuild_team_sections_rebuilds_from_the_current_version():
    async with SessionLocal() as db:
        page = DocPage(
            path="handbook",
            title="Handbook",
            source="team",
            kind="page",
            visibility="team",
            spec_labels=[],
            current_version=1,
        )
        db.add(page)
        await db.flush()
        db.add(
            DocPageVersion(
                page_id=page.id,
                version=1,
                title="Handbook",
                body_md="# Handbook\n\n## One\n\na\n\n## Two\n\nb\n",
                visibility="team",
                spec_labels=[],
            )
        )
        await db.flush()
        assert await docs_service.rebuild_team_sections(db) == 1
        await db.commit()
        anchors = list(
            (
                await db.execute(
                    select(DocSection.anchor)
                    .where(DocSection.page_id == page.id)
                    .order_by(DocSection.position)
                )
            ).scalars()
        )
    assert "one" in anchors and "two" in anchors


async def test_the_worker_job_rebuilds_the_team_pages_sections_too(
    bundle: Path, monkeypatch: pytest.MonkeyPatch
):
    """WR-03: an OUTLINE_VERSION bump changes the bundle key, and the run then re-derives the team
    pages' sections as well (stale anchors would break search links and ticket doc links)."""
    async with SessionLocal() as db:
        page = DocPage(
            path="product/handbook",
            title="Handbook",
            source="team",
            kind="page",
            visibility="team",
            spec_labels=[],
            current_version=1,
        )
        db.add(page)
        await db.flush()
        db.add(
            DocPageVersion(
                page_id=page.id,
                version=1,
                title="Handbook",
                body_md="# Handbook\n\n## One\n\na\n",
                visibility="team",
                spec_labels=[],
            )
        )
        # A stale derived row, as an older outline algorithm would have left it.
        db.add(
            DocSection(page_id=page.id, anchor="old", heading="Old", level=2, position=0, text="")
        )
        await db.commit()
        page_id = page.id

    (outcome,) = await _tick()
    assert outcome.status == "done"

    async def _anchors() -> list[str]:
        async with SessionLocal() as db:
            rows = await db.execute(
                select(DocSection.anchor)
                .where(DocSection.page_id == page_id)
                .order_by(DocSection.position)
            )
            return list(rows.scalars())

    assert await _anchors() == ["handbook", "one"]
    async with SessionLocal() as db:
        await db.execute(
            DocSection.__table__.insert().values(
                page_id=page_id, anchor="stale", heading="Stale", level=2, position=9, text=""
            )
        )
        await db.commit()
    # Same key: nothing runs. A new outline version: a new key, and the team page is rebuilt.
    assert await _tick() == []
    monkeypatch.setattr(doc_outline, "OUTLINE_VERSION", doc_outline.OUTLINE_VERSION + 1)
    (outcome,) = await _tick()
    assert outcome.status == "done"
    assert await _anchors() == ["handbook", "one"]


# ── DOCS_SOURCE_DIR ──────────────────────────────────────────────────────────


def test_docs_source_dir_defaults_to_the_repo_root():
    assert docs_source_dir("") == REPO
    assert (docs_source_dir("") / "docs/ARCHITECTURE.md").is_file()
    assert docs_source_dir("/x") == Path("/x")


def test_docs_source_dir_reads_the_setting(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "DOCS_SOURCE_DIR", "/app/repo-docs")
    assert docs_source_dir() == Path("/app/repo-docs")
    monkeypatch.setattr(settings, "DOCS_SOURCE_DIR", "")
    assert docs_source_dir() == REPO


# ── The CLI, as the operator runs it (a subprocess on a migrated temp DB) ────


def _env(tmp_path: Path, root: Path) -> dict[str, str]:
    return {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(tmp_path),
        "ENVIRONMENT": "development",
        "JWT_SECRET": "cli-test-secret-" + "x" * 40,
        "DATABASE_URL": f"sqlite+aiosqlite:///{tmp_path / 'cli.db'}",
        "ATTACHMENTS_DIR": str(tmp_path / "attachments"),
        "GITHUB_TOKEN": "",
        "DOCS_SOURCE_DIR": str(root),
    }


def _run(tmp_path: Path, root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *args],
        cwd=API_ROOT,
        env=_env(tmp_path, root),
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_the_cli_syncs_prints_the_counts_and_refuses_a_broken_bundle(tmp_path: Path):
    root = _copy_bundle(tmp_path / "bundle")
    migrated = _run(tmp_path, root, "-m", "alembic", "upgrade", "head")
    assert migrated.returncode == 0, migrated.stdout + migrated.stderr
    key = docs_service.bundle_key(root)
    total = len(_expected_paths(root))

    first = _run(tmp_path, root, "-m", "src.cli", "docs-sync")
    assert first.returncode == 0, first.stdout + first.stderr
    assert first.stdout.strip() == (
        f"docs-sync: {total} created, 0 updated, 0 unchanged, 0 archived (bundle {key})"
    )

    again = _run(tmp_path, root, "-m", "src.cli", "docs-sync")
    assert again.returncode == 0, again.stdout + again.stderr
    assert again.stdout.strip() == (
        f"docs-sync: 0 created, 0 updated, {total} unchanged, 0 archived (bundle {key})"
    )

    (root / "docs/ARCHITECTURE.md").unlink()
    broken = _run(tmp_path, root, "-m", "src.cli", "docs-sync")
    assert broken.returncode == 1
    assert broken.stderr.startswith("docs-sync: ")
    assert "docs/ARCHITECTURE.md" in broken.stderr
    assert "Traceback" not in broken.stderr

    # IN-06: an unreadable file is the same clean exit 1, not a traceback.
    (root / "docs/ARCHITECTURE.md").write_bytes(b"# Broken \xff\n")
    unreadable = _run(tmp_path, root, "-m", "src.cli", "docs-sync")
    assert unreadable.returncode == 1, unreadable.stdout + unreadable.stderr
    assert unreadable.stderr.startswith("docs-sync: ") and "cannot be read" in unreadable.stderr
    assert "Traceback" not in unreadable.stderr
