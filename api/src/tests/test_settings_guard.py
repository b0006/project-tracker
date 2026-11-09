"""SEC-05 / D-26: with ENVIRONMENT=production, unsafe defaults are refused at every entry point.

Each case runs in a subprocess with a clean environment, because `settings` is built once at
import time and the suite itself runs in development mode. The guard lives in the Settings model,
so importing the config (as the api, alembic's env.py, the CLI and the MCP server all do) is
enough to fail closed.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

API_ROOT = Path(__file__).resolve().parents[2]
DEV_SECRET = "dev-insecure-change-me"
LONG_SECRET = "s3cr3t-" + "x" * 57  # 64 characters
SHORT_SECRET = "y" * 31


def _run(args: list[str], tmp_path: Path, **env: str) -> subprocess.CompletedProcess[str]:
    clean = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(tmp_path),
        # Never fall back to a developer's DB or attachments if a case forgets to set them.
        "DATABASE_URL": f"sqlite+aiosqlite:///{tmp_path / 'unused.db'}",
        "ATTACHMENTS_DIR": str(tmp_path / "attachments"),
        **env,
    }
    return subprocess.run(
        [sys.executable, *args],
        cwd=API_ROOT,
        env=clean,
        capture_output=True,
        text=True,
        timeout=60,
    )


def _import_config(tmp_path: Path, **env: str) -> subprocess.CompletedProcess[str]:
    return _run(["-c", "import src.core.config"], tmp_path, **env)


def test_production_refuses_the_default_secret(tmp_path):
    r = _import_config(tmp_path, ENVIRONMENT="production", JWT_SECRET=DEV_SECRET)
    assert r.returncode != 0
    assert "JWT_SECRET" in r.stderr
    assert DEV_SECRET not in r.stderr  # the error never echoes the value


def test_production_refuses_a_short_secret(tmp_path):
    r = _import_config(tmp_path, ENVIRONMENT="production", JWT_SECRET=SHORT_SECRET)
    assert r.returncode != 0
    assert "JWT_SECRET" in r.stderr
    assert SHORT_SECRET not in r.stderr


def test_production_accepts_a_long_secret(tmp_path):
    r = _import_config(tmp_path, ENVIRONMENT="production", JWT_SECRET=LONG_SECRET)
    assert r.returncode == 0, r.stderr


def test_development_keeps_the_default_secret(tmp_path):
    r = _import_config(tmp_path, ENVIRONMENT="development", JWT_SECRET=DEV_SECRET)
    assert r.returncode == 0, r.stderr
    r = _import_config(tmp_path)  # ENVIRONMENT unset: development is the default
    assert r.returncode == 0, r.stderr


def test_unknown_environment_is_rejected(tmp_path):
    r = _import_config(tmp_path, ENVIRONMENT="prod", JWT_SECRET=LONG_SECRET)
    assert r.returncode != 0
    assert "ENVIRONMENT" in r.stderr


def test_seed_refuses_in_production_without_touching_the_db(tmp_path):
    db = tmp_path / "never-created.db"
    r = _run(
        ["-m", "src.cli", "seed"],
        tmp_path,
        ENVIRONMENT="production",
        JWT_SECRET=LONG_SECRET,
        DATABASE_URL=f"sqlite+aiosqlite:///{db}",
    )
    assert r.returncode == 1, (r.stdout, r.stderr)
    assert "refuses" in r.stdout
    assert not db.exists()
    assert not list(tmp_path.glob("never-created.db*"))


def test_alembic_fails_closed_in_production(tmp_path):
    db = tmp_path / "alembic.db"
    r = _run(
        ["-m", "alembic", "current"],
        tmp_path,
        ENVIRONMENT="production",
        JWT_SECRET=DEV_SECRET,
        DATABASE_URL=f"sqlite+aiosqlite:///{db}",
    )
    assert r.returncode != 0
    assert "JWT_SECRET" in r.stderr
    assert not db.exists()


# ── GITHUB_WEBHOOK_SECRET (D-08) ───────────────────────────────────────────────

SHORT_WEBHOOK_SECRET = "w" * 31


def _guard_message(stderr: str) -> str:
    """The validation error text only: a traceback's paths and line numbers can hold any digit."""
    lines = stderr.splitlines()
    start = next(i for i, line in enumerate(lines) if "validation error" in line)
    return "\n".join(line for line in lines[start:] if "errors.pydantic.dev" not in line)


