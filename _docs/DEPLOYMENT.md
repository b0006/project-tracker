# SkuTickr — Руководство по деплою (aaPanel)

**Предварительные требования:** сервер с установленными Docker + Docker Compose + aaPanel, домен, указывающий на сервер.

Этот документ описывает:

1. **Первичный деплой** — развёртывание SkuTickr на чистом сервере.
2. **Обновление существующего деплоя** — отправка нового кода, миграции запускаются автоматически, данные сохраняются.
3. **Откат**.
4. **Типичные подводные камни деплоя**.

---

## Архитектура на сервере (прочтите сначала)

SkuTickr живёт в **двух отдельных местах** на сервере. Это не одна и та же директория.

```
1. Код + Docker                        2. Сайт в aaPanel
   ─────────────                          ─────────────
   ~/apps/SkuTickr/                       /www/wwwroot/skutickr.yourdomain.com/
     api/                                   (пусто — aaPanel создал его, но
     ui/                                     файлы отсюда не раздаются)
     docker-compose.yml
     .env                               Задачи aaPanel:
                                          - владеть nginx vhost-конфигом
   Docker запускает контейнеры здесь:    - владеть SSL-сертификатом
     skutickr-api → 127.0.0.1:8100        - reverse-proxy / → 127.0.0.1:5173
     skutickr-ui  → 127.0.0.1:5173                     /api/ → 127.0.0.1:8100
```

**Почему такое разделение?** Модель «сайта» в aaPanel рассчитана на раздачу файлов из document root (классический PHP). SkuTickr — Dockerized-приложение, которое запускает свои серверы на локальных портах. nginx vhost, который aaPanel создаёт для вас, — это просто reverse proxy перед этими Docker-контейнерами, а document root сайта остаётся пустым.

**Практический вывод:** архив деплоя нужно распаковывать в директорию, которой вы управляете (например, `~/apps/SkuTickr` или `~/Skuware-WMS/SkuTickr` при `git clone`). **Не** распаковывайте его в `/www/wwwroot/skutickr.yourdomain.com/`. Эти две локации независимы.

### Где что на самом деле живёт на сервере

| Путь | Содержимое | Кто владеет |
|---|---|---|
| `~/apps/SkuTickr/` | Исходный код, `.env`, `docker-compose.yml` | Вы / вручную |
| `/www/wwwroot/skutickr.yourdomain.com/` | Пусто — aaPanel создал, но отсюда ничего не раздаётся | aaPanel создал |
| `/www/server/panel/vhost/nginx/skutickr.yourdomain.com.conf` | nginx vhost — здесь правила reverse proxy | aaPanel управляет |
| Docker volume `skutickr-data` | SQLite БД (`skutickr.db`) | Docker |
| Docker volume `skutickr-attachments` | Загруженные вложения (имена по UUID) | Docker |

---

## В двух словах — путь за 10 минут

```
──────────────── на вашем Mac ────────────────
scp ~/Desktop/skutickr-deploy-*.tar.gz your-server:/tmp/

──────────────── на сервере (shell) ──────
mkdir -p ~/apps && cd ~/apps
tar -xzf /tmp/skutickr-deploy-*.tar.gz
cd SkuTickr
nano docker-compose.yml         # привяжите порты к 127.0.0.1:
cp .env.example .env
openssl rand -hex 32            # вставьте в JWT_SECRET
nano .env                       # задайте CORS_ORIGINS, COOKIE_SECURE=true,
                                #     VITE_API_BASE_URL=https://skutickr.yourdomain.com
docker compose up -d --build

──────────────── в aaPanel (браузер) ───────
Website → Add site (domain: skutickr.yourdomain.com, Pure static, no DB)
Site → SSL → Let's Encrypt → Apply → Force HTTPS on
Site → Config → paste reverse proxy (Step 7)  → Save

──────────────── на сервере (shell) ──────
docker exec -it skutickr-api python -m src.cli create-user \
  --username andrey --name "Andrey" --password '...'

──────────────── в браузере ────────────
https://skutickr.yourdomain.com → log in → done
```

