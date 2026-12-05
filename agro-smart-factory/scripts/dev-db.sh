#!/usr/bin/env bash
# Creates local PostgreSQL roles and databases for development and tests.
# Owner role runs migrations; app role is NOT owner and has NO BYPASSRLS, so RLS applies.
# Passwords below are local-development-only defaults (override via env).
set -euo pipefail
OWNER_PW="${ASF_OWNER_PASSWORD:-asf_owner_dev}"
APP_PW="${ASF_APP_PASSWORD:-asf_app_dev}"
PSQL="${PSQL:-sudo -u postgres psql -v ON_ERROR_STOP=1}"
if [ "$(id -u)" = "0" ]; then PSQL="su postgres -c 'psql -v ON_ERROR_STOP=1'"; fi

run_sql() { if [ "$(id -u)" = "0" ]; then su postgres -c "psql -v ON_ERROR_STOP=1 -q" <<<"$1"; else sudo -u postgres psql -v ON_ERROR_STOP=1 -q <<<"$1"; fi; }

run_sql "DO \$\$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='asf_owner') THEN
    CREATE ROLE asf_owner LOGIN PASSWORD '${OWNER_PW}';
  END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='asf_app') THEN
    CREATE ROLE asf_app LOGIN PASSWORD '${APP_PW}' NOSUPERUSER NOBYPASSRLS;
  END IF;
END \$\$;
ALTER ROLE asf_owner CREATEDB;"

for db in asf_dev asf_test; do
  if ! run_sql "SELECT 1" >/dev/null 2>&1; then exit 1; fi
  exists=$(if [ "$(id -u)" = "0" ]; then su postgres -c "psql -tAc \"SELECT 1 FROM pg_database WHERE datname='$db'\""; else sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='$db'"; fi)
  if [ "$exists" != "1" ]; then run_sql "CREATE DATABASE $db OWNER asf_owner;"; fi
  run_sql "\\c $db
GRANT CONNECT ON DATABASE $db TO asf_app;
GRANT USAGE ON SCHEMA public TO asf_app;
ALTER DEFAULT PRIVILEGES FOR ROLE asf_owner IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO asf_app;
ALTER DEFAULT PRIVILEGES FOR ROLE asf_owner IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO asf_app;"
done
echo "OK: roles asf_owner / asf_app, databases asf_dev / asf_test"