def test_production_refuses_a_short_webhook_secret(tmp_path):
    r = _import_config(
        tmp_path,
        ENVIRONMENT="production",
        JWT_SECRET=LONG_SECRET,
        GITHUB_WEBHOOK_SECRET=SHORT_WEBHOOK_SECRET,
    )
    assert r.returncode != 0
    assert "GITHUB_WEBHOOK_SECRET" in r.stderr
    assert SHORT_WEBHOOK_SECRET not in r.stderr  # never the value
    assert "31" not in _guard_message(r.stderr)  # nor its length


def test_production_accepts_a_32_character_webhook_secret(tmp_path):
    r = _import_config(
        tmp_path, ENVIRONMENT="production", JWT_SECRET=LONG_SECRET, GITHUB_WEBHOOK_SECRET="w" * 32
    )
    assert r.returncode == 0, r.stderr


def test_production_accepts_no_webhook_secret(tmp_path):
    # Empty is allowed: the receiver then refuses every delivery (503 webhook_disabled).
    r = _import_config(
        tmp_path, ENVIRONMENT="production", JWT_SECRET=LONG_SECRET, GITHUB_WEBHOOK_SECRET=""
    )
    assert r.returncode == 0, r.stderr


def test_development_accepts_a_short_webhook_secret(tmp_path):
    r = _import_config(tmp_path, GITHUB_WEBHOOK_SECRET=SHORT_WEBHOOK_SECRET)
    assert r.returncode == 0, r.stderr


# ── EMAIL_BACKEND (Phase 5.1, D-14, A10) ───────────────────────────────────────────────────

FAKE_RESEND_KEY = "re_test_only_not_real"


def test_production_refuses_the_console_email_backend(tmp_path):
    r = _import_config(
        tmp_path,
        ENVIRONMENT="production",
        JWT_SECRET=LONG_SECRET,
        EMAIL_BACKEND="console",
        RESEND_API_KEY=FAKE_RESEND_KEY,
    )
    assert r.returncode != 0
    assert "EMAIL_BACKEND=console is refused" in r.stderr
    assert FAKE_RESEND_KEY not in r.stderr  # never the key


def test_production_starts_without_a_resend_key(tmp_path):
    r = _run(
        ["-c", "from src.core.config import settings; print(settings.email_backend)"],
        tmp_path,
        ENVIRONMENT="production",
        JWT_SECRET=LONG_SECRET,
    )
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "disabled"


def test_production_with_a_resend_key_sends_through_resend(tmp_path):
    r = _run(
        ["-c", "from src.core.config import settings; print(settings.email_backend)"],
        tmp_path,
        ENVIRONMENT="production",
        JWT_SECRET=LONG_SECRET,
        RESEND_API_KEY=FAKE_RESEND_KEY,
    )
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "resend"
    assert FAKE_RESEND_KEY not in r.stdout + r.stderr


def test_development_allows_the_console_email_backend(tmp_path):
    r = _import_config(tmp_path, EMAIL_BACKEND="console")
    assert r.returncode == 0, r.stderr


# ── Telegram (Phase 6, D-26, A11, A22, A28) ────────────────────────────────────────────────

FAKE_BOT_TOKEN = "123456:test-only-not-a-real-bot-token"
_PRINT_TELEGRAM = (
    "from src.core.config import settings as s; "
    "print(s.telegram_enabled, repr(s.TELEGRAM_QUIET_HOURS), "
    "int(s.TELEGRAM_DM_MAX_AGE.total_seconds()))"
)


def test_production_starts_without_a_telegram_token(tmp_path):
    r = _run(["-c", _PRINT_TELEGRAM], tmp_path, ENVIRONMENT="production", JWT_SECRET=LONG_SECRET)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "False '22-09' 21600"


def test_a_telegram_token_turns_telegram_on_and_is_never_printed(tmp_path):
    r = _run(
        ["-c", _PRINT_TELEGRAM],
        tmp_path,
        ENVIRONMENT="production",
        JWT_SECRET=LONG_SECRET,
        TELEGRAM_BOT_TOKEN=FAKE_BOT_TOKEN,
    )
    assert r.returncode == 0, r.stderr
    assert r.stdout.split()[0] == "True"
    assert FAKE_BOT_TOKEN not in r.stdout + r.stderr


def test_a_blank_telegram_token_keeps_telegram_off(tmp_path):
    r = _run(["-c", _PRINT_TELEGRAM], tmp_path, TELEGRAM_BOT_TOKEN="   ")
    assert r.returncode == 0, r.stderr
    assert r.stdout.split()[0] == "False"


def test_telegram_quiet_hours_accept_hour_ranges_and_empty(tmp_path):
    for value, shown in (("22-09", "'22-09'"), ("9-18", "'9-18'"), ("", "''")):
        r = _run(["-c", _PRINT_TELEGRAM], tmp_path, TELEGRAM_QUIET_HOURS=value)
        assert r.returncode == 0, (value, r.stderr)
        assert r.stdout.split()[1] == shown, value