Подробная версия каждого шага ниже.

---

## 1. Первичный деплой

### Шаг 0 — DNS

Направьте `skutickr.yourdomain.com` → публичный IP вашего сервера (A-запись). Дождитесь окончания распространения (`dig skutickr.yourdomain.com` должен вернуть правильный IP до выпуска SSL).

### Шаг 1 — Получить код на сервер

Два варианта; выберите один.

**Вариант A — git clone** (проще всего для постоянных обновлений):

```bash
ssh your-server
cd ~
git clone https://github.com/SkuwareWMS/Skuware-WMS.git
cd Skuware-WMS/SkuTickr
```

**Вариант B — загрузить архив** (`skutickr-deploy-YYYYMMDD-HHMM.tar.gz` с вашего рабочего стола):

```bash
# С вашего Mac:
scp ~/Desktop/skutickr-deploy-*.tar.gz your-server:/tmp/

# На сервере:
ssh your-server
mkdir -p ~/apps && cd ~/apps
tar -xzf /tmp/skutickr-deploy-*.tar.gz
cd SkuTickr
```

### Шаг 2 — Привязать порты контейнеров только к localhost (и выбрать свободные)

**Критично** — без этого API и UI будут доступны напрямую из интернета, минуя nginx + TLS.

#### Проверьте, что уже занято

На вашем сервере, вероятно, есть другие Docker-контейнеры, nginx, базы данных и сервисы aaPanel на разных портах. Прежде чем остановиться на значениях по умолчанию, проверьте:

```bash
# Все порты, проброшенные любыми запущенными контейнерами Docker
docker ps --format 'table {{.Names}}\t{{.Ports}}'

# Все слушающие TCP-сокеты на хосте (включая aaPanel, MySQL, Redis и т.д.)
ss -tlnp 2>/dev/null | awk 'NR==1 || /LISTEN/'
# Запасной вариант, если ss не установлен:
netstat -tlnp 2>/dev/null | grep LISTEN

# Быстрая проверка «свободен ли конкретный порт?»
for p in 8100 5173; do
  ss -tln "sport = :$p" | grep -q LISTEN && echo "$p busy" || echo "$p free"
done
```

Если порты по умолчанию `8100` (api) и `5173` (ui) свободны, оставьте их. Если заняты, выберите любую свободную пару — например, `9100` / `9173`. Для конфликта имеет значение только **порт на стороне хоста**; внутри контейнера приложения всегда слушают `8100` и `5173`.

#### Редактируйте `docker-compose.yml`

Удачный сценарий (порты по умолчанию свободны):

```yaml
  api:
    ports:
      - "127.0.0.1:8100:8100"   # ← добавьте 127.0.0.1:
  ui:
    ports:
      - "127.0.0.1:5173:5173"   # ← добавьте 127.0.0.1:
```

Если нужны другие порты на хосте (конфликт с существующими сервисами), меняйте только **левую** часть двоеточия:

```yaml
  api:
    ports:
      - "127.0.0.1:9100:8100"   # хост 9100 → контейнер 8100
  ui:
    ports:
      - "127.0.0.1:9173:5173"   # хост 9173 → контейнер 5173
```

**Если вы изменили порт хоста, нужно также изменить два места в шаге 7** (nginx reverse proxy), чтобы они совпадали:

```nginx
location /api/ { proxy_pass http://127.0.0.1:9100; ... }
location /     { proxy_pass http://127.0.0.1:9173; ... }
```

Всё остальное — `.env`, `VITE_API_BASE_URL`, Dockerfile — остаётся на портах контейнера по умолчанию. Публичный URL (`https://skutickr.yourdomain.com`) не меняется.

### Шаг 3 — Настроить `.env`

```bash
cp .env.example .env
openssl rand -hex 32          # скопируйте вывод — он станет JWT_SECRET
nano .env
```

Задайте эти значения (замените `skutickr.yourdomain.com` на ваш реальный домен):

