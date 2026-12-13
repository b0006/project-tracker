# SkuTickr — Операции и миграции

Этот документ описывает:

1. Как работают миграции базы данных
2. Как добавить миграцию (и сохранить данные пользователей)
3. Бэкап и восстановление
4. Регулярное обслуживание
5. Решение проблем

---

## 1. Как работают миграции

SkuTickr использует **Alembic** (инструмент миграции SQLAlchemy) с однофайловой SQLite-базой. Каждое изменение схемы — это пронумерованный Python-файл в [`api/alembic/versions/`](../api/alembic/versions/).

Сегодня существует двадцать пять миграций (`0001`..`0025`); следующая будет `0026_<slug>.py`:

| ID | Что делает |
|---|---|
| `0001_initial_users_and_api_tokens` | Создаёт `users` + `api_tokens`. |
| `0002_tickets_and_friends` | Создаёт `tickets`, `comments`, `attachments`, `watchers`, `activity_events`, `notifications`, а также виртуальные таблицы FTS5 + sync-триггеры. |
| `0003_username_multi_assignee` | Переименовывает `users.email` → `users.username`, удаляет `users.avatar_url`, создаёт M2M `ticket_assignees` (backfill из старого единичного `tickets.assignee_id`), удаляет `tickets.assignee_id`. |
| `0004_collapse_backlog_to_todo` | Сводит старый статус BACKLOG в TODO. |
| `0005_user_avatar_color` | Добавляет `users.avatar_color`. |
| `0006_roles_and_account_security` | Роли, принудительная смена пароля, `token_version`, регистронезависимые username и починка FTS-триггеров тикетов, потерянных в 0003. |
| `0007_revoked_refresh_tokens` | Denylist refresh-JWT (ADR 0012). |
| `0008_refresh_successor_jti` | `revoked_refresh_tokens.successor_jti`. |
| `0009_weekly_cycles` | `cycles`, `cycle_tickets`, `tickets.cycle_id` (сырой `ALTER TABLE … ADD COLUMN … REFERENCES`, без пересборки). |
| `0010_ticket_key_watermark` | Однострочная `ticket_key_watermark`, чтобы id тикетов никогда не переиспользовались. |
| `0011_reports_and_mentions` | `weekly_reports`, `weekly_report_submissions` (триггеры append-only), `notifications.reason`. |
| `0012_github_and_worker` | Вся схема фазы 4: `scheduled_runs`, `github_deliveries`, `ticket_git_links`, `github_unmapped_accounts`, колонки GitHub в `users` и `is_system`, системный пользователь `github`, и пересборка `notifications` в batch-режиме (nullable `event_id`, `link`, CHECK `ck_notifications_event_or_reminder`). |
| `0013_docs` | Схема Docs: `doc_pages` (CHECK видимости), `doc_page_versions` (триггеры append-only), `doc_sections` + внешняя FTS5-индекс `doc_sections_fts` и её триггеры, `doc_comments` (с `lead_only`, добавлено на месте, пока 0013 ещё не был релизнут). Только новые таблицы. |
| `0014_docs_search_dual_index` | Пересобирает `doc_sections_fts` с `tokenize='unicode61 remove_diacritics 2'` (без porter, чтобы поиск по префиксу совпадал с частично введёнными словами) и добавляет второй внешний индекс `doc_sections_stem_fts` с `tokenize='porter unicode61 remove_diacritics 2'` (цельные словоформы) и собственные триггеры (`doc_sections_stem_ai`/`_ad`/`_au`); оба перезаполняются из `doc_sections`. Downgrade удаляет stem-индекс и восстанавливает porter на `doc_sections_fts`. `tickets_fts` / `comments_fts` не трогаются. |
| `0015_signin` | Вся схема фазы 5.1: `users.email`, `email_verified_at`, `telegram_handle` и `self_registered_at` (plain `add_column`, уникальные `lower()`-индексы `uq_users_email_lower` и `uq_users_telegram_lower`), новые таблицы `auth_links` и `outbound_emails` с их CHECK, и вторая пересборка `notifications` в batch-режиме (`subject_user_id`, FK SET NULL, и CHECK `ck_notifications_event_or_reminder` расширен до `member_joined`). Downgrade сначала удаляет строки `member_joined`. |
| `0016_roadmap` | Схема роадмапа фазы 5.2: `phases` (CHECK `ck_phases_status`, unique `uq_phases_num`), `phase_links` (оба FK CASCADE, CHECK `ck_phase_links_not_self`), `phase_imports` (`phase_id` SET NULL, unique `uq_phase_imports_source_key`), `ticket_imports` (`ticket_id` SET NULL, unique `uq_ticket_imports_source_key`) и `tickets.phase_id` (сырой `ALTER TABLE … ADD COLUMN … REFERENCES` без ON DELETE, плюс `ix_tickets_phase_id`; без пересборки, поэтому FTS-триггеры сохраняются). Downgrade удаляет колонку на месте и таблицы в обратном порядке. |
| `0017_telegram` | Вся схема фазы 6 (ADR 0023): `users.telegram_chat_id` (BigInteger, unique где задан, `uq_users_telegram_chat_id`), `telegram_username`, `telegram_linked_at` и `telegram_notify` (NOT NULL, server default true), все plain `add_column`; новые таблицы `telegram_link_tokens` (хешированные одноразовые токены ссылок), `telegram_state` (одна строка, CHECK `id = 1`; `team_binding_gen` INTEGER NOT NULL DEFAULT 0, поколение привязки team-chat) и `outbound_telegram` (Telegram-исходящие, unique `dedupe_key`, индекс по `(status, not_before)`; `binding_gen` INTEGER NULL и `chat_title` VARCHAR(255) NULL фиксируют, к какой привязке и чату относится подтверждённая часть team-report); третья пересборка `notifications` в batch-режиме с SQLite `AUTOINCREMENT` (CHECK 0015, индексы и каскады без изменений), чтобы удалённый top id никогда не переиспользовался; и seed-строка состояния с `notify_watermark = COALESCE(MAX(notifications.id), 0)`, чтобы включение Telegram никогда не переигрывало историю. Downgrade удаляет таблицы и колонки и пересобирает `notifications` без AUTOINCREMENT, сохраняя каждую строку и id. Поправлено на месте во время code review фазы 6 (три колонки привязки), до того как любой релиз его запустил. |
| `0018_tz_coverage` | Схема ТЗ фазы 5.3, только три созданные таблицы: `tz_items` (CHECK `ck_tz_items_status`, unique `uq_tz_items_code`, AUTOINCREMENT, чтобы id никогда не переиспользовался под provenance-строкой), `ticket_tz_links` (PK `(ticket_id, tz_item_id)`, оба FK CASCADE, индекс `ix_ticket_tz_links_tz_item_id`) и `tz_link_imports` (PK `(ticket_import_id, tz_item_id)`, оба FK CASCADE). Без изменений в `tickets` и без batch-режима, поэтому FTS-триггеры не трогаются. Downgrade удаляет три таблицы в обратном порядке. |
| `0019_daily` | Схема фазы 5.4, только новые таблицы (без пересборки `tickets` или `comments`): `team_settings` (одна строка, CHECK для диапазонов WIP), `team_settings_overrides`, `team_settings_changes` (триггеры append-only `team_settings_changes_no_update` / `_no_delete`), `daily_posts` (unique на пользователя и день) и `daily_post_tickets` (оба FK CASCADE); и третья пересборка `notifications` в batch-режиме, только этой таблицы, чтобы CHECK `ck_notifications_event_or_reminder` также разрешал `daily_reminder`. Downgrade сначала удаляет уведомления `daily_reminder`, затем сужает CHECK обратно. |
| `0020_calendar` | Схема фазы 7: `users.timezone` (VARCHAR(64) NULL, NULL = team default) и переключатели напоминаний `meeting_remind_24h`, `meeting_remind_15m` и `meeting_15m_quiet_bypass` (BOOLEAN NOT NULL, server default true), все plain `add_column`; новые таблицы `meetings` (AUTOINCREMENT, CHECK для title, kind, recurrence, audience и duration), `meeting_attendees`, `meeting_exceptions`, `meeting_rsvps`, `meeting_occurrence_notes` (unique `doc_path`), `meeting_changes` (AUTOINCREMENT, триггеры append-only `meeting_changes_no_update` / `_no_delete`), `meeting_notify_cursors`, `meeting_notices` (dedupe-ledger уведомлений, unique `(user_id, meeting_id, occurrence_date, kind, variant)`) и `calendar_feeds` (unique `token_sha256`); `outbound_telegram.expires_at` (NULL) и `outbound_telegram.quiet_bypass` (BOOLEAN NOT NULL, server default false), plain `add_column` без пересборки; и ещё одна пересборка `notifications` в batch-режиме, только этой таблицы: CHECK `ck_notifications_event_or_reminder` получает пять meeting-причин, плюс nullable `meeting_id` (FK ON DELETE SET NULL) и `payload_json`, сохраняя `AUTOINCREMENT` и его отметку `sqlite_sequence`. Без изменений в `tickets` или `comments`. Безопасно для деплоя с кодом релиза 0019 (новые таблицы, nullable или defaulted колонки, более широкий CHECK). Downgrade сначала удаляет уведомления с пятью meeting-причинами, затем точно восстанавливает текст CHECK 0019 и удаляет остальное в обратном порядке. |
| `0021_sub_lead` | Колонка фазы 8 (ADR 0026): `users.can_assign` (BOOLEAN NOT NULL, server default false), plain `add_column`; без изменений в `tickets` или `comments`. Безопасно для деплоя с кодом релиза 0020 благодаря default (этот код никогда не читает колонку). Downgrade удаляет колонку. |
| `0022_ticket_links` | Ссылки зависимостей фазы 9 (ADR 0027), только create-table: `ticket_links` (PK `(ticket_id, depends_on_id)`, «`ticket_id` needs `depends_on_id`»; оба FK к `tickets` ON DELETE CASCADE, так что удаление тикета удаляет его ссылки в обе стороны; `created_by` FK к `users`, NULL для системного актора; CHECK `ck_ticket_links_not_self`; индекс `ix_ticket_links_depends_on_id`). Без изменений в `tickets` и без batch-режима, поэтому FTS5-триггеры не трогаются. Безопасно для деплоя с кодом релиза 0021, который никогда не читает таблицу. Downgrade удаляет индекс и таблицу. |
| `0023_db_schema` | Схема фазы 11 ([ADR 0029](../docs/adr/0029-db-schema-view.md)): `doc_pages` пересобрана в batch-режиме (`recreate="always"`), так что `ck_doc_pages_source` читается как `source IN ('repo', 'team', 'generated')`, а `source` расширяется с VARCHAR(8) до VARCHAR(16) (`ck_doc_pages_repo_visibility` сохраняет свой текст, поэтому generated-страница всегда team-visible); `repo`-страница под `generated/` (припаркованная более ранним downgrade) снова становится `generated`; и однострочная `db_schema_state` (CHECK `ck_db_schema_state_one_row`, CHECK `ck_db_schema_state_outcome`), счётчики и время последней проверки job'а обновления, только коды. Безопасно для деплоя с кодом релиза 0022: он никогда не пишет `generated` и никогда не читает `db_schema_state`, а более широкий CHECK и колонка принимают всё, что он пишет; пересборка примерно сотни строк держит write lock на мгновение, пока старый релиз обслуживает. Downgrade сохраняет каждую строку: generated-страница становится архивной `repo`-страницей (код 0022 трактует её как read-only и не показывает в дереве; её версии append-only и не тронуты), CHECK и колонка сужаются обратно, а `db_schema_state` удаляется (следующая проверка пересоздаст её). Без изменений в `tickets` или `comments`. |
| `0024_pr_digest` | Схема фазы 12 ([ADR 0030](../docs/adr/0030-pr-digest-publications.md)): три новые AUTOINCREMENT-таблицы, `github_pull_requests` (одна строка на org PR, независимо от того, ссылается ли он на тикет, unique `uq_github_pull_requests_repo_number`, CHECK на `state`, `review_state` и `source`, индекс `ix_github_pull_requests_state`, нет колонки body), `telegram_destinations` (`kind` `user_dm`/`team_chat`/`channel`, строка `user_dm` требует `user_id` (FK CASCADE), `chat_id` задаётся только для строки `channel`, partial uniques: один `user_dm` на пользователя, один `channel` на chat id) и `telegram_subscriptions` (destination × topic, unique, FK CASCADE, `topic` без CHECK намеренно, `state_json`), плюс одна batch-пересборка `outbound_telegram` (`recreate="always"`): `ck_outbound_telegram_kind` расширяется до `kind IN ('dm', 'team_report', 'pub')`, а таблица получает `destination_id` (FK `fk_outbound_telegram_destination_id_telegram_destinations`, ON DELETE SET NULL) и `topic` (VARCHAR(32)); каждая строка и id, status CHECK, unique dedupe key, drain-индекс и оба FK к users сохраняются. Без изменений в `tickets`, `comments`, `notifications` или `ticket_git_links`. Безопасно для деплоя с релизом 0023: новые колонки nullable, CHECK шире, код 0023 вставляет и выбирает только именованные колонки и никогда не читает новые таблицы, а пересборка держит write lock на мгновение, пока старый worker продолжает отправку. Откат кода при применённой 0024 позволяет отправителю 0023 слить ожидающий digest в bell digest (безопасно). Downgrade удаляет только строки `pub` и `pending`/`sending` строки с topic (отправленные или failed остаются как обычная `dm`-история), сужает CHECK обратно к точному тексту 0017, удаляет FK и две колонки, затем три таблицы. |
| `0025_phase_dates` | Даты фаз ([ADR 0031](../docs/adr/0031-phase-dates-on-track.md)): `phases.start_date` и `phases.due_date`, DATE, nullable, через plain `add_column` (без пересборки; у `phases` нет FTS и триггеров, `tickets` и `comments` не трогаются). Существующие строки остаются NULL. Правило «обе или ни одной» и start ≤ due — правило сервиса (`core/phase_track.check_window`), а не CHECK. Безопасно для деплоя с кодом 0024, который никогда не называет эти колонки. Downgrade удаляет обе колонки. |

