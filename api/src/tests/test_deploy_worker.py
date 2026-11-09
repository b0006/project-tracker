"""PLAT-06 on the box: what `deploy/scripts/remote-install.sh` does for the Phase 4 topology.

- The GitHub env keys block runs for real against a temp env file (the rest of the script needs
  docker and root, so only that block is extracted between its markers): a file without the keys
  gains exactly one `GITHUB_WEBHOOK_SECRET=<64 hex>` and one `GITHUB_ORG`, a second run changes
  nothing, an existing secret is kept byte for byte (rotating it would break the live hook), and
  the generated value never reaches the script's output (T-04-45, T-04-46).
- The secret check right after it (WR-01 surface) also runs for real: an empty value or one under
  32 characters stops the deploy before the build, the snapshot or any container change, and
  the value is never printed.
- Static order (04-20 follow-up, WR-02 / IN-03 / IN-04 surface): build < pre-deploy snapshot <
  `migrate` as its own one-off step (`run --rm`, the old stack keeps serving) < `current` +
  release.env < compose up < this release's migrate container check < api health < worker
  health < the webhook fail-closed smoke < the edge site (T-04-47, T-04-50).
- No line logs, echoes or prints `openssl` output except the append into the env file.
- The Resend key check (Phase 5.1, D-16) runs for real between its markers: a missing or empty
  `RESEND_API_KEY` logs one warning and the deploy goes on; a present key logs nothing, and
  its value never reaches the output (T-05.1-05). It sits after the github secret check and
  before the build.
- The Telegram token check (Phase 6, D-26, D-13) runs for real between its markers, right after
  the Resend check: a missing or empty `TELEGRAM_BOT_TOKEN` logs one warning and the deploy goes
  on (TG-04: Telegram is never a dependency); a present token logs nothing, and its value never
  reaches the output (T-06-13).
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
CHECK_START = "# --- github secret check"
CHECK_END = "# --- end github secret check"
RESEND_START = "# --- resend key check"
RESEND_END = "# --- end resend key check"
TELEGRAM_START = "# --- telegram token check"
TELEGRAM_END = "# --- end telegram token check"

needs_tools = pytest.mark.skipif(
    shutil.which("bash") is None or shutil.which("openssl") is None,
    reason="needs bash and openssl",
)


def _script() -> str:
    return REMOTE.read_text(encoding="utf-8")


def _block(start: str = START, end: str = END) -> str:
    text = _script()
    return text[text.index(start) : text.index(end)]


def _run_block(
    env_file: Path, *, start: str = START, end: str = END
) -> subprocess.CompletedProcess:
    harness = (
        "set -euo pipefail\n"
        "log() { printf 'remote: %s\\n' \"$*\"; }\n"
        "die() { printf 'remote: ERROR: %s\\n' \"$*\" >&2; exit 1; }\n"
        f'ENV_FILE="{env_file}"\n' + _block(start, end) + "\necho CHECK-PASSED\n"
    )
    return subprocess.run(["bash", "-c", harness], capture_output=True, text=True, timeout=30)


def _run_check(env_file: Path) -> subprocess.CompletedProcess:
    return _run_block(env_file, start=CHECK_START, end=CHECK_END)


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
    # The generated secret passes the preflight check that runs right after the block.
    check = _run_check(env_file)
    assert check.returncode == 0, check.stderr

    before = env_file.read_bytes()
    second = _run_block(env_file)
    assert second.returncode == 0, second.stderr
    assert env_file.read_bytes() == before
    assert second.stdout + second.stderr == "CHECK-PASSED\n"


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
    """The keys block never rewrites a key that is there, even an empty one (the secret check
    after it is what refuses an empty value, see below)."""
    env_file = tmp_path / "ulbi-tracker.env"
    original = "GITHUB_WEBHOOK_SECRET=\nGITHUB_ORG=other-org\n"
    env_file.write_text(original, encoding="utf-8")
    r = _run_block(env_file)
    assert r.returncode == 0, r.stderr
    assert env_file.read_text(encoding="utf-8") == original


@needs_tools
def test_an_empty_secret_key_is_left_alone_but_stops_the_deploy_before_anything_changes(
    tmp_path: Path,
):
    """WR-01 (surface): the deploy smoke check needs a live receiver, so an empty secret is
    refused in the preflight, not after the old stack was replaced."""
    env_file = tmp_path / "ulbi-tracker.env"
    env_file.write_text("GITHUB_WEBHOOK_SECRET=\nGITHUB_ORG=other-org\n", encoding="utf-8")
    assert _run_block(env_file).returncode == 0  # the keys block keeps it byte for byte
    r = _run_check(env_file)
    assert r.returncode == 1
    assert "GITHUB_WEBHOOK_SECRET is empty" in r.stderr and "Nothing was changed" in r.stderr
    assert "CHECK-PASSED" not in r.stdout


@needs_tools
@pytest.mark.parametrize(
    "line",
    [
        "GITHUB_WEBHOOK_SECRET=short-but-not-empty-0123456789a",  # 31 characters
        'GITHUB_WEBHOOK_SECRET="short-but-not-empty-0123456789a"',  # quotes are not counted
        "GITHUB_WEBHOOK_SECRET=short-but-not-empty-0123456789a\r",  # a CRLF line ending
        # the last line wins, as in compose
        "GITHUB_WEBHOOK_SECRET=" + "a" * 64 + "\nGITHUB_WEBHOOK_SECRET=abc",
        # IN-07 R2: measured as compose reads it, so an inline comment or padding never counts
        "GITHUB_WEBHOOK_SECRET=short-but-not-empty  # rotated 2026-11, the old one was longer",
        "GITHUB_WEBHOOK_SECRET=short-but-not-empty-0123456789a" + " " * 8,
        "GITHUB_WEBHOOK_SECRET=" + " " * 8 + "short-but-not-empty-0123456789a",
        'GITHUB_WEBHOOK_SECRET="short-but-not-empty-0123456789a" # a comment after the quote',
        "GITHUB_WEBHOOK_SECRET='short-but-not-empty' and some text after the closing quote",
    ],
)
def test_a_short_secret_stops_the_deploy_and_is_never_printed(tmp_path: Path, line: str):
    env_file = tmp_path / "ulbi-tracker.env"
    env_file.write_text(f"JWT_SECRET=x\n{line}\nGITHUB_ORG=o\n", encoding="utf-8")
    r = _run_check(env_file)
    assert r.returncode == 1
    assert "shorter than 32 characters" in r.stderr and "Nothing was changed" in r.stderr
    out = r.stdout + r.stderr
    assert "short-but-not-empty" not in out and "abc" not in out.replace("GITHUB", "")


@needs_tools
@pytest.mark.parametrize(
    "value",
    [
        "x" * 32,
        "0123456789abcdef" * 4,
        '"' + "q" * 32 + '"',
        "'" + "s" * 40 + "'",
        # IN-07 R2: what compose keeps is what counts
        "x" * 32 + "   # rotated 2026-11",
        "  " + "y" * 32 + "  ",
        "abc#" + "z" * 28,  # a '#' with no space before it is part of the value
        '"' + "w" * 16 + " #" + "w" * 16 + '"  # quoted: the " #" inside the quotes stays',
    ],
)
def test_a_secret_of_32_or_more_characters_passes(tmp_path: Path, value: str):
    env_file = tmp_path / "ulbi-tracker.env"
    env_file.write_text(f"GITHUB_WEBHOOK_SECRET={value}\nGITHUB_ORG=o\n", encoding="utf-8")
    r = _run_check(env_file)
    assert r.returncode == 0, r.stderr
    assert r.stdout == "CHECK-PASSED\n" and r.stderr == ""


def test_the_secret_check_runs_after_the_keys_and_before_anything_changes():
    text = _script()
    check = text.index(CHECK_START)
    assert text.index(END) < check < text.index(CHECK_END) < text.index("$DC build")
    assert text.index(CHECK_END) < text.index("snapshot_db.py") < text.index("$DC run")
    block = _block(CHECK_START, CHECK_END)
    # The value is measured, never echoed, and dropped.
    for line in block.splitlines():
        if re.search(r"\b(log|echo|printf|die)\b", line):
            assert "gh_value" not in line and "gh_len" not in line, line
    assert "unset gh_value" in block


def test_the_block_runs_before_the_build_and_the_env_file_is_rechecked():
    text = _script()
    start, end = text.index(START), text.index(END)
    assert text.index('[ ! -f "$ENV_FILE" ]') < start < end < text.index("$DC build")
    assert "umask 077" in text[start:end]
    assert "grep -q '^GITHUB_WEBHOOK_SECRET='" in text[start:end]
    assert "grep -q '^GITHUB_ORG='" in text[start:end]
    recheck = text.index("must be root 0600", end)
    assert recheck < text.index("$DC build")


def test_deploy_order_migrate_first_then_current_then_up_and_checks():
    text = _script()
    migrate_run = 'RELEASE="$REL" $DC run --rm -T --no-deps migrate 2>&1'
    docs_sync = 'RELEASE="$REL" $DC run --rm -T --no-deps migrate python -m src.cli docs-sync'
    order = [
        text.index("$DC build"),
        text.index("snapshot_db.py"),
        text.index(migrate_run),
        text.index('ln -sfn "$RDIR" "$BASE/current"'),
        text.index('echo "RELEASE=$REL" >"$ENV_DIR/release.env"'),
        text.index("die_current() {"),
        text.index(docs_sync),
        text.index("$DC up -d"),
        text.index("ulbi-tracker-migrate-1"),
        text.index("ulbi-tracker-api-1"),
        text.index("ulbi-tracker-worker-1"),
        text.index("/api/v1/github/webhook"),
        text.index("install-edge-site.sh"),
    ]
    assert order == sorted(order), order
    # The migration is its own step: only one `up`, and only after the migration exited 0.
    assert text.count("$DC up -d") == 1 and text.count(migrate_run) == 1
    # MCP WR-04: every deploy syncs this release's docs bundle once. Round 2 WR-01: only after
    # `current` names this release (the DB has its schema), and before `up` replaces anything.
    assert text.count(docs_sync) == 1
    # `current` and release.env are written once, never again after the checks.
    assert text.count('ln -sfn "$RDIR" "$BASE/current"') == 1
    assert text.count('>"$ENV_DIR/release.env"') == 1


def test_a_failed_migration_dies_before_anything_is_replaced():
    text = _script()
    step = text[text.index("# --- migrate first") : text.index("# --- record the release")]
    assert "|| mig_rc=$?" in step
    assert 'if [ "$mig_rc" != 0 ]' in step
    # The tail of the captured output, not `$DC logs migrate` (that would be the previous
    # deploy's container: `run --rm` leaves none of its own).
    assert "printf '%s\\n' \"$mig_out\" | tail -n 60 >&2" in step
    assert "$DC logs" not in step
    assert "keeps serving" in step and re.search(r"^\s*die \"migrate failed", step, re.M)
    assert "$DC up" not in step and "$BASE/current" not in step


def test_a_release_without_the_dockerignore_stops_before_the_build():
    """MCP IN-06: the api build context is the release root, filtered only by .dockerignore."""
    text = _script()
    check = text.index('[ -f "$RDIR/.dockerignore" ] || die')
    assert check < text.index("$DC build") and check < text.index("snapshot_db.py")


def test_a_failed_docs_sync_dies_as_current_before_anything_is_replaced():
    """MCP WR-04: the docs sync runs on every deploy (a bundle key that was synced before never
    re-runs in the worker, e.g. a redeploy after a rollback). Round 2 WR-01: it runs after
    `current` and release.env switched (the DB is already at this release's head, so leaving
    `current` on the previous release would make its `migrate` fail on the next `$DC up`), and a
    broken bundle stops the deploy with `die_current` before `up` replaced any container."""
    text = _script()
    step = text[text.index("# --- docs sync on every deploy") : text.index("$DC up -d")]
    assert text.index("# --- record the release") < text.index("# --- docs sync on every deploy")
    assert "|| docs_rc=$?" in step and 'if [ "$docs_rc" != 0 ]' in step
    assert re.search(r'^\s*die_current "docs-sync failed', step, re.M)
    assert "keep serving" in step
    assert not re.search(r'^\s*die "', step, re.M)
    assert "$BASE/current" not in step


def test_after_up_every_failure_names_the_current_release_and_shows_logs():
    text = _script()
    after = text[text.index("$DC up -d") : text.index("# --- edge site")]
    # IN-03: a failed `up` prints the api and worker logs before it dies.
    up_fail = after[: after.index("ulbi-tracker-migrate-1")]
    assert "|| up_rc=$?" in up_fail
    assert "$DC logs --tail 60 migrate api worker >&2" in up_fail
    assert 'die_current "compose up failed' in up_fail
    # IN-04: the migrate container counts only when it comes from this release's image.
    assert "{{.Config.Image}} {{.State.Status}} {{.State.ExitCode}}" in after
    assert '"ulbi-tracker-api:$REL exited 0"' in after
    # WR-02: no bare `die` after the release was recorded; each says `current` moved.
    assert not re.search(r"(^|[|&{;]\s*)die \"", after, re.M), after
    assert "die_current" in text[: text.index("$DC up -d")]  # defined before it is used
    worker = after[after.index('die_current "api did not become healthy"') :]
    assert "ulbi-tracker-worker-1" in worker
    assert "seq 1 60" in worker and "$DC logs --tail 60 worker" in worker
    assert 'die_current "worker did not become healthy"' in worker


def test_the_webhook_smoke_expects_401_and_names_a_503_as_the_missing_secret():
    text = _script()
    smoke = text[text.index("# The public GitHub webhook") :]
    smoke = smoke[: smoke.index("esac")]
    assert "--post-data='{}'" in smoke and "Content-Type: application/json" in smoke
    assert re.search(r"^\s*401\) log ", smoke, re.M)
    assert re.search(r"^\s*503\) die_current .*GITHUB_WEBHOOK_SECRET missing", smoke, re.M)
    assert re.search(r"^\s*\*\) die_current ", smoke, re.M)


def test_no_line_prints_a_generated_secret():
    for line in _script().splitlines():
        if re.search(r"\b(log|echo|printf)\b.*openssl", line):
            assert '>>"$ENV_FILE"' in line, line
    # The generated value lives in one variable that is only ever appended to the env file.
    uses = [line for line in _script().splitlines() if "$gh_secret" in line]
    assert all('>>"$ENV_FILE"' in u or "=~" in u for u in uses), uses


README = REMOTE.parents[1] / "README.md"
COMPOSE = REMOTE.parents[1] / "compose.yml"


def test_every_readme_recipe_that_recreates_the_api_restarts_the_ui():
    """WR-03 (surface): nginx resolves `api` once at start (no resolver), so an api recreated
    alone can come back on another address and every /api and /mcp call is 502 until the ui
    restarts. Every recipe that recreates the api must restart the ui in the same line."""
    text = README.read_text(encoding="utf-8")
    recipes = re.findall(r"\$DC up -d --force-recreate api[^`\n]*", text)
    assert recipes, "the README lost its recreate recipes"
    for recipe in recipes:
        assert "&& $DC restart ui" in recipe, recipe
    assert "Recreated the api? Restart the ui." in text


def test_a_full_deploy_always_replaces_the_ui_after_the_api():
    """The deploy needs no explicit ui restart: the ui image is tagged with the release, so
    every `up` recreates it, and it starts only after the new api is healthy."""
    compose = COMPOSE.read_text(encoding="utf-8")
    ui = compose[compose.index("\n  ui:") :]
    assert "image: ulbi-tracker-ui:${RELEASE:-latest}" in ui
    assert re.search(r"depends_on:\s*\n\s*api:\s*\n\s*condition: service_healthy", ui)
    assert 'RELEASE="$REL" $DC up -d --remove-orphans' in _script()


def test_the_rollback_recipe_stops_the_worker_removes_orphans_and_moves_current_back():
    """WR-04 (surface): a rollback to a release without `migrate`/`worker` must not leave the
    newer worker running, and `current` + release.env must name the release that runs again."""
    text = README.read_text(encoding="utf-8")
    rollback = text[text.index("## Rollback and removal") : text.index("## Box contract")]
    recipe = rollback[: rollback.index("**Previous release when the failed one migrated")]
    stop = recipe.index("docker stop ulbi-tracker-worker-1")
    up = recipe.index("up -d --build --remove-orphans")
    flip = recipe.index('ln -sfn "/opt/ulbi-tracker/releases/$OLD" /opt/ulbi-tracker/current')
    assert stop < up < flip
    assert 'echo "RELEASE=$OLD" >/etc/ulbi-tracker/release.env' in recipe
    assert "up -d --build`" not in rollback  # the old command without --remove-orphans is gone


def _shell_commands(block: str) -> list[str]:
    """The commands of a fenced bash block: continuation lines joined, comments dropped."""
    start = block.index("```bash") + len("```bash")
    code = block[start : block.index("```", start)]
    joined = re.sub(r"\\\n\s*", " ", code)
    commands = (re.sub(r"(^|\s+)#.*$", "", c).strip() for c in joined.splitlines())
    return [c for c in commands if c]


def test_the_rollback_flips_current_only_when_the_older_release_came_up():
    """WR-03 (R2): `current` / release.env were switched on their own line, so a failed `up`
    of the older release still pointed them at it. The snapshot-restore item relies on
    `current` naming the failed release, and its stop must not depend on that compose file."""
    text = README.read_text(encoding="utf-8")
    rollback = text[text.index("## Rollback and removal") : text.index("## Box contract")]
    split = rollback.index("**Previous release when the failed one migrated")
    commands = _shell_commands(rollback[:split])
    [chain] = [c for c in commands if "up -d --build --remove-orphans" in c]
    up, flip = chain.index("--remove-orphans"), chain.index("ln -sfn")
    assert up < flip and "&& ln -sfn" in chain and '&& echo "RELEASE=$OLD"' in chain, chain
    assert not any("ln -sfn" in c for c in commands if c is not chain)
    restore = _shell_commands(rollback[split:])
    assert "docker stop ulbi-tracker-api-1 ulbi-tracker-worker-1" in restore
    assert not any("$DC" in c for c in commands + restore)


def _run_resend(env_file: Path) -> subprocess.CompletedProcess:
    return _run_block(env_file, start=RESEND_START, end=RESEND_END)


@needs_tools
@pytest.mark.parametrize(
    "env",
    [
        "JWT_SECRET=x\nGITHUB_ORG=o\n",  # no RESEND_API_KEY line
        "JWT_SECRET=x\nRESEND_API_KEY=\n",  # an empty value
        'RESEND_API_KEY=""\n',  # empty between quotes
        "RESEND_API_KEY=re_old_value\nRESEND_API_KEY=\n",  # the last line wins
        "RESEND_API_KEY= # later\n",  # IN-10: only a comment, which Compose reads as empty
        "RESEND_API_KEY=#later\n",
    ],
)
def test_a_missing_or_empty_resend_key_warns_once_and_the_deploy_goes_on(tmp_path: Path, env: str):
    env_file = tmp_path / "ulbi-tracker.env"
    env_file.write_text(env, encoding="utf-8")
    r = _run_resend(env_file)
    assert r.returncode == 0, r.stderr
    out = (r.stdout + r.stderr).splitlines()
    warnings = [line for line in out if "WARNING" in line]
    assert len(warnings) == 1 and "RESEND_API_KEY" in warnings[0], out
    assert out[-1] == "CHECK-PASSED"
    assert "re_old_value" not in r.stdout + r.stderr
    assert env_file.read_bytes() == env.encode()  # never written


@needs_tools
@pytest.mark.parametrize(
    "line",
    [
        "RESEND_API_KEY=re_test_value_123",
        'RESEND_API_KEY="re_test_value_123"',
        "RESEND_API_KEY=re_test_value_123\r",
    ],
)
def test_a_present_resend_key_logs_nothing_and_is_never_printed(tmp_path: Path, line: str):
    env_file = tmp_path / "ulbi-tracker.env"
    env = f"JWT_SECRET=x\n{line}\nGITHUB_ORG=o\n"
    env_file.write_text(env, encoding="utf-8")
    r = _run_resend(env_file)
    assert r.returncode == 0, r.stderr
    assert r.stdout == "CHECK-PASSED\n" and r.stderr == ""
    assert "re_test_value_123" not in r.stdout + r.stderr
    assert env_file.read_bytes() == env.encode()


def test_the_resend_check_runs_after_the_secret_check_and_before_the_build():
    text = _script()
    assert text.index(CHECK_END) < text.index(RESEND_START) < text.index(RESEND_END)
    assert text.index(RESEND_END) < text.index("$DC build")
    block = _block(RESEND_START, RESEND_END)
    # The value is tested for emptiness, never echoed, never appended, and dropped.
    for line in block.splitlines():
        if re.search(r"\b(log|echo|printf|die)\b", line):
            assert "rs_value" not in line, line
    assert "unset rs_value" in block
    assert ">>" not in block and "die " not in block


# ── Telegram token check (Phase 6, D-26, D-13, T-06-13) ─────────────────────────────────────

# An obviously fake token in the Bot API shape: digits, a colon, a secret part.
FAKE_TG_TOKEN = "123456:test-only-not-a-real-bot-token"


def _run_telegram(env_file: Path) -> subprocess.CompletedProcess:
    return _run_block(env_file, start=TELEGRAM_START, end=TELEGRAM_END)


@needs_tools
@pytest.mark.parametrize(
    "env",
    [
        "JWT_SECRET=x\nGITHUB_ORG=o\n",  # no TELEGRAM_BOT_TOKEN line
        "JWT_SECRET=x\nTELEGRAM_BOT_TOKEN=\n",  # an empty value
        'TELEGRAM_BOT_TOKEN=""\n',  # empty between double quotes
        "TELEGRAM_BOT_TOKEN=''\n",  # empty between single quotes
        f"TELEGRAM_BOT_TOKEN={FAKE_TG_TOKEN}\nTELEGRAM_BOT_TOKEN=\n",  # the last line wins
        "TELEGRAM_BOT_TOKEN= # later\n",  # only a comment, which Compose reads as empty
        "TELEGRAM_BOT_TOKEN=#later\n",
    ],
)
def test_a_missing_or_empty_telegram_token_warns_once_and_the_deploy_goes_on(
    tmp_path: Path, env: str
):
    env_file = tmp_path / "ulbi-tracker.env"
    env_file.write_text(env, encoding="utf-8")
    r = _run_telegram(env_file)
    assert r.returncode == 0, r.stderr
    out = (r.stdout + r.stderr).splitlines()
    warnings = [line for line in out if "WARNING" in line]
    assert len(warnings) == 1, out
    assert "TELEGRAM_BOT_TOKEN" in warnings[0] and 'deploy/README.md "Telegram"' in warnings[0]
    assert out[-1] == "CHECK-PASSED"
    assert FAKE_TG_TOKEN not in r.stdout + r.stderr
    assert "test-only-not-a-real-bot-token" not in r.stdout + r.stderr
    assert env_file.read_bytes() == env.encode()  # never written


@needs_tools
@pytest.mark.parametrize(
    "line",
    [
        f"TELEGRAM_BOT_TOKEN={FAKE_TG_TOKEN}",
        f'TELEGRAM_BOT_TOKEN="{FAKE_TG_TOKEN}"',
        f"TELEGRAM_BOT_TOKEN='{FAKE_TG_TOKEN}'",
        f"TELEGRAM_BOT_TOKEN={FAKE_TG_TOKEN}\r",
    ],
)
def test_a_present_telegram_token_logs_nothing_and_is_never_printed(tmp_path: Path, line: str):
    env_file = tmp_path / "ulbi-tracker.env"
    env = f"JWT_SECRET=x\n{line}\nGITHUB_ORG=o\n"
    env_file.write_text(env, encoding="utf-8")
    r = _run_telegram(env_file)
    assert r.returncode == 0, r.stderr
    assert r.stdout == "CHECK-PASSED\n" and r.stderr == ""
    assert FAKE_TG_TOKEN not in r.stdout + r.stderr
    assert env_file.read_bytes() == env.encode()


def test_the_telegram_check_runs_after_the_resend_check_and_before_the_build():
    text = _script()
    assert text.count(TELEGRAM_START) == 1 and text.count(TELEGRAM_END) == 1
    assert text.index(RESEND_END) < text.index(TELEGRAM_START) < text.index(TELEGRAM_END)
    assert text.index(TELEGRAM_END) < text.index("$DC build")
    block = _block(TELEGRAM_START, TELEGRAM_END)
    # The value is tested for emptiness, never echoed, never appended, and dropped.
    for line in block.splitlines():
        if re.search(r"\b(log|echo|printf|die)\b", line):
            assert "tg_value" not in line, line
    assert "unset tg_value tg_quote" in block and "unset tg_set" in block
    assert ">>" not in block and "die " not in block