```dotenv
JWT_SECRET=<32-byte hex from openssl>
JWT_ACCESS_TOKEN_EXPIRE_HOURS=12
JWT_REFRESH_TOKEN_EXPIRE_DAYS=7

DATABASE_URL=sqlite+aiosqlite:////data/skutickr.db
ATTACHMENTS_DIR=/data/attachments
MAX_UPLOAD_SIZE_BYTES=26214400

CORS_ORIGINS=["https://skutickr.yourdomain.com"]

REFRESH_TOKEN_COOKIE_NAME=skutickr_refresh_token
COOKIE_SECURE=true
COOKIE_SAMESITE=lax
COOKIE_DOMAIN=

LOGIN_RATE_LIMIT=5/minute

VITE_API_BASE_URL=https://skutickr.yourdomain.com
```

**Примечания:**
- `COOKIE_SECURE=true` обязателен в проде — cookie не установятся по HTTP.
- `COOKIE_DOMAIN=` (пустое) корректно, когда UI и API работают на одном домене (так и есть, через nginx reverse proxy).
- `VITE_API_BASE_URL` читается UI на этапе сборки. Если UI и API на одном домене, это просто сам домен — RTK Query будет стучаться на `https://skutickr.yourdomain.com/api/v1/...`.

### Шаг 4 — Запустить контейнеры

```bash
docker compose up -d --build
docker ps --filter name=skutickr --format 'table {{.Names}}\t{{.Status}}'
```

Оба контейнера `skutickr-api` и `skutickr-ui` должны показывать `Up`. Проверьте локально на сервере:

```bash
curl http://127.0.0.1:8100/api/v1/health   # {"status":"ok","service":"skutickr-api"}
curl -I http://127.0.0.1:5173/             # HTTP/1.1 200
```

### Шаг 5 — Создать сайт в aaPanel

> **Что здесь означает «сайт».** В aaPanel «сайт» — это не про раздачу файлов из document root, а про то, как aaPanel управляет **nginx vhost config + SSL-сертификат + привязку домена** для одного хоста. Без создания сайта для `skutickr.yourdomain.com` aaPanel не получит nginx-блок для привязки Let's Encrypt и не будет вкладки Config для правил reverse proxy на шаге 7. Само приложение (контейнеры SkuTickr api + ui) работает отдельно через `docker compose` на `127.0.0.1:8100` и `127.0.0.1:5173`; сайт в aaPanel — это просто nginx reverse proxy перед ними.

aaPanel → **Website → Add site**:
- **Domain**: `skutickr.yourdomain.com`
- **PHP version**: выберите **Pure static** (или любой — не важно; мы переопределим стандартный `location /` на шаге 7)
- **Database**: **No**
- **Root directory**: оставьте значение по умолчанию — мы не будем раздавать оттуда файлы

Сохраните. aaPanel теперь:
- Создаёт `/www/server/panel/vhost/nginx/skutickr.yourdomain.com.conf`.
- Показывает вкладку **SSL** → используется на шаге 6.
- Показывает вкладку **Config** → сюда вставляются правила reverse proxy на шаге 7.

### Шаг 6 — Выпустить Let's Encrypt

Site → **Settings → SSL → Let's Encrypt** → **Apply**. Подождите ~30 с. Включите **Force HTTPS**.

### Шаг 7 — Конфиг reverse proxy

Встроенный в UI aaPanel reverse proxy позволяет задать только один target на сайт. SkuTickr нужно два (API + UI), поэтому редактируем nginx-конфиг напрямую.

Site → **Settings → Config** (сырой nginx-файл). Внутри блока `server { ... }` для порта 443 добавьте эти location-правила **перед** любым существующим `location /`:

```nginx
# API → FastAPI на 8100
location /api/ {
    proxy_pass http://127.0.0.1:8100;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_cookie_path / /;
    client_max_body_size 30m;          # допускает 25 МБ вложений + запас
    proxy_read_timeout 120s;
}

# Всё остальное → Vite UI на 5173
location / {
    proxy_pass http://127.0.0.1:5173;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    # Vite HMR websockets (безвредно в проде)
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
}
```

