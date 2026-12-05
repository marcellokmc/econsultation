#!/usr/bin/env bash
# Restore a backup INTO A NEW, EMPTY DATABASE (never over the live one).
# Usage: scripts/restore-db.sh backups/asf-XXXX.dump asf_restore --i-understand
# Then verify the restored data before switching the application to it.
set -euo pipefail
DUMP="${1:?dump file}"
TARGET="${2:?target database name (must not exist)}"
if [ "${3:-}" != "--i-understand" ]; then
  echo "Refus : ajoutez --i-understand. La restauration crée la base $TARGET et y charge $DUMP." >&2
  exit 2
fi
if [ "$TARGET" = "asf" ]; then echo "Refus : ne restaurez jamais sur la base de production 'asf'." >&2; exit 2; fi
sha256sum -c "$DUMP.sha256"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.yml}"
docker compose -f "$COMPOSE_FILE" exec -T postgres createdb -U postgres -O asf_owner "$TARGET"
docker compose -f "$COMPOSE_FILE" exec -T postgres pg_restore -U postgres --no-owner --role=asf_owner -d "$TARGET" < "$DUMP"
echo "Restauré dans $TARGET. Vérifiez puis basculez DATABASE_URL si nécessaire."
