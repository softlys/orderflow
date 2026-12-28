# Backup and recovery

For the local Compose project run `make backup` or `sh scripts/db.sh backup`. It writes a custom PostgreSQL archive under backups with restricted permissions. The archive includes business files stored in PostgreSQL. It excludes Redis FSM state and environment credentials. Encrypt off-host copies separately and verify a recovery drill on a schedule.

Run `make restore FILE=backups/your-file.dump`. Restore always creates a new database whose name begins with restore_. Compare row counts, order totals, payment balances, attachments and migration revision against the source before considering cutover. Use a separate project for production drills. Supply the correct COMPOSE_PROJECT_NAME and COMPOSE_FILE when targeting a non-default project.

On Windows the following uses binary paths inside the container to avoid shell redirection issues.

~~~powershell
docker compose exec postgres sh -c 'pg_dump -U orderflow -Fc -f /tmp/demo.dump "$POSTGRES_DB"'
docker compose cp postgres:/tmp/demo.dump ./demo.dump
docker compose exec postgres createdb -U orderflow --maintenance-db=postgres restore_check
docker compose exec postgres pg_restore -U orderflow -d restore_check --single-transaction --no-owner /tmp/demo.dump
~~~

Use a fresh name for each drill. Protect and remove the temporary copies after verification. Never run the demo reset against a customer deployment.
