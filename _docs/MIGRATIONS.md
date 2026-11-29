# SkuTickr — Operations & Migrations

This document covers:

1. How database migrations work
2. How to add a migration (and keep user data)
3. Backup + restore
4. Routine maintenance
5. Troubleshooting

---

## 1. How migrations work

SkuTickr uses **Alembic** (the SQLAlchemy migration tool) against a single-file SQLite database. Every schema change is a numbered Python file under [`api/alembic/versions/`](../api/alembic/versions/).

Twenty-five migrations exist today (`0001`..`0025`); the next one is `0026_<slug>.py`:

| ID | What it does |
|---|---|
| `0001_initial_users_and_api_tokens` | Creates `users` + `api_tokens`. |
| `0002_tickets_and_friends` | Creates `tickets`, `comments`, `attachments`, `watchers`, `activity_events`, `notifications`, plus FTS5 virtual tables + sync triggers. |
| `0003_username_multi_assignee` | Renames `users.email` → `users.username`, drops `users.avatar_url`, creates the `ticket_assignees` M2M (backfilling from the old single `tickets.assignee_id`), drops `tickets.assignee_id`. |
| `0004_collapse_backlog_to_todo` | Folds the old BACKLOG status into TODO. |
| `0005_user_avatar_color` | Adds `users.avatar_color`. |
| `0006_roles_and_account_security` | Roles, forced password change, `token_version`, case-insensitive usernames, and the repair of the tickets FTS triggers lost in 0003. |
| `0007_revoked_refresh_tokens` | The refresh-JWT denylist (ADR 0012). |
| `0008_refresh_successor_jti` | `revoked_refresh_tokens.successor_jti`. |
| `0009_weekly_cycles` | `cycles`, `cycle_tickets`, `tickets.cycle_id` (raw `ALTER TABLE … ADD COLUMN … REFERENCES`, no rebuild). |
| `0010_ticket_key_watermark` | The one-row `ticket_key_watermark`, so ticket ids are never reused. |
| `0011_reports_and_mentions` | `weekly_reports`, `weekly_report_submissions` (append-only triggers), `notifications.reason`. |
| `0012_github_and_worker` | The whole Phase 4 schema: `scheduled_runs`, `github_deliveries`, `ticket_git_links`, `github_unmapped_accounts`, the `users` GitHub columns and `is_system`, the `github` system user, and a batch-mode rebuild of `notifications` (nullable `event_id`, `link`, CHECK `ck_notifications_event_or_reminder`). |
| `0013_docs` | The Docs schema: `doc_pages` (visibility CHECK), `doc_page_versions` (append-only triggers), `doc_sections` + the external-content FTS5 index `doc_sections_fts` and its triggers, `doc_comments` (with `lead_only`, added in place while 0013 was unreleased). New tables only. |
| `0014_docs_search_dual_index` | Rebuilds `doc_sections_fts` with `tokenize='unicode61 remove_diacritics 2'` (no porter, so prefix search matches partly typed words) and adds a second external-content index `doc_sections_stem_fts` with `tokenize='porter unicode61 remove_diacritics 2'` (whole inflected words) and its own triggers (`doc_sections_stem_ai`/`_ad`/`_au`); both are refilled from `doc_sections`. The downgrade drops the stem index and restores porter on `doc_sections_fts`. `tickets_fts` / `comments_fts` untouched. |
| `0015_signin` | The whole Phase 5.1 schema: `users.email`, `email_verified_at`, `telegram_handle` and `self_registered_at` (plain `add_column`, unique `lower()` indexes `uq_users_email_lower` and `uq_users_telegram_lower`), the new tables `auth_links` and `outbound_emails` with their CHECKs, and a second batch-mode rebuild of `notifications` (`subject_user_id`, FK SET NULL, and the CHECK `ck_notifications_event_or_reminder` widened to `member_joined`). The downgrade deletes the `member_joined` rows first. |
| `0016_roadmap` | The Phase 5.2 roadmap schema: `phases` (CHECK `ck_phases_status`, unique `uq_phases_num`), `phase_links` (both FKs CASCADE, CHECK `ck_phase_links_not_self`), `phase_imports` (`phase_id` SET NULL, unique `uq_phase_imports_source_key`), `ticket_imports` (`ticket_id` SET NULL, unique `uq_ticket_imports_source_key`) and `tickets.phase_id` (raw `ALTER TABLE … ADD COLUMN … REFERENCES` with no ON DELETE, plus `ix_tickets_phase_id`; no rebuild, so the FTS triggers survive). The downgrade drops the column in place and the tables in reverse. |
| `0017_telegram` | The whole Phase 6 schema (ADR 0023): `users.telegram_chat_id` (BigInteger, unique where set, `uq_users_telegram_chat_id`), `telegram_username`, `telegram_linked_at` and `telegram_notify` (NOT NULL, server default true), all plain `add_column`; the new tables `telegram_link_tokens` (hashed single-use link tokens), `telegram_state` (one row, CHECK `id = 1`; `team_binding_gen` INTEGER NOT NULL DEFAULT 0, the team-chat binding generation) and `outbound_telegram` (the Telegram outbox, unique `dedupe_key`, index on `(status, not_before)`; `binding_gen` INTEGER NULL and `chat_title` VARCHAR(255) NULL record which binding and chat a team-report part was confirmed for); a third batch-mode rebuild of `notifications` with SQLite `AUTOINCREMENT` (the 0015 CHECK, the indexes and the cascades unchanged), so a deleted top id is never reused; and the seeded state row with `notify_watermark = COALESCE(MAX(notifications.id), 0)`, so turning Telegram on never replays history. The downgrade drops the tables and columns and rebuilds `notifications` without AUTOINCREMENT, keeping every row and id. Amended in place during the Phase 6 code review (the three binding columns), before any release ran it. |
| `0018_tz_coverage` | The Phase 5.3 ТЗ schema, three created tables only: `tz_items` (CHECK `ck_tz_items_status`, unique `uq_tz_items_code`, AUTOINCREMENT so an id is never reused under a provenance row), `ticket_tz_links` (PK `(ticket_id, tz_item_id)`, both FKs CASCADE, index `ix_ticket_tz_links_tz_item_id`) and `tz_link_imports` (PK `(ticket_import_id, tz_item_id)`, both FKs CASCADE). No change to `tickets` and no batch mode, so the FTS triggers are untouched. The downgrade drops the three tables in reverse. |
| `0019_daily` | The Phase 5.4 schema, new tables only (no rebuild of `tickets` or `comments`): `team_settings` (one row, CHECKs for the WIP ranges), `team_settings_overrides`, `team_settings_changes` (append-only triggers `team_settings_changes_no_update` / `_no_delete`), `daily_posts` (unique per user and day) and `daily_post_tickets` (both FKs CASCADE); and a third batch-mode rebuild of `notifications`, that table only, so the CHECK `ck_notifications_event_or_reminder` also allows `daily_reminder`. The downgrade deletes the `daily_reminder` notices first, then narrows the CHECK back. |
| `0020_calendar` | The Phase 7 schema: `users.timezone` (VARCHAR(64) NULL, NULL = the team default) and the reminder switches `meeting_remind_24h`, `meeting_remind_15m` and `meeting_15m_quiet_bypass` (BOOLEAN NOT NULL, server default true), all plain `add_column`; the new tables `meetings` (AUTOINCREMENT, CHECKs for the title, kind, recurrence, audience and duration), `meeting_attendees`, `meeting_exceptions`, `meeting_rsvps`, `meeting_occurrence_notes` (unique `doc_path`), `meeting_changes` (AUTOINCREMENT, append-only triggers `meeting_changes_no_update` / `_no_delete`), `meeting_notify_cursors`, `meeting_notices` (the notices' dedupe ledger, unique `(user_id, meeting_id, occurrence_date, kind, variant)`) and `calendar_feeds` (unique `token_sha256`); `outbound_telegram.expires_at` (NULL) and `outbound_telegram.quiet_bypass` (BOOLEAN NOT NULL, server default false), plain `add_column` with no rebuild; and one more batch-mode rebuild of `notifications`, that table only: the CHECK `ck_notifications_event_or_reminder` gains the five meeting reasons, plus nullable `meeting_id` (FK ON DELETE SET NULL) and `payload_json`, keeping `AUTOINCREMENT` and its `sqlite_sequence` mark. No change to `tickets` or `comments`. Deploy-safe with the 0019 release's code (new tables, nullable or defaulted columns, a wider CHECK). The downgrade deletes the five meeting reasons' notices first, then restores 0019's CHECK text exactly and drops the rest in reverse. |
| `0021_sub_lead` | The Phase 8 column (ADR 0026): `users.can_assign` (BOOLEAN NOT NULL, server default false), a plain `add_column`; no change to `tickets` or `comments`. Deploy-safe with the 0020 release's code because of the default (that code never reads the column). The downgrade drops the column. |
| `0022_ticket_links` | The Phase 9 dependency links (ADR 0027), create-table only: `ticket_links` (PK `(ticket_id, depends_on_id)`, "`ticket_id` needs `depends_on_id`"; both FKs to `tickets` ON DELETE CASCADE, so a deleted ticket drops its links both ways; `created_by` FK to `users`, NULL for the system actor; CHECK `ck_ticket_links_not_self`; index `ix_ticket_links_depends_on_id`). No change to `tickets` and no batch mode, so its FTS5 triggers are untouched. Deploy-safe with the 0021 release's code, which never reads the table. The downgrade drops the index and the table. |
| `0023_db_schema` | The Phase 11 schema ([ADR 0029](../docs/adr/0029-db-schema-view.md)): `doc_pages` rebuilt in batch mode (`recreate="always"`) so `ck_doc_pages_source` reads `source IN ('repo', 'team', 'generated')` and `source` widens from VARCHAR(8) to VARCHAR(16) (`ck_doc_pages_repo_visibility` keeps its text, so a generated page is always team-visible); a `repo` page under `generated/` (parked by an earlier downgrade) becomes `generated` again; and the one-row `db_schema_state` (CHECK `ck_db_schema_state_one_row`, CHECK `ck_db_schema_state_outcome`), the refresh job's counters and last check, codes only. Deploy-safe with the 0022 release's code: it never writes `generated` and never reads `db_schema_state`, and the wider CHECK and column accept everything it writes; the rebuild of about a hundred rows holds the write lock for a moment while the old release serves. Downgrade keeps every row: a generated page becomes an archived `repo` page (the 0022 code treats it as read-only and keeps it out of the tree; its versions are append-only and untouched), the CHECK and the column narrow back, and `db_schema_state` is dropped (the next check rebuilds it). No change to `tickets` or `comments`. |
| `0024_pr_digest` | The Phase 12 schema ([ADR 0030](../docs/adr/0030-pr-digest-publications.md)): three new AUTOINCREMENT tables, `github_pull_requests` (one row per org PR whether or not it names a ticket, unique `uq_github_pull_requests_repo_number`, CHECKs on `state`, `review_state` and `source`, index `ix_github_pull_requests_state`, no body column), `telegram_destinations` (`kind` `user_dm`/`team_chat`/`channel`, a `user_dm` row needs `user_id` (FK CASCADE), `chat_id` set exactly on a `channel` row, partial uniques: one `user_dm` per user, one `channel` per chat id) and `telegram_subscriptions` (destination × topic, unique, FK CASCADE, `topic` with no CHECK on purpose, `state_json`), plus one batch rebuild of `outbound_telegram` (`recreate="always"`): `ck_outbound_telegram_kind` widens to `kind IN ('dm', 'team_report', 'pub')` and the table gains `destination_id` (FK `fk_outbound_telegram_destination_id_telegram_destinations`, ON DELETE SET NULL) and `topic` (VARCHAR(32)); every row and id, the status CHECK, the unique dedupe key, the drain index and both users FKs survive. No change to `tickets`, `comments`, `notifications` or `ticket_git_links`. Deploy-safe with the 0023 release: the new columns are nullable and the CHECK is wider, the 0023 code inserts and selects named columns only and never reads the new tables, and the rebuild holds the write lock for a moment while the old worker keeps sending. A code rollback with 0024 applied lets the 0023 sender merge a waiting digest into a bell digest (harmless). The downgrade deletes only `pub` rows and the `pending`/`sending` rows with a topic (a sent or failed one stays as plain `dm` history), narrows the CHECK back to 0017's exact text, drops the FK and the two columns, then the three tables. |
| `0025_phase_dates` | Phase dates ([ADR 0031](../docs/adr/0031-phase-dates-on-track.md)): `phases.start_date` and `phases.due_date`, DATE, nullable, by plain `add_column` (no rebuild; `phases` has no FTS and no trigger, `tickets` and `comments` are untouched). Existing rows stay NULL. Both-or-neither and start ≤ due are the service's rule (`core/phase_track.check_window`), not a CHECK. Deploy-safe with the 0024 code, which never names the columns. The downgrade drops the two columns. |

### Where Alembic tracks state

Alembic writes a single row to the `alembic_version` table recording the **currently-applied** revision. On every `alembic upgrade head` it compares that row to the list of migration files and applies only what's missing. Data in other tables is untouched.

### Where migrations run (since Phase 4)

Migrations run in the **one-shot `migrate` service**, not in the api ([ADR 0016](../docs/adr/0016-worker-container-and-migrate-one-shot.md), superseding ADR 0006). In [`deploy/compose.yml`](../deploy/compose.yml):

1. `migrate` (same image as the api, `restart: "no"`) runs `alembic upgrade head` and exits.
2. `api` (uvicorn, `--workers 1`) and `worker` (`python -m src.worker`) start only after `migrate` exited 0 (`depends_on: migrate: condition: service_completed_successfully`). A failed migration keeps both from starting.

The production api command is exec-form uvicorn and never runs Alembic. The `CMD` at the end of [`api/Dockerfile`](../api/Dockerfile) still chains `alembic upgrade head && uvicorn …` for running the image on its own, but both compose files override it. The dev compose (`docker-compose.dev.yml`) has the same `migrate` + `worker` pair. Locally without Docker, run `.venv/bin/alembic upgrade head` from `api/` yourself.

**A normal deploy still ships migrations for you** (`deploy/scripts/deploy.sh`): `remote-install.sh` snapshots the DB, then runs the release's `migrate` service as its own step (`compose run --rm --no-deps migrate`) **while the previous release keeps serving**. If it fails, the deploy stops with the last 60 lines of its output and nothing is replaced. Only after it exits 0 does `compose up` replace the api, worker and ui (Compose stops the old containers first, so that swap is a few seconds without the api; `up`'s own `migrate` re-runs as a no-op and must exit 0 from the new image).

