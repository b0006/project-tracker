#!/usr/bin/env bash
# Nightly backup of the project tracker (cron, root, on the Planktonic VPS):
#   - a consistent SQLite copy made with the online-backup API inside the api container,
#   - a tarball of the attachments.
# Writes to /var/lib/ulbi-tracker/data/backups and keeps 14 days. The copies live on the same
# box, so pull one off it from time to time (the `tracker-box` ssh alias, deploy/README.md
# "Box access"; the backups are root's, so read them through sudo):
#   ssh tracker-box "sudo -n cat /var/lib/ulbi-tracker/data/backups/tracker-$(date +%Y%m%d).sqlite" > tracker-$(date +%Y%m%d).sqlite
set -euo pipefail
DC="docker compose -p ulbi-tracker -f /opt/ulbi-tracker/current/deploy/compose.yml --env-file /etc/ulbi-tracker/ulbi-tracker.env"
STAMP="$(date +%Y%m%d)"
$DC exec -T api python - "$STAMP" <<'PY'
import sqlite3, sys, pathlib
src = pathlib.Path("/data/tracker.db")
out = pathlib.Path("/data/backups"); out.mkdir(exist_ok=True)
dst = out / f"tracker-{sys.argv[1]}.sqlite"
with sqlite3.connect(src) as s, sqlite3.connect(dst) as d:
    s.backup(d)
ok = sqlite3.connect(dst).execute("pragma integrity_check").fetchone()[0]
print("backup:", dst, dst.stat().st_size, "bytes, integrity", ok)
sys.exit(0 if ok == "ok" else 1)
PY
tar -C /var/lib/ulbi-tracker/data -czf "/var/lib/ulbi-tracker/data/backups/attachments-$STAMP.tar.gz" attachments
find /var/lib/ulbi-tracker/data/backups \( -name 'tracker-*.sqlite' -o -name 'attachments-*.tar.gz' \) -mtime +14 -delete
