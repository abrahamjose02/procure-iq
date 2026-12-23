#!/usr/bin/env bash
# Disposable cluster only. No host ports, bind mounts or application secrets.
set -euo pipefail
cd "$(dirname "$0")"
container=$(docker run -d --rm --network none --tmpfs /var/lib/postgresql/data \
  -e POSTGRES_HOST_AUTH_METHOD=trust postgres:17-alpine)
trap 'docker stop -t 1 "$container" >/dev/null' EXIT
for _ in {1..60}; do
  if docker exec "$container" pg_isready -h 127.0.0.1 -U postgres >/dev/null 2>&1; then
    break
  fi
  sleep 1
done
run_sql() {
  docker exec -i "$container" psql -X -qAt -v ON_ERROR_STOP=1 -U postgres "$@"
}
run_sql -c 'SELECT version()'
for migration in migrations/*.sql; do
  run_sql < "$migration"
done
run_sql < tests/isolation.sql
run_sql < tests/reservation_setup.sql
run_sql -v candidate=60 < tests/reserve.sql &
first=$!
run_sql -v candidate=40 < tests/reserve.sql
wait "$first"
run_sql <<'SQL'
DO $$
BEGIN
  IF (SELECT count(*) FROM pq.allocations) <> 1 THEN
    RAISE EXCEPTION 'Expected exactly one reservation';
  END IF;
  RAISE NOTICE 'PASS competing reservations for 80 accepted units';
END $$;
SQL
echo 'PASS PostgreSQL foundation'