**What that means for every migration:**

- **It must work with the previous release's code.** The old api and worker keep reading and writing during the migration and until the swap. Add before you use (a new nullable column or one with a server default, a new table, a new index), and drop or rename only in a later release, once no running code reads the old shape. A new `NOT NULL` column without a default would break the old code's inserts in that window.
- **Keep it short.** It takes the SQLite write lock (`BEGIN IMMEDIATE`, one transaction per revision), so the old release's writes wait on it (`busy_timeout` 5 s) and may fail while a long revision runs.
- **A release with several revisions can stop halfway.** Each revision commits on its own; a failure leaves the DB at the last one that succeeded, with the previous release still running on it. Fix forward, or restore the pre-deploy snapshot (`deploy/README.md`, "Rollback and removal").

---

## 2. Adding a migration

The schema is defined by the SQLAlchemy models under [`api/src/models/`](../api/src/models/). When you change a model, you must write a migration or the DB will drift.

### Option A: autogenerate (recommended for trivial changes)

1. Edit the model. Example: add `tickets.estimate_hours: int` in [`api/src/models/ticket.py`](../api/src/models/ticket.py).

2. Let the running container generate a skeleton migration from the diff:
   ```bash
   docker exec -it skutickr-api alembic revision --autogenerate -m "add tickets.estimate_hours"
   ```
   A new file appears at `api/alembic/versions/0004_add_tickets_estimate_hours.py` on the host (the container volume-mounts `alembic/` in dev; in prod you'd generate this locally or on a dev server and commit it).

3. **Read the generated file.** Autogen is not always right — it can miss:
   - Index renames (treats them as drop+create).
   - Column renames (treats them as drop+create → data loss).
   - Check constraints.
   - Server-side defaults.

4. Apply locally:
   ```bash
   docker compose -f docker-compose.dev.yml up -d migrate   # or, without Docker: cd api && .venv/bin/alembic upgrade head
   ```

### Option B: handwritten (required for data-touching migrations)

When you need to preserve data — renames, backfills, M2M extractions — don't trust autogen. Write the migration yourself. Migration [`0003_username_multi_assignee`](../api/alembic/versions/0003_username_multi_assignee.py) is the canonical example:

```python
def upgrade() -> None:
    # 1. Rename column (SQLite needs batch_alter_table)
    op.drop_index("ix_users_email", table_name="users")
    with op.batch_alter_table("users") as b:
        b.alter_column("email", new_column_name="username")
    op.create_index("ix_users_username", "users", ["username"], unique=True)

    # 2. Create new M2M table
    op.create_table("ticket_assignees", ...)

    # 3. Backfill before dropping the old column
    op.execute(
        "INSERT INTO ticket_assignees (ticket_id, user_id, created_at) "
        "SELECT id, assignee_id, created_at FROM tickets WHERE assignee_id IS NOT NULL"
    )

    # 4. Drop the old column
    with op.batch_alter_table("tickets") as b:   # DON'T: this is the line that broke search
        b.drop_column("assignee_id")
```

> **Never use `batch_alter_table` on `tickets` or `comments`.** Batch mode rebuilds the table, and the rebuild drops the FTS5 sync triggers. Step 4 above is exactly what silently broke ticket search in 0003; 0006 had to recreate the triggers and reindex. For these two tables, use plain `op.add_column(...)` / `op.drop_column(...)` / `op.create_index(...)` (SQLite runs them in place). Anything else (rename, type or constraint change) needs a hand-written migration that recreates the triggers afterwards, as in 0006. `alembic/env.py` enforces this for autogenerate (`src/core/migration_guard.py`), and `src/tests/test_migration_guard.py` fails on any new revision that batches either table.

> **Batch mode has been used only on `notifications` (0012, again in 0015, 0017, 0019 and 0020), once on `doc_pages` (0023) and once on `outbound_telegram` (0024).** 0012 rebuilt `notifications` with `batch_alter_table(recreate="always")` to make `event_id` nullable and add `link` and a CHECK, which SQLite cannot do in place; 0015 rebuilt it again to add `subject_user_id` and widen that CHECK, and 0017 rebuilt it once more to switch on SQLite `AUTOINCREMENT` (`table_kwargs={"sqlite_autoincrement": True}`, the CHECK text unchanged), all under the same three checks. That was safe because `notifications` has no FTS table, no triggers of its own, and no other table references it. Reflection kept the rows, the three `ix_notifications_*` indexes and both `ON DELETE CASCADE` foreign keys, and `test_migrations.py` asserts that the FTS and append-only triggers on the other tables survive. Before batching any other table, check the same three things; `tickets` and `comments` stay forbidden.
>
> **`doc_pages` (0023, [ADR 0029](../docs/adr/0029-db-schema-view.md)) passed the three checks differently.** It has no FTS table and no trigger of its own (the append-only triggers live on `doc_page_versions`, the FTS5 triggers on `doc_sections`, and neither is rebuilt). Other tables *do* reference it (`doc_page_versions`, `doc_sections` and `doc_comments` point at `doc_pages.id`), which is why it needed an ADR: the rebuild is safe only because migrations run with foreign keys off (`alembic/env.py`), so dropping the old table neither fails nor cascades, and the children's `REFERENCES doc_pages (id)` clauses name the table, not the copy, so they point at the rebuilt table once it is renamed. `test_migrations.py` proves it both ways: every docs row and id, the child FK clauses, the triggers, both docs FTS indexes and an empty `PRAGMA foreign_key_check`. A later rebuild of any referenced table needs the same proof and its own ADR.
>
> **`outbound_telegram` (0024, [ADR 0030](../docs/adr/0030-pr-digest-publications.md)) passed the three checks as `notifications` did.** It has no FTS table and no trigger, and no table references it (`notification_id` is a plain integer with no FK; the new `destination_id` points *from* it to `telegram_destinations`, which does not matter for the rebuild). SQLite cannot alter its kind CHECK in place, so one batch (`recreate="always"`) widens the CHECK and adds the two columns together. It is not AUTOINCREMENT (0017 made it without), so there is no sequence mark to keep. `test_migrations.py` proves both ways that every row, id and value, the status CHECK, the unique dedupe key, the drain index, both users FKs and an empty `PRAGMA foreign_key_check` survive, that rows written with the 0023 release's columns still insert and read back, and that `tickets`, `comments`, `notifications` and `ticket_git_links` keep their DDL.

**Rules for data migrations:**
- **Backfill before dropping**. The INSERT above must run before `drop_column`; otherwise the source column is already gone.
- **Always write a `downgrade()`** — even if imperfect. It's your escape hatch.
- **SQLite needs `batch_alter_table`** for changes it cannot make in place (type changes, constraints, some renames). Alembic rebuilds the whole table under the hood. **Never on `tickets` or `comments`** (see the warning above). `ADD COLUMN` and `DROP COLUMN` work in place without batch mode.
- **Test on a copy** of production data:
  ```bash
  docker exec skutickr-api cp /data/skutickr.db /data/test.db
  DATABASE_URL=sqlite+aiosqlite:////data/test.db docker exec skutickr-api alembic upgrade head
  ```

### Naming

`NNNN_short_description.py` where `NNNN` is the next 4-digit id (next: `0023`; ADR 0008). The `revision` string inside the file should match (`revision: str = "0004"`), and `down_revision` points at the previous one (`down_revision = "0003"`).

### Rollback

```bash
docker exec -it skutickr-api alembic downgrade -1          # undo last migration
docker exec -it skutickr-api alembic downgrade 0002        # jump to specific revision
docker exec -it skutickr-api alembic current               # show applied revision
docker exec -it skutickr-api alembic history --verbose     # show everything
```

If a migration fails halfway, Alembic leaves `alembic_version` pointing at the previous revision (everything wrapped in a transaction). You can edit the migration and re-run `alembic upgrade head`.

---

## 3. Keeping data across updates (the answer to "can I deploy new code and keep my tickets?")

**Yes.** The entire update flow is:

```bash
# 1. Pull new code
cd Skuware-WMS && git pull

# 2. Rebuild + restart (alembic upgrade head runs automatically on boot)
cd SkuTickr
docker compose up -d --build
```

Because your `skutickr-data` named volume is not touched by `up -d --build`, the SQLite DB and attachments persist. Alembic sees the new revisions in the image and applies only the unapplied ones to your live DB.

The only way you'd lose data with a normal deploy is:
- You manually `docker volume rm skutickr-data`.
- You `docker compose down -v` (the `-v` flag nukes volumes).

**Neither happens in the deploy recipe.**

---

## 4. Backup + restore

### Backup (on the server)

SkuTickr state is entirely in two Docker volumes:

| Volume | Contents |
|---|---|
| `skutickr-data` | `skutickr.db` (SQLite) — users, tickets, comments, notifications, everything |
| `skutickr-attachments` | Uploaded files (UUID-named, served via `/api/v1/attachments/{id}`) |

**Ad-hoc before update:**

```bash
docker cp skutickr-api:/data/skutickr.db ~/backups/skutickr-$(date +%F).db
docker cp skutickr-api:/data/attachments ~/backups/attachments-$(date +%F)
```

**Daily cron** (on the host, not inside a container):

```cron
# db — use sqlite's online-backup so no lock conflicts with the running api
0 2 * * * docker exec skutickr-api sqlite3 /data/skutickr.db ".backup /data/backup-$(date +\%F).db"

# attachments — just rsync the host-side volume mount
5 2 * * * rsync -a /var/lib/docker/volumes/skutickr-attachments/_data/ /backups/skutickr-attachments/
```

**Keep N days** (simple housekeeping):

```bash
find /backups -name 'backup-*.db' -mtime +30 -delete
```

### Restore

```bash
# Stop the API so nothing writes
docker compose stop api

# Replace the DB file inside the volume
docker cp ~/backups/skutickr-2026-04-20.db skutickr-api:/data/skutickr.db

# Start — alembic confirms the schema is at head, then serves
docker compose up -d api
```

For attachments: `docker cp -r ~/backups/attachments-2026-04-20/. skutickr-api:/data/attachments/`.

---

## 5. Routine maintenance

### Create a new user on the server

```bash
docker exec -it skutickr-api python -m src.cli create-user \
  --username andrey --name "Andrey" --password 'real-password-here'
```

### Reset someone's password

```bash
docker exec -it skutickr-api python -m src.cli reset-password \
  --username andrey --password 'new-password'
```

### Seed demo data (dev only — never in prod)

```bash
docker exec -it skutickr-api python -m src.cli seed
```

Creates `admin` / `claude` / `qa` users and a handful of demo tickets. **Idempotent** — skips users that already exist and won't re-seed tickets if there are any.

### Prune old notifications

The `notifications` table grows forever. If it gets fat (>100k rows) you can wipe old read rows:

```bash
docker exec -it skutickr-api sqlite3 /data/skutickr.db \
  "DELETE FROM notifications WHERE read_at IS NOT NULL AND read_at < datetime('now', '-90 days');"
```

Or do this on a cron. Not urgent until you've been running for months.

### Rebuild FTS5 search index

If search starts returning stale results (shouldn't happen — triggers keep FTS in sync, but just in case):

```bash
docker exec -it skutickr-api sqlite3 /data/skutickr.db <<'SQL'
INSERT INTO tickets_fts(tickets_fts) VALUES('rebuild');
INSERT INTO comments_fts(comments_fts) VALUES('rebuild');
SQL
```

### Check disk usage

```bash
docker exec skutickr-api du -sh /data /data/attachments /data/skutickr.db
```

---

## 6. Troubleshooting

### "alembic.util.exc.CommandError: Target database is not up to date"

Something applied a migration outside of Alembic (rare). Force re-sync:
```bash
docker exec -it skutickr-api alembic stamp head
```
This updates `alembic_version` to the current code's head without running migrations. Only use when you know the schema already matches head.

### API won't start, logs show "no such column: users.username"

Your DB is on migration 0002 but the code expects 0003. Run:
```bash
docker exec -it skutickr-api alembic upgrade head
```
If that fails, the schema drifted. Restore from backup and try again.

### Login failing with "Invalid username or password"

1. User might have been deactivated: `SELECT username, is_active FROM users;`
2. Password was changed via Settings: reset via CLI (see above).
3. Rate limit: default is 5/min per IP — if you've been brute-forcing, wait 60s.

### "Cookie rejected" / login succeeds but every page reload logs you out

- `COOKIE_SECURE=true` but you're accessing over HTTP (the cookie gets dropped). Use HTTPS or set `COOKIE_SECURE=false` for local testing.
- Wrong `CORS_ORIGINS` — must match the domain exactly, including scheme, no trailing slash.
- Clock skew — if the server clock is off by >5 minutes, JWT timestamps fail verification.

### Attachments returning 410 ("Underlying file missing")

The DB row exists but the file was deleted from disk. Either:
- Restore the file to `/data/attachments/` by its UUID (match `attachments.stored_path` in the DB).
- Delete the dangling DB row: `DELETE FROM attachments WHERE id = N;`

---

## See also

- [DEPLOYMENT.md](./DEPLOYMENT.md) — initial deploy + update-with-migrations recipe for aaPanel.
- [CHANGELOG.md](../CHANGELOG.md) — per-version feature log.
- [CLAUDE.md](../CLAUDE.md) — architecture overview for the agent.
