# SkuTickr — Deployment Guide (aaPanel)

**Prereqs:** server with Docker + Docker Compose + aaPanel installed, a domain pointed at the server.

This doc covers:

1. **Initial deploy** — ship SkuTickr to a fresh server.
2. **Update existing deployment** — push new code, migrations run automatically, data preserved.
3. **Rollback**.
4. **Common deploy gotchas**.

---

## Architecture on the server (read this first)

SkuTickr lives in **two separate places** on the server. They are not the same directory.

```
1. Code + Docker                       2. aaPanel website
   ─────────────                          ─────────────
   ~/apps/SkuTickr/                       /www/wwwroot/skutickr.yourdomain.com/
     api/                                   (empty — aaPanel created it but
     ui/                                     we don't serve files from here)
     docker-compose.yml
     .env                               aaPanel's job:
                                          - own the nginx vhost config
   Docker runs containers here:           - own the SSL cert
     skutickr-api → 127.0.0.1:8100        - reverse-proxy / → 127.0.0.1:5173
     skutickr-ui  → 127.0.0.1:5173                     /api/ → 127.0.0.1:8100
```

**Why this split?** aaPanel's "website" model is designed for serving files from a document root (classic PHP). SkuTickr is a Dockerized app that runs its own servers on localhost ports. The nginx vhost aaPanel creates for you is just a reverse proxy in front of those Docker containers — the website's document root stays empty.

**Practical implication:** you will **extract the deploy archive to a directory you control** (e.g. `~/apps/SkuTickr` or `~/Skuware-WMS/SkuTickr` if you `git clone`). You will **not** unpack it into `/www/wwwroot/skutickr.yourdomain.com/`. The two locations are independent.

### Where things actually live on the server

| Path | Contents | Who owns it |
|---|---|---|
| `~/apps/SkuTickr/` | Your source code, `.env`, `docker-compose.yml` | You / manual |
| `/www/wwwroot/skutickr.yourdomain.com/` | Empty — aaPanel created it but nothing serves from here | aaPanel created |
| `/www/server/panel/vhost/nginx/skutickr.yourdomain.com.conf` | nginx vhost — the reverse proxy rules live here | aaPanel manages |
| Docker volume `skutickr-data` | SQLite DB (`skutickr.db`) | Docker |
| Docker volume `skutickr-attachments` | Uploaded attachment files (UUID-named) | Docker |

---

## At a glance — the 10-minute path

```
──────────────── on your Mac ────────────────
scp ~/Desktop/skutickr-deploy-*.tar.gz your-server:/tmp/

──────────────── on the server (shell) ──────
mkdir -p ~/apps && cd ~/apps
tar -xzf /tmp/skutickr-deploy-*.tar.gz
cd SkuTickr
nano docker-compose.yml         # prefix ports with 127.0.0.1:
cp .env.example .env
openssl rand -hex 32            # paste into JWT_SECRET
nano .env                       # set CORS_ORIGINS, COOKIE_SECURE=true,
                                #     VITE_API_BASE_URL=https://skutickr.yourdomain.com
docker compose up -d --build

──────────────── in aaPanel (browser) ───────
Website → Add site (domain: skutickr.yourdomain.com, Pure static, no DB)
Site → SSL → Let's Encrypt → Apply → Force HTTPS on
Site → Config → paste reverse proxy (Step 7)  → Save

──────────────── on the server (shell) ──────
docker exec -it skutickr-api python -m src.cli create-user \
  --username andrey --name "Andrey" --password '...'

──────────────── in your browser ────────────
https://skutickr.yourdomain.com → log in → done
```

The detailed version of every step is below.

---

## 1. Initial deploy

### Step 0 — DNS

Point `skutickr.yourdomain.com` → your server's public IP (A record). Let propagation finish (`dig skutickr.yourdomain.com` should return the right IP before issuing SSL).

### Step 1 — Get the code on the server

Two options; pick one.