### Где Alembic отслеживает состояние

Alembic пишет одну строку в таблицу `alembic_version`, фиксируя **применённую на данный момент** ревизию. При каждом `alembic upgrade head` он сравнивает эту строку со списком файлов миграций и применяет только то, чего не хватает. Данные в других таблицах не трогаются.

### Где запускаются миграции (начиная с фазы 4)

Миграции запускаются в **one-shot сервисе `migrate`**, а не в api ([ADR 0016](../docs/adr/0016-worker-container-and-migrate-one-shot.md), заменяет ADR 0006). В [`deploy/compose.yml`](../deploy/compose.yml):

1. `migrate` (тот же образ, что и api, `restart: "no"`) запускает `alembic upgrade head` и завершается.
2. `api` (uvicorn, `--workers 1`) и `worker` (`python -m src.worker`) стартуют только после того, как `migrate` завершился с кодом 0 (`depends_on: migrate: condition: service_completed_successfully`). Упавшая миграция не даёт им запуститься.

Продакшен-команда api — это uvicorn в exec-форме, и она никогда не запускает Alembic. `CMD` в конце [`api/Dockerfile`](../api/Dockerfile) по-прежнему цепляет `alembic upgrade head && uvicorn …` для самостоятельного запуска образа, но оба compose-файла переопределяют это. Dev compose (`docker-compose.dev.yml`) имеет ту же пару `migrate` + `worker`. Локально без Docker запустите `.venv/bin/alembic upgrade head` из `api/` самостоятельно.

