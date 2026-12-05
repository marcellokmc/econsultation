#!/usr/bin/env bash
# Logical backup of the PostgreSQL database (custom format, compressed) with retention.
# Usage: scripts/backup-db.sh                 (uses docker compose service "postgres")
#        PG_DUMP_CMD="pg_dump -h host -U asf_owner asf" scripts/backup-db.sh   (any other setup)
# Run BEFORE every migration in staging/production. Copy backups off-site (they contain business data).
set -euo pipefail
BACKUP_DIR="${BACKUP_DIR:-./backups}"
RETENTION="${BACKUP_RETENTION_DAYS:-14}"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.yml}"
mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="$BACKUP_DIR/asf-$STAMP.dump"
if [ -n "${PG_DUMP_CMD:-}" ]; then
  $PG_DUMP_CMD --format=custom --no-owner > "$OUT"
else
  docker compose -f "$COMPOSE_FILE" exec -T postgres pg_dump -U postgres --format=custom --no-owner asf > "$OUT"
fi
chmod 600 "$OUT"
sha256sum "$OUT" > "$OUT.sha256"
# integrity check: the archive must be readable
if command -v pg_restore >/dev/null 2>&1; then pg_restore --list "$OUT" > /dev/null; fi
find "$BACKUP_DIR" -name 'asf-*.dump*' -type f -mtime "+$RETENTION" -delete
echo "Sauvegarde OK : $OUT ($(du -h "$OUT" | cut -f1))"