**Option A — git clone** (easiest for ongoing updates):

```bash
ssh your-server
cd ~
git clone https://github.com/SkuwareWMS/Skuware-WMS.git
cd Skuware-WMS/SkuTickr
```

**Option B — upload the archive** (`skutickr-deploy-YYYYMMDD-HHMM.tar.gz` from your Desktop):

```bash
# From your Mac:
scp ~/Desktop/skutickr-deploy-*.tar.gz your-server:/tmp/

# On the server:
ssh your-server
mkdir -p ~/apps && cd ~/apps
tar -xzf /tmp/skutickr-deploy-*.tar.gz
cd SkuTickr
```

### Step 2 — Bind container ports to localhost only (and pick free ones)

**Critical** — without this the API and UI would be reachable directly on the internet, bypassing nginx + TLS.

#### Check what's already in use

Your server probably has other Docker containers, nginx, databases, and aaPanel services on various ports. Before committing to defaults, check:

```bash
# Every port currently mapped by any running Docker container
docker ps --format 'table {{.Names}}\t{{.Ports}}'

# Every listening TCP socket on the host (includes aaPanel, MySQL, Redis, etc.)
ss -tlnp 2>/dev/null | awk 'NR==1 || /LISTEN/'
# fallback if ss isn't installed:
netstat -tlnp 2>/dev/null | grep LISTEN

# Quick "is this specific port free?" check
for p in 8100 5173; do
  ss -tln "sport = :$p" | grep -q LISTEN && echo "$p busy" || echo "$p free"
done
```

If the defaults `8100` (api) and `5173` (ui) are free, keep them. If busy, pick any free pair — e.g. `9100` / `9173`. Only the **host-side** port matters for the clash; inside the container the apps always listen on `8100` and `5173`.

#### Edit `docker-compose.yml`

Happy path (defaults free):

```yaml
  api:
    ports:
      - "127.0.0.1:8100:8100"   # ← add 127.0.0.1:
  ui:
    ports:
      - "127.0.0.1:5173:5173"   # ← add 127.0.0.1:
```

If you need different host ports (collision with existing services), only change the **left** side of the colon:

```yaml
  api:
    ports:
      - "127.0.0.1:9100:8100"   # host 9100 → container 8100
  ui:
    ports:
      - "127.0.0.1:9173:5173"   # host 9173 → container 5173
```

**If you changed the host port, you must also change two places in Step 7** (nginx reverse proxy) to match:

```nginx
location /api/ { proxy_pass http://127.0.0.1:9100; ... }
location /     { proxy_pass http://127.0.0.1:9173; ... }
```

Everything else — `.env`, `VITE_API_BASE_URL`, the Dockerfile — stays on the default container ports. The public URL (`https://skutickr.yourdomain.com`) is unaffected.

### Step 3 — Configure `.env`

```bash
cp .env.example .env
openssl rand -hex 32          # copy the output — becomes JWT_SECRET
nano .env
```

Set these values (replace `skutickr.yourdomain.com` with your real domain):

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

**Notes:**
- `COOKIE_SECURE=true` is mandatory in prod — cookies won't set over HTTP.
- `COOKIE_DOMAIN=` (blank) is correct when UI and API share the same domain (they do, via the nginx reverse proxy).
- `VITE_API_BASE_URL` is read by the UI at build time. If UI and API share the domain, this is just the domain itself — RTK Query will hit `https://skutickr.yourdomain.com/api/v1/...`.

### Step 4 — Start the containers

```bash
docker compose up -d --build
docker ps --filter name=skutickr --format 'table {{.Names}}\t{{.Status}}'
```

Both `skutickr-api` and `skutickr-ui` should show `Up`. Verify locally on the server:

```bash
curl http://127.0.0.1:8100/api/v1/health   # {"status":"ok","service":"skutickr-api"}
curl -I http://127.0.0.1:5173/             # HTTP/1.1 200
```

### Step 5 — Create the aaPanel website