**Обычный деплой всё равно доставляет миграции за вас** (`deploy/scripts/deploy.sh`): `remote-install.sh` делает снапшот БД, затем запускает `migrate` релиза как отдельный шаг (`compose run --rm --no-deps migrate`) **пока предыдущий релиз продолжает обслуживать**. Если он падает, деплой останавливается с последними 60 строками его вывода, и ничего не заменяется. Только после кода 0 `compose up` заменяет api, worker и ui (Compose сначала останавливает старые контейнеры, так что эта замена занимает несколько секунд без api; собственный `migrate` от `up` перезапускается как no-op и должен завершиться с кодом 0 из нового образа).

**Что это значит для каждой миграции:**

- **Она должна работать с кодом предыдущего релиза.** Старый api и worker продолжают читать и писать во время миграции и до замены. Добавляйте до использования (новая nullable колонка или колонка с server default, новая таблица, новый индекс), а удаляйте или переименовывайте только в следующем релизе, когда ни один работающий код не читает старую форму. Новая колонка `NOT NULL` без default сломала бы вставки старого кода в это окно.
- **Держите её короткой.** Она захватывает SQLite write lock (`BEGIN IMMEDIATE`, одна транзакция на ревизию), поэтому записи старого релиза ждут её (`busy_timeout` 5 с) и могут падать, пока выполняется долгая ревизия.
- **Релиз с несколькими ревизиями может остановиться на полпути.** Каждая ревизия коммитится сама по себе; сбой оставляет БД на последней успешной ревизии, при этом предыдущий релиз всё ещё работает на ней. Исправляйте дальше или восстановите преддеплойный снапшот (`deploy/README.md`, «Rollback and removal»).

