#!/bin/sh
set -eu
mkdir -p backups
case "${1:-}" in
  backup)
    umask 077
    file="backups/orderflow-$(date -u +%Y%m%dT%H%M%SZ).dump"
    docker compose exec -T postgres sh -ec 'pg_dump -U orderflow -Fc "$POSTGRES_DB"' > "$file.partial"
    mv "$file.partial" "$file"
    echo "$file"
    ;;
  restore)
    test -f "$2"
    target="restore_$(date -u +%Y%m%d%H%M%S)"
    docker compose exec -T postgres createdb -U orderflow --maintenance-db=postgres "$target"
    docker compose exec -T postgres pg_restore -U orderflow -d "$target" --single-transaction --no-owner < "$2"
    docker compose exec -T postgres psql -U orderflow -d "$target" -c 'SELECT count(*) FROM orders'
    echo "Restored into $target"
    ;;
  *) exit 2 ;;
esac