Сохраните. aaPanel перезагружает nginx автоматически; проверьте:

```bash
curl -I https://skutickr.yourdomain.com/
curl -s https://skutickr.yourdomain.com/api/v1/health
```

### Шаг 8 — Создать первого пользователя

```bash
docker exec -it skutickr-api python -m src.cli create-user \
  --username you --name "Your Name" --password 'SomethingLongAndPrivate!'
```

### Шаг 9 — Войти

Откройте `https://skutickr.yourdomain.com` → войдите. Вы должны попасть на Dashboard.

### Шаг 10 — (Опционально) Создать системного пользователя Claude

```bash
docker exec -it skutickr-api python -m src.cli create-user \
  --username claude --name "Claude Code" --password 'ClaudePassword!'
```

Один раз войдите как Claude в браузере, откройте **Settings → API tokens → Issue token**, скопируйте исходный токен `skut_…` (показывается только один раз). Вставьте его в локальное окружение Claude Code как `SKUTICKR_API_TOKEN`.

Готово. Claude теперь может обращаться к `https://skutickr.yourdomain.com/api/v1/...` откуда угодно.

---

## 2. Обновление существующего деплоя

**TL;DR:** pull кода, rebuild, готово. Миграции запускаются при старте. Данные пользователей сохраняются.

### Шаг 1 — Бэкап (всегда, перед каждым деплоем)

```bash
docker exec skutickr-api sqlite3 /data/skutickr.db ".backup /data/pre-deploy-$(date +%F-%H%M).db"
docker cp skutickr-api:/data/pre-deploy-*.db ~/backups/
```

(Опционально: также `rsync` директории вложений — но вложения редко ломаются.)

### Шаг 2 — Получить новый код

Три варианта, выберите подходящий под ваш workflow:

**Вариант A — `git pull`** (проще всего, если сервер имеет доступ к git):
```bash
cd ~/Skuware-WMS
git pull origin 20260402_andrew      # или ваша ветка
```

**Вариант B — Загрузка tarball:**
```bash
tar -xzf /tmp/skutickr-deploy-NEW.tar.gz -C ~/apps/
```

