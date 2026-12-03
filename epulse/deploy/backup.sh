#!/usr/bin/env bash
# Nightly backup: database dump every night (14 kept). Runs as the epulse user from epulse-backup.timer.
set -euo pipefail
DEST="${BACKUP_DIR:-/var/backups/epulse}"
STAMP="$(date +%Y%m%d_%H%M)"
mkdir -p "$DEST/db"
# DATABASE_URL is postgresql+psycopg://user:pass@host/db ; pg_dump wants the plain form
pg_dump "${DATABASE_URL/+psycopg/}" --format=custom --file="$DEST/db/epulse_$STAMP.dump"
ls -1t "$DEST/db"/epulse_*.dump | tail -n +15 | xargs -r rm --
echo "$(date -Is) backup ok: $DEST/db/epulse_$STAMP.dump"