def test_malformed_telegram_quiet_hours_refuse_to_start(tmp_path):
    for value in ("25-09", "22-22", "22:00-09:00", "night"):
        r = _import_config(tmp_path, TELEGRAM_QUIET_HOURS=value)
        assert r.returncode != 0, value
        assert "TELEGRAM_QUIET_HOURS must look like 22-09" in r.stderr, value


def test_telegram_text_budget_above_the_telegram_limit_refuses_to_start(tmp_path):
    r = _import_config(tmp_path, TELEGRAM_TEXT_BUDGET="5000")
    assert r.returncode != 0
    assert "TELEGRAM_TEXT_BUDGET" in r.stderr


def test_telegram_dm_max_age_takes_seconds_or_iso_8601(tmp_path):
    for value, seconds in (("3600", "3600"), ("PT2H", "7200")):
        r = _run(["-c", _PRINT_TELEGRAM], tmp_path, TELEGRAM_DM_MAX_AGE=value)
        assert r.returncode == 0, (value, r.stderr)
        assert r.stdout.split()[2] == seconds, value


def test_a_non_positive_telegram_dm_max_age_refuses_to_start(tmp_path):
    for value in ("0", "-PT1H"):
        r = _import_config(tmp_path, TELEGRAM_DM_MAX_AGE=value)
        assert r.returncode != 0, value
        assert "TELEGRAM_DM_MAX_AGE" in r.stderr, value


# ── TELEGRAM_API_BASE (Phase 6, A27, T-06-12) ──────────────────────────────────────────────

_REFUSED_TELEGRAM_BASES = ("https://evil.example", "http://api.telegram.org")


def test_production_refuses_a_foreign_telegram_api_base(tmp_path):
    for base in _REFUSED_TELEGRAM_BASES:
        r = _import_config(
            tmp_path,
            ENVIRONMENT="production",
            JWT_SECRET=LONG_SECRET,
            TELEGRAM_BOT_TOKEN=FAKE_BOT_TOKEN,
            TELEGRAM_API_BASE=base,
        )
        assert r.returncode != 0, base
        message = _guard_message(r.stderr)
        assert (
            "TELEGRAM_API_BASE must be https://api.telegram.org when ENVIRONMENT=production"
            in message
        ), base
        # Neither the token nor the refused base: only the setting name and the one allowed root.
        assert FAKE_BOT_TOKEN not in r.stdout + r.stderr, base
        assert "evil.example" not in r.stdout + r.stderr, base
        assert "http://api.telegram.org" not in message, base


def test_production_accepts_the_telegram_api_base_with_or_without_a_trailing_slash(tmp_path):
    for base in ("https://api.telegram.org", "https://api.telegram.org/"):
        r = _import_config(
            tmp_path,
            ENVIRONMENT="production",
            JWT_SECRET=LONG_SECRET,
            TELEGRAM_BOT_TOKEN=FAKE_BOT_TOKEN,
            TELEGRAM_API_BASE=base,
        )
        assert r.returncode == 0, (base, r.stderr)


def test_production_accepts_the_default_telegram_api_base_and_an_empty_token(tmp_path):
    # Telegram is optional (TG-04): an empty token never stops production.
    r = _run(
        ["-c", _PRINT_TELEGRAM],
        tmp_path,
        ENVIRONMENT="production",
        JWT_SECRET=LONG_SECRET,
        TELEGRAM_BOT_TOKEN="",
    )
    assert r.returncode == 0, r.stderr
    assert r.stdout.split()[0] == "False"


def test_development_keeps_the_telegram_api_base_seam(tmp_path):
    # Tests and dev point the client at the fake Bot API: only production refuses it.
    r = _import_config(tmp_path, TELEGRAM_API_BASE="http://127.0.0.1:9")
    assert r.returncode == 0, r.stderr


# ── the step budgets under the heartbeat (outbox WR-07) ─────────────────────────────────────


def test_the_default_step_budgets_leave_room_under_the_heartbeat():
    from src.core.config import STEP_BUDGETS_MAX_SECONDS, Settings
    from src.integrations.telegram_client import TIMEOUT_SECONDS
    from src.worker.health import HEARTBEAT_MAX_AGE_SECONDS

    fields = Settings.model_fields
    mail = fields["OUTBOX_STEP_DEADLINE_SECONDS"].default
    telegram = fields["TELEGRAM_STEP_DEADLINE_SECONDS"].default
    tick = fields["WORKER_TICK_SECONDS"].default
    assert mail + telegram <= STEP_BUDGETS_MAX_SECONDS
    # The mail step overruns its deadline by at most one send; the Telegram step does not.
    assert STEP_BUDGETS_MAX_SECONDS + TIMEOUT_SECONDS + tick < HEARTBEAT_MAX_AGE_SECONDS


