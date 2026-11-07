# Deploying the project tracker: https://ulbi.soadap.com

It runs on the shared DigitalOcean droplet (`164.90.135.230`), behind its shared Caddy edge. This is the same pattern as kopkocrm and os-crm: one site file on the edge, one alias on the `edge` network, no host ports, and Cloudflare in front (proxied, with the origin certificate on the edge).

```
browser / MCP client --https--> Cloudflare (proxied) --https--> edge (caddy, /srv/edge/caddy/sites/ulbi.caddy)
   --http, docker network `edge`, alias ulbi-web--> ulbi-tracker-ui-1 (nginx: SPA, /api + /mcp -> api)
   --http, project network--> ulbi-tracker-api-1 (FastAPI + SQLite in /var/lib/ulbi-tracker/data)
```

| What | Where |
|---|---|
| Compose file | `deploy/compose.yml`, project `ulbi-tracker` |
| Settings and secrets | `/etc/ulbi-tracker/ulbi-tracker.env` (root 0600). Written once by `remote-install.sh`; `JWT_SECRET` is generated on the box |
| Releases | `/opt/ulbi-tracker/releases/<stamp>-<sha>`, `/opt/ulbi-tracker/current` |
| Data | `/var/lib/ulbi-tracker/data/tracker.db`, `attachments/`, `backups/` |
| Edge site | `deploy/edge/ulbi.caddy` → `/srv/edge/caddy/sites/ulbi.caddy` via `install-edge-site.sh` |
| First admin password | `../_secrets/tracker-admin.md` on the Mac (0600, outside the repo). Move it to a password manager |

## Deploy

DNS, zone `soadap.com`: `A  ulbi  164.90.135.230  Proxied`. It was created 2026-11-06 with `CLOUDFLARE_EMAIL=<account e-mail> deploy/scripts/dns.sh`, which reads the Global API Key from `~/.cloudflare/globalApiKey` and is idempotent (`--check` only lists). The zone's SSL/TLS mode stays Full (strict).

```bash
deploy/scripts/deploy.sh --dry-run   # the plan, no ssh
deploy/scripts/deploy.sh             # ssh key to root@164.90.135.230
```

The first run writes the env file, starts the stack, installs the edge site and creates the admin user. Later runs ship a new release and keep the env file and the data.

## Notes

- MCP URL: use `/mcp/` with the trailing slash. `/mcp` answers 307 to `/mcp/`.
- The 401 advertises `/.well-known/oauth-protected-resource/mcp`, but the SDK serves it under `/mcp/.well-known/…`, so the advertised path is 404. This is harmless: auth is a personal token, not OAuth, and the client configs send the `Authorization` header.

## Day to day

- Logs: `ssh root@164.90.135.230 docker logs --tail 100 ulbi-tracker-api-1` (or `ulbi-tracker-ui-1`).
- Health: `curl https://ulbi.soadap.com/api/v1/health`.
- Create a user: Users page in the UI, or
  `docker compose -p ulbi-tracker -f /opt/ulbi-tracker/current/deploy/compose.yml --env-file /etc/ulbi-tracker/ulbi-tracker.env exec api python -m src.cli create-user -u <login> -n "<Name>" --role member` (prints a one-time temporary password; `reset-password -u <login>` issues a new one)
- Backups: `/etc/cron.d/ulbi-tracker-backup` runs at 04:40. It makes a SQLite online backup and an attachments tarball, and keeps 14 days in `/var/lib/ulbi-tracker/data/backups`.
- Pre-deploy snapshots: before `compose up` (when the new api runs `alembic upgrade head`), `remote-install.sh` writes `/var/lib/ulbi-tracker/data/backups/pre-deploy-<release>.sqlite`. It uses the SQLite online backup in a throwaway container from the new api image, checks integrity, and keeps the last 5. The deploy log prints the alembic revision of each snapshot. If the snapshot fails, the deploy stops before anything changed.

## Rollback and removal

- Previous release: `cd /opt/ulbi-tracker/releases/<older> && RELEASE=<older> docker compose -p ulbi-tracker -f deploy/compose.yml --env-file /etc/ulbi-tracker/ulbi-tracker.env up -d --build`.
- **Previous release when the failed one migrated the schema:** the old code must also get the old schema back. Restore the snapshot taken right before the failed release (`pre-deploy-<failed-release>.sqlite`). Writes made since that deploy are lost, so check the time first. Then start the older release:
  ```bash
  DC="docker compose -p ulbi-tracker -f /opt/ulbi-tracker/current/deploy/compose.yml --env-file /etc/ulbi-tracker/ulbi-tracker.env"
  D=/var/lib/ulbi-tracker/data
  $DC stop api                                   # nothing may write while the file is swapped
  cp -p "$D/tracker.db" "$D/backups/before-restore-$(date +%Y%m%d-%H%M%S).sqlite"
  cp "$D/backups/pre-deploy-<failed-release>.sqlite" "$D/tracker.db"
  rm -f "$D/tracker.db-wal" "$D/tracker.db-shm"  # they belong to the replaced file
  # then the "Previous release" command above, with <older> = the release before the failed one
  ```
  If `current` already points at the failed release, the `$DC` path still works: only the api service is stopped.
- Take the site off the edge (never restart the edge itself):
  `flock /run/lock/edge-reload.lock sh -c 'rm -f /srv/edge/caddy/sites/ulbi.caddy && docker exec edge caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile'`

## Box contract (same as kopkocrm and os-crm)

- One file under `/srv/edge/caddy/sites/`, addressed only through our own alias `ulbi-web`. Snippet names are prefixed `ulbi-`.
- That file is validated in a candidate copy using the edge's own image before an atomic install under `/run/lock/edge-reload.lock`.
- Never restart or recreate the edge. Never touch another project's file. Change nothing host-wide.

## ⚠ Russia

Most of the team is in Russia. Since mid-2025 Russian ISPs have throttled Cloudflare-proxied sites: connections stall after about 16 KB. Some DigitalOcean ranges are also reported throttled. Check this from team members' home connections in week 1:
1. Does the UI load?
2. Does an attachment upload work?
3. Does an MCP client stay connected?

Fallback: put the tracker on a Russian VPS, or a Russian reverse proxy, with DNS-only and Let's Encrypt. This droplet's 443 only accepts Cloudflare, so that fallback can't run here.
