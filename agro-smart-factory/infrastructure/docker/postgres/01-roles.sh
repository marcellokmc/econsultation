#!/usr/bin/env bash
# Runs once at first container start (docker-entrypoint-initdb.d).
# asf_owner owns the schema and runs migrations; asf_app is NOT owner and has NO BYPASSRLS → RLS applies.
set -euo pipefail
: "${ASF_OWNER_PASSWORD:?ASF_OWNER_PASSWORD is required}"
: "${ASF_APP_PASSWORD:?ASF_APP_PASSWORD is required}"
DB="${ASF_DB_NAME:-asf}"
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
  -v owner_pw="$ASF_OWNER_PASSWORD" -v app_pw="$ASF_APP_PASSWORD" -v db="$DB" <<'SQL'
CREATE ROLE asf_owner LOGIN PASSWORD :'owner_pw';
CREATE ROLE asf_app LOGIN PASSWORD :'app_pw' NOSUPERUSER NOBYPASSRLS;
CREATE DATABASE :"db" OWNER asf_owner;
\c :"db"
GRANT CONNECT ON DATABASE :"db" TO asf_app;
GRANT USAGE ON SCHEMA public TO asf_app;
ALTER DEFAULT PRIVILEGES FOR ROLE asf_owner IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO asf_app;
ALTER DEFAULT PRIVILEGES FOR ROLE asf_owner IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO asf_app;
SQL
