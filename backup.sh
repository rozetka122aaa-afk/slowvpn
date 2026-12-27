#!/bin/sh
# backup: ./backup.sh
set -e
mkdir -p backups
umask 077
f="backups/slowvpn-$(date +%F-%H%M).dump"
docker compose exec -T db sh -c 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB"' > "$f"
echo "$f"
