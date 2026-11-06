# Deploying project.affini.us

SkuTickr — Affini's project tracker — runs as **two containers** on the **affini
alpha droplet**, the same host that serves `staging.affini.us` and
`landing.affini.us`, behind that host's **shared Caddy edge**. It is NOT a
standalone host: Cloudflare only reaches the droplet on `:443`, and one Caddy
there SNI-routes every affini hostname.

This mirrors `landing/DEPLOY.md` deliberately. Where it differs, the difference
is called out — and there are three real ones.

```
push to main / workflow_dispatch
   └─ build-and-push ─ api image  ─► ghcr.io/affinius/skutickr-api:latest
   └─ build-and-push ─ ui  image  ─► ghcr.io/affinius/skutickr-ui:latest
   └─ deploy (raw ssh, gated) ─► droplet:
          docker login ghcr (ephemeral)
          run affini-skutickr-api + affini-skutickr-ui on affini-prod-network
          ensure project.affini.us route in the shared Caddyfile -> restart caddy
                                     │
   Cloudflare (proxied, Full Strict) ┘
     project.affini.us ──► affini-caddy :443 ──┬─► affini-skutickr-ui:80   (/)
                                               └─► affini-skutickr-api:8100 (/api, /auth)
```

## Three differences from landing

**1. Two containers, not one**, and the edge must split by path: `/api/*` and
`/auth/*` go to the API, everything else to the static UI. Landing needed no
path routing.

**2. State.** The API owns a SQLite file and an attachments directory, both on
named volumes (`skutickr-data`, `skutickr-attachments`). Landing is stateless —
you can delete and re-run it freely. **You cannot do that here**: destroying the
volume destroys every ticket, comment and uploaded document.

**3. The UI image is built from `ui/Dockerfile.prod`, NOT `ui/Dockerfile`.**
⚠ The default `ui/Dockerfile` runs `npm run dev` — the Vite dev server — and is
for local work only. It must never be the image that faces the internet. The
prod file is a two-stage build (node → nginx) with `no-store` on the shell,
immutable caching on hashed assets, and `X-Robots-Tag: noindex`.

⚠ `VITE_API_BASE_URL` is **baked at build time** — Vite inlines it into the
bundle. It is a `--build-arg`, not a runtime env var. Changing the API hostname
means rebuilding the UI image, not restarting a container.

## TLS

Already covered. The droplet's Cloudflare origin cert is issued for `affini.us`
+ `*.affini.us`, so **`project.affini.us` needs no new certificate**.

## The edge route

`deploy/remote-deploy.sh` adds a `project.affini.us` block to the shared
`deploy/caddy/Caddyfile` if missing (idempotent, self-healing) and then
**restarts** the edge container.

⚠ **Restart, not reload.** The edge Caddy runs with `admin off`, so
`caddy reload` (which uses the admin API) is unavailable — a Caddyfile change is
applied by restarting the container so it re-reads the mounted file. That
briefly (~1–2 s) blips **every** host on this edge, including staging and
landing, so the script restarts **only when the route actually changed**.

The same block should also live in the affini repo's `deploy/caddy/Caddyfile`
so a normal affini `/ship` converges on this config rather than reverting it.

## One-time setup

Add to this repo's **Settings → Secrets and variables → Actions**:

| Kind     | Name             | Value                                                              |
| -------- | ---------------- | ------------------------------------------------------------------ |
| Variable | `DEPLOY_ENABLED` | `true`                                                              |
| Secret   | `DEPLOY_HOST`    | the droplet IP (same as the affini repo's `DEPLOY_HOST`)            |
| Secret   | `DEPLOY_SSH_KEY` | the CI private key whose pubkey is in `deploy@droplet`               |
| Secret   | `JWT_SECRET`     | `openssl rand -hex 32` — **not** the value shipped in the zip       |

⚠ The zip this project was seeded from **shipped a committed `.env` with a real
`JWT_SECRET`**. It was rotated locally on 2026-09-03 and must never be reused.

## Users

There is **no self-signup** — accounts are created by CLI:

```bash
docker exec -it affini-skutickr-api python -m src.cli create-user \
  --username <name> --name "<Full Name>" --password '<password>'
```

Three accounts are planned: **Andrii**, **Irina**, and a **`claude`** system user
whose API token drives the importer. Counsel does not get an account.

## Relationship to .planning/

⚠ **`.planning/` is the source of truth. This app is a VIEW of it.**

`tools/import_planning.py` reads `.planning/` and creates/updates tickets. It is
idempotent (matched on the `phase:<n>` label) and one-way. The only data that
originates *here* and flows nowhere else is what Irina produces: answers to
questions, and uploaded documents.

⚠ Phase completion is read from each phase's `<phase>-VERIFICATION.md`
frontmatter, **never** from comparing plan and summary counts. `autonomous:
false` plans never get summaries, and that false signal has misrouted the
project twice. The importer encodes this; do not "simplify" it.