---

## 2. Добавление миграции

Схема определяется моделями SQLAlchemy в [`api/src/models/`](../api/src/models/). Когда вы меняете модель, нужно написать миграцию, иначе БД уйдёт в drift.

### Вариант A: autogenerate (рекомендуется для простых изменений)

1. Отредактируйте модель. Пример: добавьте `tickets.estimate_hours: int` в [`api/src/models/ticket.py`](../api/src/models/ticket.py).

2. Пусть запущенный контейнер сгенерирует скелет миграции из diff:
   ```bash
   docker exec -it skutickr-api alembic revision --autogenerate -m "add tickets.estimate_hours"
   ```
   Новый файл появится в `api/alembic/versions/0004_add_tickets_estimate_hours.py` на хосте (контейнер volume-mounts `alembic/` в dev; в prod вы бы сгенерировали это локально или на dev-сервере и закоммитили).

3. **Прочитайте сгенерированный файл.** Autogen не всегда прав — он может пропустить:
   - Переименования индексов (трактует как drop+create).
   - Переименования колонок (трактует как drop+create → потеря данных).
   - CHECK-ограничения.
   - Server-side defaults.

4. Примените локально:
   ```bash
   docker compose -f docker-compose.dev.yml up -d migrate   # или без Docker: cd api && .venv/bin/alembic upgrade head
   ```

