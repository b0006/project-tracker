# Project Tracker

Лёгкий трекер задач в духе anti-Jira для **ulbi-project-group-12**: Kanban-доска, тикеты, комментарии, вложения со вставкой скриншотов из буфера обмена, наблюдатели, внутренние уведомления, полнотекстовый поиск FTS5, персональные API-токены и **MCP-эндпоинт** (`/mcp`) для AI-клиентов ([_docs/MCP-SETUP.md](_docs/MCP-SETUP.md), на русском). Две роли — `lead` и `member`; аккаунты создаёт lead с одноразовым временным паролем, который нужно сменить при первом входе.

**Рабочий сайт:** https://tracker.planktonic.app (VPS Planktonic за Cloudflare и собственным Traefik-эджем). Ранбук деплоя: [deploy/README.md](deploy/README.md).

**Архитектура:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) (компоненты, модель данных, потоки запросов, топология деплоя, известные пробелы), ADR — в [docs/adr/](docs/adr/README.md), рабочие правила для контрибьюторов и AI-ассистентов — в [CLAUDE.md](CLAUDE.md). Роадмап и состояние планирования: `.planning/` (GSD).

Стек: FastAPI + SQLAlchemy 2 (async) + SQLite (WAL, FTS5) + Alembic · React 19 + Vite 7 + Ant Design 6 + RTK Query (FSD, англоязычный UI) · MCP 2.x.

## Быстрый старт (локально)

```bash
# API: Python 3.12+ (CI и Docker-образ используют 3.12); зависимости зафиксированы в api/uv.lock
cd api && uv sync --locked                       # или: python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
cp ../.env.example ../.env                       # затем задайте JWT_SECRET=$(openssl rand -hex 32)
.venv/bin/alembic upgrade head
.venv/bin/uvicorn src.main:app --reload --port 8100
.venv/bin/python -m src.worker                   # другой терминал: фоновый воркер (GitHub-входящие, недельный цикл, Friday-черновики)
.venv/bin/python -m pytest -q                    # нагрузочный тест отдельно: pytest -m load -q src/tests/load

# UI (другой терминал)
cd ui && npm ci && npm run dev                   # http://localhost:5173
npm test && npm run lint && npm run build
```

Или через Docker: `docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build` (one-shot `migrate`, затем API на :8100 со Swagger по `/docs`, сервис `worker` и UI на :5173).

GitHub webhook receiver остаётся выключен (503), пока в `.env` не задан `GITHUB_WEBHOOK_SECRET`; `GITHUB_TOKEN`, `GITHUB_HOOK_ID` и `GITHUB_HOOK_SCOPE` опциональны (deploy/README.md, раздел «GitHub»).

> **iCloud Drive:** не синхронизируйте `node_modules` и `.venv`. Это директории `*.nosync` через симлинки (`ln -s node_modules.nosync node_modules`); обе игнорируются git, а vitest/ESLint исключают `*.nosync`.

### Первый пользователь и аккаунты

Самостоятельная регистрация отключена. Создайте первого lead через CLI; команда выводит одноразовый временный пароль (опции `--password` нет):

```bash
cd api && .venv/bin/python -m src.cli create-user --username you --name "You" --role lead
```

Войдите, установите свой пароль на принудительном экране «Set your password», затем создайте коллег на странице **Users** (каждому выдаётся временный пароль, показываемый один раз). Другие команды CLI: `reset-password --username <u>` (новый временный пароль; сессии и API-токены этого пользователя отзываются) и `set-role --username <u> --role lead|member` (восстановление; последний lead никогда не лишается роли). `seed` создаёт демо-данные для разработки и отказывается запускаться при `ENVIRONMENT=production`.

### AI-клиенты и скрипты

Выпустите персональный токен в **Settings → API tokens** (`skut_…`, показывается один раз, хранится на сервере как sha256, можно отозвать). Используйте его как `Authorization: Bearer <token>` для REST API по `/api/v1` или для MCP-эндпоинта по `/mcp/`. Настройка для Cline, Roo, OpenCode и Zed: [_docs/MCP-SETUP.md](_docs/MCP-SETUP.md).

## Продакшен

Деплой выполняйте только через `deploy/scripts/deploy.sh` из этого репозитория (см. [deploy/README.md](deploy/README.md)): скрипт выкладывает релиз на сервер, делает проверенный на целостность снапшот SQLite перед миграцией, запускает one-shot сервис `migrate` и останавливается при его падении, поднимает api и один worker с `ENVIRONMENT=production` (API отказывается принимать dev JWT secret), ждёт, пока оба станут healthy, проверяет, что GitHub webhook отклоняет неподписанные запросы, проверяет edge-маршрут и делает smoke-test `https://tracker.planktonic.app/api/v1/health`. Ночные бэкапы устанавливаются тем же скриптом. CI (`.github/workflows/ci.yml`) запускает api, ui и contract job на каждый push и PR.

## История версий

См. [CHANGELOG.md](./CHANGELOG.md). Проект начинался как форк SkuTickr (апрель 2026); оригинальные заметки по деплою на aaPanel устарели и удалены.