> **What "website" means here.** In aaPanel, "website" is not about serving files from a document root — it's the handle aaPanel uses to manage **an nginx vhost config + SSL cert + domain binding** for one hostname. Without creating a website for `skutickr.yourdomain.com`, aaPanel has no nginx block to attach Let's Encrypt to, and no Config tab for the reverse proxy rules in Step 7. The actual app (SkuTickr api + ui containers) runs separately via `docker compose` on `127.0.0.1:8100` and `127.0.0.1:5173`; the aaPanel website is just the nginx reverse proxy in front of them.

aaPanel → **Website → Add site**:
- **Domain**: `skutickr.yourdomain.com`
- **PHP version**: choose **Pure static** (or any — doesn't matter; we override the default `location /` in Step 7)
- **Database**: **No**
- **Root directory**: accept the default — we won't serve any files from there

Save. aaPanel now:
- Creates `/www/server/panel/vhost/nginx/skutickr.yourdomain.com.conf`.
- Exposes an **SSL** tab → used in Step 6.
- Exposes a **Config** tab → where you paste the reverse proxy rules in Step 7.

### Step 6 — Issue Let's Encrypt

Site → **Settings → SSL → Let's Encrypt** → **Apply**. Wait ~30s. Toggle **Force HTTPS** on.

### Step 7 — Reverse proxy config

aaPanel's UI-based reverse proxy only holds one target per site. SkuTickr needs two (API + UI), so edit the nginx config directly.

Site → **Settings → Config** (raw nginx file). Inside the `server { ... }` block for port 443, add these location rules **before** any existing `location /`:

```nginx
# API → FastAPI on 8100
location /api/ {
    proxy_pass http://127.0.0.1:8100;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_cookie_path / /;
    client_max_body_size 30m;          # allow 25 MB attachments + headroom
    proxy_read_timeout 120s;
}

# Everything else → Vite UI on 5173
location / {
    proxy_pass http://127.0.0.1:5173;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    # Vite HMR websockets (harmless in prod)
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
}
```

Save. aaPanel reloads nginx automatically; confirm:

```bash
curl -I https://skutickr.yourdomain.com/
curl -s https://skutickr.yourdomain.com/api/v1/health
```

### Step 8 — Create the first user

```bash
docker exec -it skutickr-api python -m src.cli create-user \
  --username you --name "Your Name" --password 'SomethingLongAndPrivate!'
```

### Step 9 — Log in

Browse to `https://skutickr.yourdomain.com` → log in. You should land on the Dashboard.

### Step 10 — (Optional) Create the Claude system user

```bash
docker exec -it skutickr-api python -m src.cli create-user \
  --username claude --name "Claude Code" --password 'ClaudePassword!'
```

Log in as Claude once in the browser, open **Settings → API tokens → Issue token**, copy the raw `skut_…` token (shown once only). Paste into your local Claude Code env as `SKUTICKR_API_TOKEN`.

Done. Claude can now hit `https://skutickr.yourdomain.com/api/v1/...` from anywhere.

---

## 2. Updating an existing deployment

**TL;DR:** pull code, rebuild, done. Migrations run on startup. User data persists.

### Step 1 — Backup (always, before every deploy)

```bash
docker exec skutickr-api sqlite3 /data/skutickr.db ".backup /data/pre-deploy-$(date +%F-%H%M).db"
docker cp skutickr-api:/data/pre-deploy-*.db ~/backups/
```

(Optional: also `rsync` the attachments dir — but attachments rarely break.)

### Step 2 — Get the new code

Three options, pick the one that matches your workflow:

**Option A — `git pull` (simplest if the server has git access):**
```bash
cd ~/Skuware-WMS
git pull origin 20260402_andrew      # or whatever your branch is
```

**Option B — Tarball upload:**
```bash
tar -xzf /tmp/skutickr-deploy-NEW.tar.gz -C ~/apps/
```

**Option C — FTP (fastest for single-file edits, no tarball needed).** See "[FTP access](#ftp-access-for-quick-file-replacement)" below for the full recipe — upload only the files that actually changed, then `docker compose up -d --build` as usual.

### Step 3 — Rebuild + restart

```bash
cd SkuTickr
docker compose up -d --build
```

What this does:
- Rebuilds both images with the new source (no cache for your edited layers).
- Recreates the containers.
- `alembic upgrade head` runs on api startup → applies only the migrations that weren't applied yet.
- Volumes (`skutickr-data`, `skutickr-attachments`) are untouched → **all users, tickets, comments, attachments, notifications preserved**.

### Step 4 — Verify

```bash
# Migrations applied?
docker exec skutickr-api alembic current
# Should print the highest revision id, e.g. "0003 (head)"

# API healthy?
curl -s https://skutickr.yourdomain.com/api/v1/health

# Can you still log in?
curl -s -X POST https://skutickr.yourdomain.com/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"you","password":"..."}'
```

Open the UI in a **private/incognito window** (to bypass the browser's bundle cache) and verify the features.

### How long does this take?

- ~30s to rebuild images (Docker caches most layers).
- ~5s for the new containers to come up.
- Migrations run in <1s unless they touch a lot of data.

Total downtime: under a minute.

---

## 3. Rollback

If a deploy breaks things:

```bash
# 1. Roll code back
cd ~/Skuware-WMS
git log --oneline -10          # find the previous good commit
git checkout <previous-sha>

# 2. Rebuild
cd SkuTickr
docker compose up -d --build

# 3. (If migration was the problem) downgrade
docker exec -it skutickr-api alembic downgrade -1
```

If data is corrupted, restore DB from the pre-deploy backup (see [MIGRATIONS.md §4](./MIGRATIONS.md#4-backup--restore)).

---

## 4. Common deploy gotchas

### Login succeeds but every page reload kicks me out

`COOKIE_SECURE=true` but you're accessing over HTTP. Check **Force HTTPS** is enabled in aaPanel. Or temporarily set `COOKIE_SECURE=false` (dev only — revert before public use).

### CORS error in browser console

`CORS_ORIGINS` in `.env` doesn't match the domain the browser used. Must include scheme, no trailing slash:

```
CORS_ORIGINS=["https://skutickr.yourdomain.com"]
```

Restart the api container after changing:

```bash
docker compose up -d api
```

### 502 Bad Gateway on /api/v1/...

One of the containers died. Check logs:

```bash
docker logs --tail 50 skutickr-api
docker logs --tail 50 skutickr-ui
```

Common cause: a bad `.env` value. Fix → `docker compose up -d`.

### 413 Request Entity Too Large on attachment upload

nginx's default `client_max_body_size` is 1 MB. We set 30 MB in the reverse proxy config (step 7). If missing, add `client_max_body_size 30m;` inside the `location /api/` block.

### Attachments return 401 even though I'm logged in

Image tags (`<img src="…">`) can't attach a `Bearer` header. The UI handles this by fetching images as blobs and rendering from object URLs ([widgets/AttachmentsPanel](../ui/src/widgets/AttachmentsPanel/AttachmentsPanel.tsx)). If you see 401 on `/api/v1/attachments/*`, check your access token is still valid (not expired) — the bell polling or another API call should have refreshed it.

### Old UI bundle still showing after update

Browser caches the JS bundle. Ask users to hard-refresh (`Cmd+Shift+R` / `Ctrl+Shift+R`) or clear site data. For bigger rollouts, rename the build hash — Vite does this automatically when you switch from dev mode to `npm run build` (not yet wired into prod; see "Upgrade to prod build" below).

### Migration failed midway

Alembic wraps each migration in a transaction; on failure the DB rolls back to the previous revision. Your options:

1. Edit the migration file to fix the problem → `docker exec -it skutickr-api alembic upgrade head`.
2. Restore the pre-deploy DB backup and try the deploy again.

---

## 5. Optional — upgrade to a prod UI build

Currently the UI is served by `vite dev` behind the nginx reverse proxy. That works for 3 people but:

- The bundle is unminified (slower first paint).
- Vite keeps a WebSocket open for HMR that we don't need in prod.

To switch to a proper static build, extend `ui/Dockerfile` with a prod stage:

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

And switch `docker-compose.yml` to target port 80 instead of 5173. Not needed today — flag for later if the team grows.

---

## FTP access for quick file replacement

For small edits (one-file fixes, config tweaks, replacing a bundle), FTP straight into `/www/skutickr` is faster than pushing through git + docker rebuild. aaPanel exposes an FTP user that drops directly into the project folder.

### Credentials

Current FTP user (configured in aaPanel → FTP):

| Field | Value |
|---|---|
| Host | `154.12.224.72` |
| Port | `21` |
| User | `skutickr` |
| Password | stored with team (rotate on offboarding) |
| Root | `/www/skutickr/` — same dir as `docker-compose.yml`, `.env`, `api/`, `ui/` |

### Listing / sanity check

```bash
# Quick directory listing to verify creds + connectivity
curl -s "ftp://skutickr:PASSWORD@154.12.224.72:21/"
# Should show .env, docker-compose.yml, api/, ui/, CHANGELOG.md, _docs/, etc.
```

### Uploading a single file

`curl` handles single-file uploads natively. Use `--ftp-create-dirs` if the path goes into a nested folder that might not exist on the server.

```bash
# Replace one file
curl --ftp-create-dirs -T ui/src/widgets/Sidebar/Sidebar.tsx \
  "ftp://skutickr:PASSWORD@154.12.224.72:21/ui/src/widgets/Sidebar/Sidebar.tsx"
```

### Uploading many files at once

`lftp` (`brew install lftp`) is way nicer than scripting curl in a loop. It supports mirror uploads with a `.gitignore`-style exclude list.

```bash
# Mirror the whole ui/src tree, excluding node_modules and build output
lftp -u skutickr,PASSWORD 154.12.224.72 <<'EOF'
  set ssl:verify-certificate no
  mirror -R --only-newer --parallel=4 \
    --exclude node_modules/ --exclude dist/ --exclude .vite/ \
    ui/src /ui/src
  bye
EOF
```

### After the upload

FTP only writes files to disk. To make them live you still need the normal "rebuild + restart" cycle:

```bash
ssh your-server
cd /www/skutickr
docker compose up -d --build        # rebuild both containers with the new src
docker compose logs --tail 50 -f    # watch it come up
```

If you only edited files that are **bind-mounted** in the dev override (`docker-compose.dev.yml`), Vite picks them up via HMR — no rebuild needed. But in production we don't use the dev override (src is baked into the image at build time), so `--build` is required.

### What FTP is good for

- **Hot fixes** where spinning up a full git + CI cycle would be slower than the fix itself (one-line nginx/env changes, tweaking a config).
- **Uploading tarballs** to `/www/` and then extracting on the server.
- **Rescue scenarios** (e.g. you broke `docker-compose.yml`, need to put a known-good one back before `docker compose up` can even run).

### What FTP is NOT good for

- Normal feature work — always go through git so history is preserved.
- Anything touching `.env` or secrets — those should be edited on the server directly, not shuffled over FTP in cleartext.
- Database files (`skutickr.db` is inside a Docker volume, not under `/www/skutickr`).

### Disabling FTP

When the team no longer needs it (e.g. everyone's on SSH), disable the FTP user in aaPanel → FTP → delete user. Port 21 + cleartext credentials is not a great long-term surface; FTP is a convenience, not a permanent interface.

---

## See also

- [MIGRATIONS.md](./MIGRATIONS.md) — schema migrations, backups, restores.
- [README.md](../README.md) — local dev setup.
- [CHANGELOG.md](../CHANGELOG.md) — feature log per version.
