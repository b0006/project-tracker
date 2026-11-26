#!/usr/bin/env bash
# Phase 11 UAT smoke (plan 11-08, D-17): builds the generated DB schema page on throwaway data,
# end to end through the real migrations and the real CLI, with no network call.
#
# - Everything lives in a `mktemp -d` directory that a trap removes; the developer's own DB,
#   attachments and `.env` values are never touched (the variables below override them).
# - `db-schema-refresh --file` writes the page from the fixture and never reaches GitHub, so
#   `DB_SCHEMA_REPO` stays at its default. The tokens are set empty anyway, as in test_cli.py.
# - The JWT secret is a clearly fake dev-only string; ENVIRONMENT=development (`--file` is refused
#   in production).
#
# Run from anywhere in the repo:  bash .planning/phases/11-db-schema-view/11-uat-smoke.sh
# Last line on success:           uat smoke: ok
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
API="$ROOT/api"
FIXTURE="src/tests/fixtures/prisma/planktonic_sample.prisma"

T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT

export DATABASE_URL="sqlite+aiosqlite:///$T/uat.db"
export ATTACHMENTS_DIR="$T/att"
export JWT_SECRET="uat-smoke-dev-only-not-a-secret-xxxxxxxxxxxxxxxx"
export ENVIRONMENT="development"
export GITHUB_TOKEN=""
export TELEGRAM_BOT_TOKEN=""
export RESEND_API_KEY=""

fail() {
  echo "uat smoke: FAIL: $*" >&2
  exit 1
}

cd "$API"

echo "== migrate a fresh database"
.venv/bin/alembic upgrade head

echo "== db-schema-preview --file (no database, no network)"
.venv/bin/python -m src.cli db-schema-preview --file "$FIXTURE" > "$T/preview.md"
grep -q "erDiagram" "$T/preview.md" || fail "the preview has no erDiagram"

echo "== db-schema-refresh --file (first run)"
.venv/bin/python -m src.cli db-schema-refresh --file "$FIXTURE" | tee "$T/refresh1.txt"
grep -q "updated" "$T/refresh1.txt" || fail "the first refresh did not print updated"

echo "== the page in the database"
DB="$T/uat.db"
rows="$(sqlite3 "$DB" "SELECT count(*) FROM doc_pages WHERE path = 'generated/db-schema';")"
[ "$rows" = "1" ] || fail "expected one generated/db-schema page, found $rows"
source="$(sqlite3 "$DB" "SELECT source FROM doc_pages WHERE path = 'generated/db-schema';")"
[ "$source" = "generated" ] || fail "source is '$source', not generated"
visibility="$(sqlite3 "$DB" "SELECT visibility FROM doc_pages WHERE path = 'generated/db-schema';")"
[ "$visibility" = "team" ] || fail "visibility is '$visibility', not team"
sqlite3 "$DB" "SELECT v.body_md FROM doc_page_versions v JOIN doc_pages p ON p.id = v.page_id
  WHERE p.path = 'generated/db-schema' AND v.version = p.current_version;" > "$T/body.md"
grep -q "erDiagram" "$T/body.md" || fail "the current body has no erDiagram"
grep -q "^### User" "$T/body.md" || fail "the current body has no '### User' table"

echo "== db-schema-refresh --file (second run)"
.venv/bin/python -m src.cli db-schema-refresh --file "$FIXTURE" | tee "$T/refresh2.txt"
grep -q "unchanged" "$T/refresh2.txt" || fail "the second refresh did not print unchanged"
versions="$(sqlite3 "$DB" "SELECT count(*) FROM doc_page_versions v JOIN doc_pages p
  ON p.id = v.page_id WHERE p.path = 'generated/db-schema';")"
[ "$versions" = "1" ] || fail "the unchanged run wrote a version ($versions versions)"

echo "uat smoke: ok"