### Вариант B: ручная миграция (обязательно для миграций, затрагивающих данные)

Когда нужно сохранить данные — переименования, backfill, выделение M2M — не доверяйте autogen. Напишите миграцию вручную. Миграция [`0003_username_multi_assignee`](../api/alembic/versions/0003_username_multi_assignee.py) — канонический пример:

```python
def upgrade() -> None:
    # 1. Переименовать колонку (SQLite нужен batch_alter_table)
    op.drop_index("ix_users_email", table_name="users")
    with op.batch_alter_table("users") as b:
        b.alter_column("email", new_column_name="username")
    op.create_index("ix_users_username", "users", ["username"], unique=True)

    # 2. Создать новую M2M-таблицу
    op.create_table("ticket_assignees", ...)

    # 3. Backfill перед удалением старой колонки
    op.execute(
        "INSERT INTO ticket_assignees (ticket_id, user_id, created_at) "
        "SELECT id, assignee_id, created_at FROM tickets WHERE assignee_id IS NOT NULL"
    )

    # 4. Удалить старую колонку
    with op.batch_alter_table("tickets") as b:   # НЕ ДЕЛАЙТЕ: это строка сломала поиск
        b.drop_column("assignee_id")
```

> **Никогда не используйте `batch_alter_table` на `tickets` или `comments`.** Batch-режим пересобирает таблицу, а пересборка удаляет FTS5 sync-триггеры. Шаг 4 выше — именно то, что бесшумно сломало поиск по тикетам в 0003; 0006 пришлось пересоздавать триггеры и переиндексировать. Для этих двух таблиц используйте обычные `op.add_column(...)` / `op.drop_column(...)` / `op.create_index(...)` (SQLite выполняет их на месте). Всё остальное (переименование, изменение типа или ограничения) требует ручной миграции, которая пересоздаёт триггеры после, как в 0006. `alembic/env.py` принуждает это для autogenerate (`src/core/migration_guard.py`), а `src/tests/test_migration_guard.py` падает на любой новой ревизии, которая batch-ит любую из этих таблиц.

