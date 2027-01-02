#!/bin/sh
set -eu

ADMIN_USER="${POSTGRES_USER:?POSTGRES_USER is required}"
APP_USER="${POSTGRES_APP_USER:-uh_pos_app}"
APP_PASSWORD="${POSTGRES_APP_PASSWORD:?POSTGRES_APP_PASSWORD is required}"
MIGRATION_USER="${POSTGRES_MIGRATION_USER:-uh_pos_migration}"
MIGRATION_PASSWORD="${POSTGRES_MIGRATION_PASSWORD:?POSTGRES_MIGRATION_PASSWORD is required}"
SECURITY_OWNER="${POSTGRES_SECURITY_OWNER:-uh_pos_security_owner}"
REGISTRATION_OWNER="${POSTGRES_REGISTRATION_OWNER:-uh_pos_registration_owner}"
STAFF_MEMBERSHIP_OWNER="${POSTGRES_STAFF_MEMBERSHIP_OWNER:-uh_pos_staff_membership_owner}"
DATABASE="${POSTGRES_DB:?POSTGRES_DB is required}"

if [ "$APP_USER" = "$MIGRATION_USER" ] ||
   [ "$APP_USER" = "$ADMIN_USER" ] ||
   [ "$MIGRATION_USER" = "$ADMIN_USER" ] ||
   [ "$SECURITY_OWNER" = "$APP_USER" ] ||
   [ "$SECURITY_OWNER" = "$MIGRATION_USER" ] ||
   [ "$SECURITY_OWNER" = "$ADMIN_USER" ] ||
   [ "$REGISTRATION_OWNER" = "$APP_USER" ] ||
   [ "$REGISTRATION_OWNER" = "$MIGRATION_USER" ] ||
   [ "$REGISTRATION_OWNER" = "$SECURITY_OWNER" ] ||
   [ "$REGISTRATION_OWNER" = "$ADMIN_USER" ] ||
   [ "$STAFF_MEMBERSHIP_OWNER" = "$APP_USER" ] ||
   [ "$STAFF_MEMBERSHIP_OWNER" = "$MIGRATION_USER" ] ||
   [ "$STAFF_MEMBERSHIP_OWNER" = "$SECURITY_OWNER" ] ||
   [ "$STAFF_MEMBERSHIP_OWNER" = "$REGISTRATION_OWNER" ] ||
   [ "$STAFF_MEMBERSHIP_OWNER" = "$ADMIN_USER" ]; then
  echo "Admin, migration, application, security-owner, registration-owner, and staff-membership-owner role names must be distinct." >&2
  exit 1
fi

psql -v ON_ERROR_STOP=1 --username "$ADMIN_USER" --dbname "$DATABASE" \
  --set=app_user="$APP_USER" \
  --set=app_password="$APP_PASSWORD" \
  --set=migration_user="$MIGRATION_USER" \
  --set=migration_password="$MIGRATION_PASSWORD" \
  --set=security_owner="$SECURITY_OWNER" \
  --set=registration_owner="$REGISTRATION_OWNER" \
  --set=staff_membership_owner="$STAFF_MEMBERSHIP_OWNER" \
  --set=database="$DATABASE" <<'SQL'
SELECT format(
  'CREATE ROLE %I LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD %L',
  :'app_user',
  :'app_password'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'app_user')
\gexec

ALTER ROLE :"app_user"
  LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT
  PASSWORD :'app_password';

SELECT format(
  'CREATE ROLE %I LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD %L',
  :'migration_user',
  :'migration_password'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'migration_user')
\gexec

ALTER ROLE :"migration_user"
  LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT
  PASSWORD :'migration_password';

SELECT format(
  'CREATE ROLE %I NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT',
  :'security_owner'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'security_owner')
\gexec

ALTER ROLE :"security_owner"
  NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT;

SELECT format(
  'CREATE ROLE %I NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT',
  :'registration_owner'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'registration_owner')
\gexec

ALTER ROLE :"registration_owner"
  NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT;

SELECT format(
  'CREATE ROLE %I NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT',
  :'staff_membership_owner'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'staff_membership_owner')
\gexec

ALTER ROLE :"staff_membership_owner"
  NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT;

GRANT :"security_owner" TO :"migration_user";
GRANT :"registration_owner" TO :"migration_user";
GRANT :"staff_membership_owner" TO :"migration_user";
GRANT CONNECT ON DATABASE :"database" TO :"app_user", :"migration_user";
GRANT CREATE ON DATABASE :"database" TO :"migration_user";
GRANT CREATE ON DATABASE :"database" TO :"security_owner";
GRANT USAGE ON SCHEMA public TO :"app_user";
GRANT USAGE ON SCHEMA public TO :"registration_owner";
GRANT USAGE ON SCHEMA public TO :"staff_membership_owner";
GRANT USAGE, CREATE ON SCHEMA public TO :"migration_user";
CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public;
GRANT USAGE ON SCHEMA public TO :"security_owner";
GRANT EXECUTE ON FUNCTION public.hmac(bytea, bytea, text) TO :"security_owner";
SQL
