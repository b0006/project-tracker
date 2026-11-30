"""The compose topology (PLAT-06; D-01, D-02; edge 16): a one-shot `migrate` runs before the api
and exactly one `worker` start, all three from the api image with the same env and `/data`.

Parsed with PyYAML, whose safe loader resolves the `<<: *api-base` merge keys like compose does.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
PROD = ROOT / "deploy" / "compose.yml"
DEV = ROOT / "docker-compose.dev.yml"

SHARED = ("image", "env_file", "environment", "volumes", "security_opt", "logging")


def _services(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["services"]


def _command(service: dict) -> str:
    cmd = service.get("command", "")
    return " ".join(cmd) if isinstance(cmd, list) else str(cmd)


def test_prod_services():
    assert set(_services(PROD)) == {"migrate", "api", "worker", "ui"}


def test_migrate_is_a_one_shot_alembic_upgrade():
    migrate = _services(PROD)["migrate"]
    assert migrate["command"] == ["alembic", "upgrade", "head"]
    assert migrate["restart"] == "no"
    assert "ports" not in migrate
    assert "healthcheck" not in migrate


def test_api_and_worker_wait_for_a_successful_migration():
    services = _services(PROD)
    for name in ("api", "worker"):
        assert services[name]["depends_on"] == {
            "migrate": {"condition": "service_completed_successfully"}
        }, name


def test_api_no_longer_migrates_and_runs_one_uvicorn_worker():
    api = _services(PROD)["api"]
    command = api["command"]
    assert isinstance(command, list), "exec form, so uvicorn is PID 1 and gets SIGTERM"
    assert command[:2] == ["uvicorn", "src.main:app"]
    assert command[command.index("--workers") + 1] == "1"
    assert "alembic" not in _command(api)
    assert api["build"] == {"context": "..", "dockerfile": "api/Dockerfile"}
    assert api["healthcheck"]["test"][:2] == ["CMD", "curl"]


def test_exactly_one_worker_with_a_heartbeat_healthcheck():
    worker = _services(PROD)["worker"]
    assert worker["command"] == ["python", "-m", "src.worker"]  # exec form: Python is PID 1
    assert worker["restart"] == "unless-stopped"
    assert worker["stop_grace_period"] == "30s"
    assert "ports" not in worker
    assert "deploy" not in worker and "scale" not in worker
    assert worker["healthcheck"]["test"] == ["CMD", "python", "-m", "src.worker.health"]
    assert worker["healthcheck"]["interval"] == "30s"
    assert worker["healthcheck"]["start_period"] == "30s"
    text = PROD.read_text(encoding="utf-8")
    assert "replicas" not in text and "scale:" not in text


def test_the_api_image_services_share_image_env_and_data():
    services = _services(PROD)
    api = services["api"]
    assert api["image"] == "ulbi-tracker-api:${RELEASE:-latest}"
    assert api["environment"]["ENVIRONMENT"] == "production"
    assert any(v["target"] == "/data" for v in api["volumes"])
    for name in ("migrate", "worker"):
        for key in SHARED:
            assert services[name][key] == api[key], (name, key)
        # The image comes from the api's build; never pulled from a registry.
        assert services[name]["pull_policy"] == "never"
        assert "build" not in services[name]


def test_ui_is_unchanged():
    ui = _services(PROD)["ui"]
    assert ui["depends_on"] == {"api": {"condition": "service_healthy"}}
    assert ui["networks"]["edge"]["aliases"] == ["tracker-web", "ulbi-web"]


def test_dev_compose_has_migrate_and_worker_and_the_api_no_longer_migrates():
    services = _services(DEV)
    assert {"migrate", "worker"} <= set(services)
    assert "alembic" not in _command(services["api"])
    assert services["api"]["depends_on"] == {
        "migrate": {"condition": "service_completed_successfully"}
    }
    assert "alembic upgrade head" in _command(services["migrate"])
    assert services["worker"]["command"] == ["python", "-m", "src.worker"]
    assert "--reload" not in _command(services["worker"])
    assert services["worker"]["depends_on"] == {
        "migrate": {"condition": "service_completed_successfully"}
    }


def test_env_example_names_the_worker_settings_without_values():
    lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    for key in ("WORKER_TICK_SECONDS", "WORKER_HEARTBEAT_PATH"):
        (line,) = [ln for ln in lines if ln.lstrip("# ").startswith(f"{key}=")]
        assert line.split("=", 1)[1] == "", line


def test_env_example_names_the_email_settings_without_values():
    """Phase 5.1 (D-14, D-26, T-05.1-69): the three email keys are named once each, commented or
    not, and never carry a value, so no Resend key can ever land in the example file."""
    lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    for key in ("RESEND_API_KEY", "EMAIL_FROM", "EMAIL_BACKEND"):
        (line,) = [ln for ln in lines if ln.lstrip("# ").startswith(f"{key}=")]
        assert line.split("=", 1)[1] == "", line
    assert "RESEND_API_KEY=" in lines, "RESEND_API_KEY stays an uncommented, empty line"


TELEGRAM_OPTIONAL_KEYS = (
    "TELEGRAM_API_BASE",
    "TELEGRAM_QUIET_HOURS",
    "TELEGRAM_DM_MIN_INTERVAL_SECONDS",
    "TELEGRAM_DM_MAX_AGE",
    "TELEGRAM_SENDS_PER_TICK",
    "TELEGRAM_STEP_DEADLINE_SECONDS",
    "TELEGRAM_TEXT_BUDGET",
)


def test_env_example_names_the_telegram_settings_without_values():
    """Phase 6 (D-26, T-06-13): the bot token is one uncommented, empty line and every other
    Telegram key one commented, empty line, so a new box's env file names them all and no token
    or value can ever land in the example file."""
    lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    # Every line that sets a TELEGRAM_ key, commented or not (prose comments set nothing).
    named = [ln for ln in lines if re.match(r"(# )?TELEGRAM_[A-Z_]*=", ln)]
    assert [ln for ln in named if ln.startswith("TELEGRAM_BOT_TOKEN=")] == ["TELEGRAM_BOT_TOKEN="]
    for key in TELEGRAM_OPTIONAL_KEYS:
        assert [ln for ln in named if ln.lstrip("# ").startswith(f"{key}=")] == [f"# {key}="], key
    # Nothing else under the TELEGRAM_ prefix, and never a value.
    assert len(named) == 1 + len(TELEGRAM_OPTIONAL_KEYS), named
    assert all(ln.split("=", 1)[1] == "" for ln in named), named