> **Batch-режим использовался только на `notifications` (0012, снова в 0015, 0017, 0019 и 0020), один раз на `doc_pages` (0023) и один раз на `outbound_telegram` (0024).** 0012 пересобрал `notifications` с `batch_alter_table(recreate="always")`, чтобы сделать `event_id` nullable и добавить `link` и CHECK, что SQLite не может сделать на месте; 0015 пересобрал её снова, чтобы добавить `subject_user_id` и расширить этот CHECK, а 0017 пересобрал ещё раз, чтобы включить SQLite `AUTOINCREMENT` (`table_kwargs={"sqlite_autoincrement": True}`, текст CHECK не менялся), всё под теми же тремя CHECK. Это было безопасно, потому что у `notifications` нет FTS-таблицы, нет собственных триггеров, и никакая другая таблица на неё не ссылается. Reflection сохранил строки, три индекса `ix_notifications_*` и оба FK `ON DELETE CASCADE`, а `test_migrations.py` проверяет, что FTS и append-only триггеры на других таблицах выживают. Перед batch-ем любой другой таблицы проверьте те же три вещи; `tickets` и `comments` остаются запрещены.
>
> **`doc_pages` (0023, [ADR 0029](../docs/adr/0029-db-schema-view.md)) прошла три проверки иначе.** У неё нет FTS-таблицы и нет собственных триггеров (append-only триггеры живут на `doc_page_versions`, FTS5-триггеры на `doc_sections`, и ни один не пересобирается). Другие таблицы *действительно* ссылаются на неё (`doc_page_versions`, `doc_sections` и `doc_comments` указывают на `doc_pages.id`), поэтому ей понадобилась ADR: пересборка безопасна только потому, что миграции выполняются с foreign keys off (`alembic/env.py`), поэтому удаление старой таблицы ни падает, ни каскадирует, а дочерние `REFERENCES doc_pages (id)` клаузулы называют таблицу, а не копию, так что после переименования они указывают на пересобранную таблицу. `test_migrations.py` доказывает это в обе стороны: каждая docs-строка и id, дочерние FK-клаузулы, триггеры, оба docs FTS-индекса и пустой `PRAGMA foreign_key_check`. Поздняя пересборка любой ссылающейся таблицы требует того же доказательства и собственной ADR.
>
> **`outbound_telegram` (0024, [ADR 0030](../docs/adr/0030-pr-digest-publications.md)) прошла три проверки так же, как `notifications`.** У неё нет FTS-таблицы и нет триггеров, и никакая таблица на неё не ссылается (`notification_id` — обычный integer без FK; новый `destination_id` указывает *из* неё на `telegram_destinations`, что не важно для пересборки). SQLite не может изменить её kind CHECK на месте, поэтому один batch (`recreate="always"`) расширяет CHECK и добавляет две колонки вместе. Она не AUTOINCREMENT (0017 сделал без него), поэтому нет sequence mark, которую нужно сохранять. `test_migrations.py` доказывает в обе стороны, что каждая строка, id и значение, status CHECK, unique dedupe key, drain-индекс, оба FK к users и пустой `PRAGMA foreign_key_check` сохраняются, что строки, записанные колонками релиза 0023, всё ещё вставляются и читаются обратно, и что `tickets`, `comments`, `notifications` и `ticket_git_links` сохраняют свой DDL.

