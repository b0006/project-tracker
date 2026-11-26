#!/usr/bin/env bash
# Phase 12 UAT smoke (plan 12-07, PRD-05, D-11, D-18): the PR digest end to end on throwaway data,
# through the real migrations, the real CLI, the real worker tick and the real Telegram send step,
# on the fake Bot API, with no network call.
#
# - Everything lives in a `mktemp -d` directory that a trap removes; the developer's own DB,
#   attachments and `.env` values are never touched (the variables below override them, and the
#   script never reads `.env`).
# - Fake mode (the default): TELEGRAM_BOT_TOKEN is the test suite's fake token, and the driver's
#   client talks to the in-process fake Bot API (`src/tests/telegram_helpers.py`), so nothing leaves
#   the machine. GITHUB_TOKEN, RESEND_API_KEY and DB_SCHEMA_REPO are empty: no job reaches GitHub
#   or Resend. Quiet hours are off, so the smoke never depends on the time of day.
# - Real mode (`--real`, only with PR_DIGEST_REAL_YES=yes, the lead's yes, D-11): the token is NOT
#   set here, so the settings read the lead's DEV bot token from the local `api/.env` (never the
#   production bot; this script never reads or prints it). PR_DIGEST_ENABLED=false keeps the hourly
#   job out of the ticks; the driver queues the one digest itself. See 12-uat-runbook.md.
#
# Run from anywhere in the repo:  bash .planning/phases/12-pr-digest/12-uat-smoke.sh
# Last line on success:           uat smoke: ok
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
API="$ROOT/api"
DRIVER="$ROOT/.planning/phases/12-pr-digest/12-uat-smoke.py"

MODE="fake"
if [ "${1:-}" = "--real" ]; then
  MODE="real"
elif [ -n "${1:-}" ]; then
  echo "usage: $0 [--real]" >&2
  exit 2
fi

# The yes guard, before anything else runs (the driver checks it again).
if [ "$MODE" = "real" ] && [ "${PR_DIGEST_REAL_YES:-}" != "yes" ]; then
  echo "uat smoke: refused: --real sends a real Telegram message and needs the lead's yes" >&2
  echo "  (PR_DIGEST_REAL_YES=yes, the dev bot token in api/.env; see 12-uat-runbook.md)" >&2
  exit 2
fi

T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT

export DATABASE_URL="sqlite+aiosqlite:///$T/uat.db"
export ATTACHMENTS_DIR="$T/att"
export WORKER_HEARTBEAT_PATH="$T/worker.heartbeat"
export JWT_SECRET="uat-smoke-dev-only-not-a-secret-xxxxxxxxxxxxxxxx"
export ENVIRONMENT="development"
export GITHUB_TOKEN=""
export GITHUB_ORG="ulbi-project-group-12"
export RESEND_API_KEY=""
export EMAIL_BACKEND="disabled"
export DB_SCHEMA_REPO=""
export TELEGRAM_QUIET_HOURS=""
export TELEGRAM_DM_MIN_INTERVAL_SECONDS="60"
if [ "$MODE" = "fake" ]; then
  # The fake token of the test suite (telegram_helpers.FAKE_TOKEN): not a real bot.
  export TELEGRAM_BOT_TOKEN="123456:TEST_ONLY_not_a_real_token_xxxxxxxxxxxx"
  export PR_DIGEST_ENABLED="true"
else
  unset TELEGRAM_BOT_TOKEN
  export PR_DIGEST_ENABLED="false"
fi

fail() {
  echo "uat smoke: FAIL: $*" >&2
  exit 1
}

cd "$API"
DB="$T/uat.db"

echo "== migrate a fresh database"
.venv/bin/alembic upgrade head > "$T/migrate.log" 2>&1 || { cat "$T/migrate.log" >&2; fail "migrate"; }

echo "== a lead and a member (the one-time passwords are discarded)"
.venv/bin/python -m src.cli create-user --username uat-lead --name "UAT Lead" --role lead > /dev/null
.venv/bin/python -m src.cli create-user --username uat-member --name "UAT Member" --role member > /dev/null

# The lead's bound GitHub id: one no fixture author has, so the lead's own-PR rule leaves the
# smoke's PRs in the digest.
sqlite3 "$DB" "UPDATE users SET github_user_id = 7777001 WHERE username = 'uat-lead';"

if [ "$MODE" = "fake" ]; then
  echo "== link both to fake chats"
  sqlite3 "$DB" "UPDATE users SET telegram_chat_id = 5151, telegram_notify = 1 WHERE username = 'uat-lead';"
  sqlite3 "$DB" "UPDATE users SET telegram_chat_id = 4242, telegram_notify = 1 WHERE username = 'uat-member';"
  linked="$(sqlite3 "$DB" "SELECT count(*) FROM users WHERE telegram_chat_id IS NOT NULL;")"
  [ "$linked" = "2" ] || fail "expected two linked users, found $linked"

  echo "== the driver (fake Bot API)"
  PYTHONPATH="$API" .venv/bin/python "$DRIVER"

  echo "== the rows in SQLite"
  prs="$(sqlite3 "$DB" "SELECT count(*) FROM github_pull_requests;")"
  [ "$prs" = "2" ] || fail "expected two github_pull_requests rows, found $prs"
  subs="$(sqlite3 "$DB" "SELECT count(*) FROM telegram_subscriptions s
    JOIN telegram_destinations d ON d.id = s.destination_id
    JOIN users u ON u.id = d.user_id WHERE u.username = 'uat-lead';")"
  all_subs="$(sqlite3 "$DB" "SELECT count(*) FROM telegram_subscriptions;")"
  [ "$subs" = "1" ] && [ "$all_subs" = "1" ] \
    || fail "expected one telegram_subscriptions row (the lead's), found $all_subs"
  sent="$(sqlite3 "$DB" "SELECT count(*) FROM outbound_telegram
    WHERE topic = 'pr_digest' AND status = 'sent';")"
  rows="$(sqlite3 "$DB" "SELECT count(*) FROM outbound_telegram;")"
  [ "$sent" = "2" ] && [ "$rows" = "2" ] \
    || fail "expected two sent pr_digest outbound_telegram rows, found $sent of $rows"
  links="$(sqlite3 "$DB" "SELECT count(*) FROM ticket_git_links;")"
  [ "$links" = "0" ] || fail "expected no ticket_git_links row, found $links"
else
  echo "== the driver (REAL mode: the dev bot, the lead's own private chat)"
  PYTHONPATH="$API" .venv/bin/python "$DRIVER" --real
fi

echo "uat smoke: ok"
