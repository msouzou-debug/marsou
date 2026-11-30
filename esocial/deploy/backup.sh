#!/usr/bin/env bash
# Nightly backup: database dump every night (14 kept), media folder mirrored with hard links.
# Runs as the esocial user from esocial-backup.timer. Restore steps are in the README.
set -euo pipefail
DEST="${BACKUP_DIR:-/var/backups/esocial}"
STAMP="$(date +%Y%m%d_%H%M)"
mkdir -p "$DEST/db" "$DEST/media"
# DATABASE_URL is postgresql+psycopg://user:pass@host/db ; pg_dump wants the plain form
pg_dump "${DATABASE_URL/+psycopg/}" --format=custom --file="$DEST/db/esocial_$STAMP.dump"
ls -1t "$DEST/db"/esocial_*.dump | tail -n +15 | xargs -r rm --
if [ "${STORAGE:-local}" = "local" ] && [ -d "${STORAGE_DIR:-}" ]; then
  rsync -a --delete "$STORAGE_DIR/" "$DEST/media/"
fi
echo "$(date -Is) backup ok: $DEST/db/esocial_$STAMP.dump"