**Правила для миграций данных:**
- **Backfill перед удалением.** INSERT выше должен выполниться до `drop_column`; иначе исходная колонка уже исчезнет.
- **Всегда пишите `downgrade()`** — даже если несовершенный. Это ваш запасной выход.
- **SQLite нужен `batch_alter_table`** для изменений, которые он не может сделать на месте (изменение типа, ограничения, некоторые переименования). Alembic под капотом пересобирает всю таблицу. **Никогда на `tickets` или `comments`** (см. предупреждение выше). `ADD COLUMN` и `DROP COLUMN` работают на месте без batch-режима.
- **Тестируйте на копии** продакшен-данных:
  ```bash
  docker exec skutickr-api cp /data/skutickr.db /data/test.db
  DATABASE_URL=sqlite+aiosqlite:////data/test.db docker exec skutickr-api alembic upgrade head
  ```

### Именование

`NNNN_short_description.py`, где `NNNN` — следующий 4-значный id (следующий: `0023`; ADR 0008). Строка `revision` внутри файла должна совпадать (`revision: str = "0004"`), а `down_revision` указывает на предыдущую (`down_revision = "0003"`).

### Откат

```bash
docker exec -it skutickr-api alembic downgrade -1          # отменить последнюю миграцию
docker exec -it skutickr-api alembic downgrade 0002        # перейти к конкретной ревизии
docker exec -it skutickr-api alembic current               # показать применённую ревизию
docker exec -it skutickr-api alembic history --verbose     # показать всё
```

Если миграция падает на полпути, Alembic оставляет `alembic_version`, указывающую на предыдущую ревизию (всё обёрнуто в транзакцию). Вы можете отредактировать миграцию и перезапустить `alembic upgrade head`.

---

## 3. Сохранение данных при обновлениях (ответ на вопрос «могу ли я задеплоить новый код и сохранить свои тикеты?»)

**Да.** Весь flow обновления:

```bash
# 1. Pull нового кода
cd Skuware-WMS && git pull

# 2. Rebuild + restart (alembic upgrade head запускается автоматически при старте)
cd SkuTickr
docker compose up -d --build
```

Потому что ваш именованный volume `skutickr-data` не трогается `up -d --build`, SQLite БД и вложения сохраняются. Alembic видит новые ревизии в образе и применяет к живой БД только неприменённые.

Единственный способ потерять данные при обычном деплое:
- Вы вручную выполните `docker volume rm skutickr-data`.
- Вы выполните `docker compose down -v` (флаг `-v` уничтожает volumes).

**Ни то, ни другое не происходит в рецепте деплоя.**

---

## 4. Бэкап + восстановление

### Бэкап (на сервере)

Всё состояние SkuTickr находится в двух Docker volumes:

| Volume | Содержимое |
|---|---|
| `skutickr-data` | `skutickr.db` (SQLite) — пользователи, тикеты, комментарии, уведомления, всё |
| `skutickr-attachments` | Загруженные файлы (имена по UUID, раздаются через `/api/v1/attachments/{id}`) |

**Ad-hoc перед обновлением:**

```bash
docker cp skutickr-api:/data/skutickr.db ~/backups/skutickr-$(date +%F).db
docker cp skutickr-api:/data/attachments ~/backups/attachments-$(date +%F)
```

**Ежедневный cron** (на хосте, не внутри контейнера):

```cron
# db — используем онлайн-бэкап sqlite, чтобы не было lock-конфликтов с работающим api
0 2 * * * docker exec skutickr-api sqlite3 /data/skutickr.db ".backup /data/backup-$(date +\%F).db"

# attachments — просто rsync хостового mount-а volume
5 2 * * * rsync -a /var/lib/docker/volumes/skutickr-attachments/_data/ /backups/skutickr-attachments/
```

**Хранить N дней** (простая уборка):

```bash
find /backups -name 'backup-*.db' -mtime +30 -delete
```

### Восстановление

```bash
# Остановить API, чтобы ничего не писало
docker compose stop api

# Заменить файл БД внутри volume
docker cp ~/backups/skutickr-2026-04-20.db skutickr-api:/data/skutickr.db

# Запуск — alembic подтверждает, что схема на head, затем обслуживает
docker compose up -d api
```

