"""WR-11: the CI `contract` job's drift check must also fail on a NEW generated file that was never
committed, not only on changes to tracked ones. Runs the step's real script in a scratch repo.

PLAT-05: the api job runs the load suite as its own step after `Tests`."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

CI = Path(__file__).resolve().parents[3] / ".github" / "workflows" / "ci.yml"

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")


def test_api_job_runs_the_load_test_after_the_tests():
    steps = yaml.safe_load(CI.read_text(encoding="utf-8"))["jobs"]["api"]["steps"]
    names = [s.get("name") for s in steps]
    assert "Load test" in names, names
    assert names.index("Tests") < names.index("Load test")
    (load,) = [s for s in steps if s.get("name") == "Load test"]
    assert load["run"].strip() == "uv run pytest -m load -q src/tests/load"
    # IN-02 (surface): the step starts a real worker subprocess; a hang must not run to the
    # 6 h job limit.
    assert 0 < load.get("timeout-minutes", 0) <= 10, load


def _drift_script() -> str:
    jobs = yaml.safe_load(CI.read_text(encoding="utf-8"))["jobs"]
    (step,) = [s for s in jobs["contract"]["steps"] if s.get("name") == "Fail on drift"]
    return step["run"]


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.email=ci@example.invalid", "-c", "user.name=ci", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    gen = tmp_path / "ui" / "src" / "shared" / "api" / "generated"
    gen.mkdir(parents=True)
    (tmp_path / "api").mkdir()
    (tmp_path / "api" / "openapi.json").write_text("{}\n")
    (gen / "trackerApi.ts").write_text("export {}\n")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "init")
    return tmp_path


def _run(repo: Path) -> int:
    return subprocess.run(
        ["bash", "-e", "-c", _drift_script()], cwd=repo, capture_output=True
    ).returncode


@needs_git
def test_clean_tree_passes(repo: Path):
    assert _run(repo) == 0


@needs_git
def test_changed_tracked_file_fails(repo: Path):
    (repo / "api" / "openapi.json").write_text('{"changed": true}\n')
    assert _run(repo) != 0


@needs_git
def test_new_untracked_generated_file_fails(repo: Path):
    gen = repo / "ui" / "src" / "shared" / "api" / "generated"
    (gen / "newTag.ts").write_text("export const x = 1\n")
    assert _run(repo) != 0