**Вариант C — FTP (быстрее всего для правок одного файла, tarball не нужен).** Полный рецепт см. в разделе «[FTP-доступ](#ftp-доступ-для-быстрой-замены-файлов)» ниже — загружайте только файлы, которые реально изменились, затем `docker compose up -d --build` как обычно.

### Шаг 3 — Rebuild + restart

```bash
cd SkuTickr
docker compose up -d --build
```

Что это делает:
- Пересобирает оба образа с новым исходником (нет кеша для ваших изменённых слоёв).
- Пересоздаёт контейнеры.
- `alembic upgrade head` запускается при старте api → применяет только те миграции, которые ещё не применены.
- Volumes (`skutickr-data`, `skutickr-attachments`) не трогаются → **все пользователи, тикеты, комментарии, вложения, уведомления сохраняются**.

### Шаг 4 — Проверка

```bash
# Миграции применены?
docker exec skutickr-api alembic current
# Должен напечатать highest revision id, например "0003 (head)"

# API healthy?
curl -s https://skutickr.yourdomain.com/api/v1/health

# Можно ли ещё войти?
curl -s -X POST https://skutickr.yourdomain.com/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"you","password":"..."}'
```

Откройте UI в **приватном/инкогнито-окне** (чтобы обойти кеш бандла браузера) и проверьте функциональность.

### Сколько это занимает?

- ~30 с для rebuild образов (Docker кеширует большинство слоёв).
- ~5 с, чтобы новые контейнеры поднялись.
- Миграции выполняются <1 с, если не затрагивают много данных.

Общий downtime: меньше минуты.

---

## 3. Откат

Если деплой что-то сломал:

```bash
# 1. Откатить код
cd ~/Skuware-WMS
git log --oneline -10          # найдите предыдущий хороший коммит
git checkout <previous-sha>

# 2. Rebuild
cd SkuTickr
docker compose up -d --build

# 3. (Если проблема была в миграции) downgrade
docker exec -it skutickr-api alembic downgrade -1
```

Если данные повреждены, восстановите БД из преддеплойного бэкапа (см. [MIGRATIONS.md §4](./MIGRATIONS.md#4-бэкап--восстановление)).

---

## 4. Типичные подводные камни деплоя

### Вход успешен, но каждая перезагрузка страницы выбрасывает меня

`COOKIE_SECURE=true`, но вы обращаетесь по HTTP. Проверьте, что **Force HTTPS** включён в aaPanel. Или временно задайте `COOKIE_SECURE=false` (только для dev — верните обратно перед публичным использованием).

### Ошибка CORS в консоли браузера

`CORS_ORIGINS` в `.env` не совпадает с доменом, который использует браузер. Должен включать схему, без trailing slash:

```
CORS_ORIGINS=["https://skutickr.yourdomain.com"]
```

Перезапустите api-контейнер после изменения:

```bash
docker compose up -d api
```

### 502 Bad Gateway на /api/v1/...

Один из контейнеров упал. Проверьте логи:

```bash
docker logs --tail 50 skutickr-api
docker logs --tail 50 skutickr-ui
```

Частая причина: некорректное значение в `.env`. Исправьте → `docker compose up -d`.

### 413 Request Entity Too Large при загрузке вложения

Значение nginx по умолчанию `client_max_body_size` — 1 МБ. Мы задали 30 МБ в конфиге reverse proxy (шаг 7). Если его нет, добавьте `client_max_body_size 30m;` внутри блока `location /api/`.

### Вложения возвращают 401, хотя я вошёл

Теги изображений (`<img src="…">`) не могут передавать заголовок `Bearer`. UI обрабатывает это, загружая картинки как blob-ы и рендеря из object URL ([widgets/AttachmentsPanel](../ui/src/widgets/AttachmentsPanel/AttachmentsPanel.tsx)). Если вы видите 401 на `/api/v1/attachments/*`, проверьте, что ваш access token всё ещё валиден (не истёк) — опрос колокольчика или другой API-вызов должны были его обновить.

### После обновления показывается старый UI-бандл

Браузер кеширует JS-бандл. Попросите пользователей сделать hard-refresh (`Cmd+Shift+R` / `Ctrl+Shift+R`) или очистить данные сайта. Для крупных раскаток переименуйте build hash — Vite делает это автоматически, когда вы переключаетесь из dev mode в `npm run build` (ещё не подключено к проду; см. «Upgrade to prod build» ниже).

### Миграция упала на полпути

Alembic оборачивает каждую миграцию в транзакцию; при сбое БД откатывается к предыдущей ревизии. Ваши варианты:

1. Отредактируйте файл миграции, чтобы исправить проблему → `docker exec -it skutickr-api alembic upgrade head`.
2. Восстановите преддеплойный бэкап БД и попробуйте деплой снова.

---

## 5. Опционально — обновление до продакшен-сборки UI

Сейчас UI раздаётся `vite dev` за nginx reverse proxy. Это работает для 3 человек, но:

- Бандл не минифицирован (медленнее first paint).
- Vite держит WebSocket открытым для HMR, который не нужен в проде.

Чтобы перейти на нормальную статическую сборку, расширьте `ui/Dockerfile` продакшен-стадией:

```dockerfile
# Build stage
FROM node:22-slim AS build
WORKDIR /app
COPY package.json ./
RUN npm ci
COPY tsconfig.json tsconfig.app.json tsconfig.node.json ./
COPY vite.config.ts ./
COPY index.html ./
COPY src ./src
RUN npm run build      # outputs /app/dist

# Serve stage
FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
```

И переключите `docker-compose.yml` на порт 80 вместо 5173. Сегодня не нужно — отложите на потом, если команда вырастет.

---

## FTP-доступ для быстрой замены файлов

Для небольших правок (фикс одного файла, подкрутка конфига, замена бандла) FTP прямо в `/www/skutickr` быстрее, чем push через git + docker rebuild. aaPanel предоставляет FTP-пользователя, который попадает сразу в папку проекта.

### Учётные данные

Текущий FTP-пользователь (настроен в aaPanel → FTP):

| Поле | Значение |
|---|---|
| Host | `154.12.224.72` |
| Port | `21` |
| User | `skutickr` |
| Password | stored with team (rotate on offboarding) |
| Root | `/www/skutickr/` — same dir as `docker-compose.yml`, `.env`, `api/`, `ui/` |

### Листинг / sanity check

```bash
# Быстрый листинг директории для проверки учёток и связности
curl -s "ftp://skutickr:PASSWORD@154.12.224.72:21/"
# Должен показать .env, docker-compose.yml, api/, ui/, CHANGELOG.md, _docs/, etc.
```

### Загрузка одного файла

`curl` нативно умеет загружать один файл. Используйте `--ftp-create-dirs`, если путь ведёт в вложенную папку, которой может не быть на сервере.

```bash
# Заменить один файл
curl --ftp-create-dirs -T ui/src/widgets/Sidebar/Sidebar.tsx \
  "ftp://skutickr:PASSWORD@154.12.224.72:21/ui/src/widgets/Sidebar/Sidebar.tsx"
```

### Загрузка множества файлов сразу

`lftp` (`brew install lftp`) намного удобнее, чем скриптовать curl в цикле. Он поддерживает зеркалирование загрузок со списком исключений в стиле `.gitignore`.

```bash
# Зеркалировать всё дерево ui/src, исключая node_modules и сборочный вывод
lftp -u skutickr,PASSWORD 154.12.224.72 <<'EOF'
  set ssl:verify-certificate no
  mirror -R --only-newer --parallel=4 \
    --exclude node_modules/ --exclude dist/ --exclude .vite/ \
    ui/src /ui/src
  bye
EOF
```

### После загрузки

FTP только пишет файлы на диск. Чтобы они вступили в силу, всё равно нужен обычный цикл «rebuild + restart»:

```bash
ssh your-server
cd /www/skutickr
docker compose up -d --build        # пересобрать оба контейнера с новыми исходниками
docker compose logs --tail 50 -f    # следить за запуском
```

Если вы правили только файлы, которые **bind-mounted** в dev override (`docker-compose.dev.yml`), Vite подхватывает их через HMR — rebuild не нужен. Но в продакшене мы не используем dev override (src запекается в образ при сборке), поэтому `--build` обязателен.

### Для чего FTP подходит

- **Hot fixes**, где разворачивание полного git + CI цикла было бы медленнее самого фикса (правки nginx/env в одну строку, подкрутка конфига).
- **Загрузка tarball-ов** в `/www/` и последующая распаковка на сервере.
- **Спасательные сценарии** (например, вы сломали `docker-compose.yml` и нужно вернуть заведомо рабочий, прежде чем `docker compose up` вообще сможет запуститься).

### Для чего FTP НЕ подходит

- Обычная фича-работа — всегда проходите через git, чтобы сохранялась история.
- Всё, что касается `.env` или секретов — их нужно редактировать прямо на сервере, а не передавать по FTP открытым текстом.
- Файлы базы данных (`skutickr.db` внутри Docker volume, а не под `/www/skutickr`).

### Отключение FTP

Когда команде больше не нужен FTP (например, все работают по SSH), отключите FTP-пользователя в aaPanel → FTP → delete user. Порт 21 + учётные данные открытым текстом — не лучшая долгосрочная поверхность; FTP — удобство, а не постоянный интерфейс.

---

## См. также

- [MIGRATIONS.md](./MIGRATIONS.md) — миграции схемы, бэкапы, восстановление.
- [README.md](../README.md) — локальная разработка.
- [CHANGELOG.md](../CHANGELOG.md) — лог фич по версиям.
