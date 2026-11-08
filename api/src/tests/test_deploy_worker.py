"""PLAT-06 on the box: what `deploy/scripts/remote-install.sh` does for the Phase 4 topology.

- The GitHub env keys block runs for real against a temp env file (the rest of the script needs
  docker and root, so only that block is extracted between its markers): a file without the keys
  gains exactly one `GITHUB_WEBHOOK_SECRET=<64 hex>` and one `GITHUB_ORG`, a second run changes
  nothing, an existing secret is kept byte for byte (rotating it would break the live hook), and
  the generated value never reaches the script's output (T-04-45, T-04-46).
- Static order: build < pre-deploy snapshot < compose up < migrate exit check < api health <
  worker health < the webhook fail-closed smoke (T-04-47, T-04-50).
- No line logs, echoes or prints `openssl` output except the append into the env file.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

REMOTE = Path(__file__).resolve().parents[3] / "deploy" / "scripts" / "remote-install.sh"
START = "# --- github env keys"
END = "# --- end github env keys"

needs_tools = pytest.mark.skipif(
    shutil.which("bash") is None or shutil.which("openssl") is None,
    reason="needs bash and openssl",
)


def _script() -> str:
    return REMOTE.read_text(encoding="utf-8")


def _block() -> str:
    text = _script()
    return text[text.index(START) : text.index(END)]


def _run_block(env_file: Path) -> subprocess.CompletedProcess:
    harness = (
        "set -euo pipefail\n"
        "log() { printf 'remote: %s\\n' \"$*\"; }\n"
        "die() { printf 'remote: ERROR: %s\\n' \"$*\" >&2; exit 1; }\n"
        f'ENV_FILE="{env_file}"\n' + _block()
    )
    return subprocess.run(["bash", "-c", harness], capture_output=True, text=True, timeout=30)


def _lines(env_file: Path, key: str) -> list[str]:
    return [
        line
        for line in env_file.read_text(encoding="utf-8").splitlines()
        if line.startswith(f"{key}=")
    ]


@needs_tools
def test_bash_syntax():
    subprocess.run(["bash", "-n", str(REMOTE)], check=True)


@needs_tools
def test_missing_keys_are_added_once_and_the_secret_is_never_printed(tmp_path: Path):
    env_file = tmp_path / "ulbi-tracker.env"
    env_file.write_text("JWT_SECRET=x\nCOOKIE_SECURE=true", encoding="utf-8")  # no final newline

    first = _run_block(env_file)
    assert first.returncode == 0, first.stderr
    (secret_line,) = _lines(env_file, "GITHUB_WEBHOOK_SECRET")
    secret = secret_line.split("=", 1)[1]
    assert re.fullmatch(r"[0-9a-f]{64}", secret)
    assert _lines(env_file, "GITHUB_ORG") == ["GITHUB_ORG=ulbi-project-group-12"]
    assert _lines(env_file, "COOKIE_SECURE") == ["COOKIE_SECURE=true"]  # not glued to a new key
    out = first.stdout + first.stderr
    assert secret not in out
    assert "added GITHUB_WEBHOOK_SECRET" in out and "added GITHUB_ORG" in out

    before = env_file.read_bytes()
    second = _run_block(env_file)
    assert second.returncode == 0, second.stderr
    assert env_file.read_bytes() == before
    assert second.stdout + second.stderr == ""


@needs_tools
def test_an_existing_secret_is_kept_byte_for_byte(tmp_path: Path):
    env_file = tmp_path / "ulbi-tracker.env"
    original = "JWT_SECRET=x\nGITHUB_WEBHOOK_SECRET=keep-me-exactly-as-it-is-0123456789abcdef\n"
    env_file.write_text(original, encoding="utf-8")

    r = _run_block(env_file)
    assert r.returncode == 0, r.stderr
    text = env_file.read_text(encoding="utf-8")
    assert text.startswith(original)  # untouched; only GITHUB_ORG was appended
    assert text[len(original) :] == "GITHUB_ORG=ulbi-project-group-12\n"
    assert "GITHUB_WEBHOOK_SECRET" not in r.stdout + r.stderr
    assert "keep-me" not in r.stdout + r.stderr


@needs_tools
def test_an_empty_secret_key_is_left_alone(tmp_path: Path):
    """An explicitly empty key (the lead turned the receiver off) is the lead's choice."""
    env_file = tmp_path / "ulbi-tracker.env"
    original = "GITHUB_WEBHOOK_SECRET=\nGITHUB_ORG=other-org\n"
    env_file.write_text(original, encoding="utf-8")
    r = _run_block(env_file)
    assert r.returncode == 0, r.stderr
    assert env_file.read_text(encoding="utf-8") == original


def test_the_block_runs_before_the_build_and_the_env_file_is_rechecked():
    text = _script()
    start, end = text.index(START), text.index(END)
    assert text.index('[ ! -f "$ENV_FILE" ]') < start < end < text.index("$DC build")
    assert "umask 077" in text[start:end]
    assert "grep -q '^GITHUB_WEBHOOK_SECRET='" in text[start:end]
    assert "grep -q '^GITHUB_ORG='" in text[start:end]
    recheck = text.index("must be root 0600", end)
    assert recheck < text.index("$DC build")


def test_deploy_order_migrate_check_health_waits_and_webhook_smoke():
    text = _script()
    order = [
        text.index("$DC build"),
        text.index("snapshot_db.py"),
        text.index("$DC up -d"),
        text.index("ulbi-tracker-migrate-1"),
        text.index("ulbi-tracker-api-1"),
        text.index("ulbi-tracker-worker-1"),
        text.index("/api/v1/github/webhook"),
    ]
    assert order == sorted(order), order
    # A failed migration stops the deploy with the migrate logs; compose up's own failure is
    # caught so the logs can be shown.
    assert "|| up_rc=$?" in text
    migrate = text[text.index("ulbi-tracker-migrate-1") : text.index("ulbi-tracker-api-1")]
    assert '"exited 0"' in migrate and "$DC logs --tail 60 migrate" in migrate
    assert "die " in migrate
    worker = text[
        text.index('die "api did not become healthy"') : text.index("/api/v1/github/webhook")
    ]
    assert "ulbi-tracker-worker-1" in worker
    assert "seq 1 60" in worker and "$DC logs --tail 60 worker" in worker
    assert 'die "worker did not become healthy"' in worker


def test_the_webhook_smoke_expects_401_and_names_a_503_as_the_missing_secret():
    text = _script()
    smoke = text[text.index("# The public GitHub webhook") :]
    smoke = smoke[: smoke.index("esac")]
    assert "--post-data='{}'" in smoke and "Content-Type: application/json" in smoke
    assert re.search(r"^\s*401\) log ", smoke, re.M)
    assert re.search(r"^\s*503\) die .*GITHUB_WEBHOOK_SECRET missing", smoke, re.M)
    assert re.search(r"^\s*\*\) die ", smoke, re.M)


def test_no_line_prints_a_generated_secret():
    for line in _script().splitlines():
        if re.search(r"\b(log|echo|printf)\b.*openssl", line):
            assert '>>"$ENV_FILE"' in line, line
    # The generated value lives in one variable that is only ever appended to the env file.
    uses = [line for line in _script().splitlines() if "$gh_secret" in line]
    assert all('>>"$ENV_FILE"' in u or "=~" in u for u in uses), uses