def test_step_budgets_above_the_heartbeat_room_refuse_to_start(tmp_path):
    for env in (
        {"OUTBOX_STEP_DEADLINE_SECONDS": "26"},  # with the default Telegram 15 s: 41
        {"TELEGRAM_STEP_DEADLINE_SECONDS": "28", "OUTBOX_STEP_DEADLINE_SECONDS": "20"},
    ):
        r = _import_config(tmp_path, **env)
        assert r.returncode != 0, env
        assert "plus TELEGRAM_STEP_DEADLINE_SECONDS must be at most 40" in r.stderr, env
    # R2-IN-02: the mail field's own bound is the sum rule's (40 - the Telegram 12 s minimum),
    # so the error names the bound that really holds.
    r = _import_config(tmp_path, OUTBOX_STEP_DEADLINE_SECONDS="30")
    assert r.returncode != 0
    assert "OUTBOX_STEP_DEADLINE_SECONDS" in r.stderr and "28" in r.stderr
    from src.core.config import STEP_BUDGETS_MAX_SECONDS, Settings

    fields = Settings.model_fields
    le = {
        name: next(m.le for m in fields[name].metadata if getattr(m, "le", None) is not None)
        for name in ("OUTBOX_STEP_DEADLINE_SECONDS", "TELEGRAM_STEP_DEADLINE_SECONDS")
    }
    ge = next(
        m.ge
        for m in fields["TELEGRAM_STEP_DEADLINE_SECONDS"].metadata
        if getattr(m, "ge", None) is not None
    )
    assert le["OUTBOX_STEP_DEADLINE_SECONDS"] == STEP_BUDGETS_MAX_SECONDS - ge
    # A Telegram budget below one whole send plus the poll would never send anything.
    r = _import_config(tmp_path, TELEGRAM_STEP_DEADLINE_SECONDS="5")
    assert r.returncode != 0
    assert "TELEGRAM_STEP_DEADLINE_SECONDS" in r.stderr
    r = _import_config(
        tmp_path, TELEGRAM_STEP_DEADLINE_SECONDS="25", OUTBOX_STEP_DEADLINE_SECONDS="15"
    )
    assert r.returncode == 0, r.stderr


# ── a blank optional Telegram key is its default (deploy WR-05, IN-09) ─────────────────────

_BLANKABLE_TELEGRAM_KEYS = (
    "TELEGRAM_API_BASE",
    "TELEGRAM_DM_MIN_INTERVAL_SECONDS",
    "TELEGRAM_DM_MAX_AGE",
    "TELEGRAM_SENDS_PER_TICK",
    "TELEGRAM_STEP_DEADLINE_SECONDS",
    "TELEGRAM_TEXT_BUDGET",
)
_PRINT_TUNING = (
    "from src.core.config import settings as s; "
    "print(s.TELEGRAM_API_BASE, s.TELEGRAM_DM_MIN_INTERVAL_SECONDS, "
    "int(s.TELEGRAM_DM_MAX_AGE.total_seconds()), s.TELEGRAM_SENDS_PER_TICK, "
    "s.TELEGRAM_STEP_DEADLINE_SECONDS, s.TELEGRAM_TEXT_BUDGET, repr(s.TELEGRAM_QUIET_HOURS))"
)


def test_blank_telegram_tuning_keys_take_their_defaults_in_production(tmp_path):
    """`KEY=` uncommented from .env.example as written never stops the stack."""
    blanks = {key: "" for key in _BLANKABLE_TELEGRAM_KEYS} | {"TELEGRAM_QUIET_HOURS": "  "}
    r = _run(
        ["-c", _PRINT_TUNING],
        tmp_path,
        ENVIRONMENT="production",
        JWT_SECRET=LONG_SECRET,
        TELEGRAM_BOT_TOKEN=FAKE_BOT_TOKEN,
        **blanks,
    )
    assert r.returncode == 0, r.stderr
    # A blank TELEGRAM_QUIET_HOURS keeps its documented meaning: quiet hours off.
    assert r.stdout.split() == [
        "https://api.telegram.org",
        "60",
        "21600",
        "10",
        "15.0",
        "4000",
        "''",
    ]
    for key in _BLANKABLE_TELEGRAM_KEYS:  # each one alone, with spaces
        r = _run(["-c", _PRINT_TUNING], tmp_path, **{key: "   "})
        assert r.returncode == 0, (key, r.stderr)