Для вложений: `docker cp -r ~/backups/attachments-2026-04-20/. skutickr-api:/data/attachments/`.

---

## 5. Регулярное обслуживание

### Создать нового пользователя на сервере

```bash
docker exec -it skutickr-api python -m src.cli create-user \
  --username andrey --name "Andrey" --password 'real-password-here'
```

### Сбросить пароль пользователя

```bash
docker exec -it skutickr-api python -m src.cli reset-password \
  --username andrey --password 'new-password'
```

### Seed демо-данных (только dev — никогда в проде)

```bash
docker exec -it skutickr-api python -m src.cli seed
```

Создаёт пользователей `admin` / `claude` / `qa` и несколько демо-тикетов. **Идемпотентно** — пропускает уже существующих пользователей и не будет заново сидеть тикеты, если они уже есть.

### Очистить старые уведомления

Таблица `notifications` растёт бесконечно. Если она раздулась (>100k строк), можно удалить старые прочитанные строки:

```bash
docker exec -it skutickr-api sqlite3 /data/skutickr.db \
  "DELETE FROM notifications WHERE read_at IS NOT NULL AND read_at < datetime('now', '-90 days');"
```

Или делайте это по cron. Не срочно, пока вы не работаете месяцами.

### Пересобрать FTS5 поисковый индекс

Если поиск начинает возвращать устаревшие результаты (не должно случаться — триггеры держат FTS в синхронизации, но на всякий случай):

```bash
docker exec -it skutickr-api sqlite3 /data/skutickr.db <<'SQL'
INSERT INTO tickets_fts(tickets_fts) VALUES('rebuild');
INSERT INTO comments_fts(comments_fts) VALUES('rebuild');
SQL
```

### Проверить использование диска

```bash
docker exec skutickr-api du -sh /data /data/attachments /data/skutickr.db
```

---

## 6. Решение проблем

### "alembic.util.exc.CommandError: Target database is not up to date"

Что-то применило миграцию в обход Alembic (редко). Принудительная ресинхронизация:
```bash
docker exec -it skutickr-api alembic stamp head
```
Это обновляет `alembic_version` до head текущего кода без запуска миграций. Используйте только когда знаете, что схема уже соответствует head.

### API не стартует, в логах "no such column: users.username"

Ваша БД на миграции 0002, но код ожидает 0003. Запустите:
```bash
docker exec -it skutickr-api alembic upgrade head
```
Если не помогло, схема ушла в drift. Восстановитесь из бэкапа и попробуйте снова.

### Вход не удаётся с ошибкой "Invalid username or password"

1. Пользователь мог быть деактивирован: `SELECT username, is_active FROM users;`
2. Пароль был изменён через Settings: сбросьте через CLI (см. выше).
3. Rate limit: по умолчанию 5/мин на IP — если вы брутили, подождите 60 с.

### "Cookie rejected" / вход успешен, но каждая перезагрузка страницы выбрасывает

- `COOKIE_SECURE=true`, но вы обращаетесь по HTTP (cookie отбрасывается). Используйте HTTPS или задайте `COOKIE_SECURE=false` для локального тестирования.
- Неправильный `CORS_ORIGINS` — должен точно совпадать с доменом, включая схему, без trailing slash.
- Clock skew — если часы сервера отстают/спешат больше чем на 5 минут, JWT timestamp не проходят проверку.

### Вложения возвращают 410 ("Underlying file missing")

Строка в БД существует, но файл удалён с диска. Либо:
- Восстановите файл в `/data/attachments/` по его UUID (сопоставьте `attachments.stored_path` в БД).
- Удалите висячую строку в БД: `DELETE FROM attachments WHERE id = N;`

---

## См. также

- [DEPLOYMENT.md](./DEPLOYMENT.md) — первичный деплой + рецепт обновления с миграциями для aaPanel.
- [CHANGELOG.md](../CHANGELOG.md) — лог фич по версиям.
- [CLAUDE.md](../CLAUDE.md) — обзор архитектуры для агента.
