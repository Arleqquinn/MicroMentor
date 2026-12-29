#!/bin/sh
set -eu
# The API owns its tables, but cannot create roles or administer the cluster.
psql -X -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv app_password APP_DB_PASSWORD
CREATE ROLE mentor LOGIN PASSWORD :'app_password';
GRANT CONNECT ON DATABASE micromentor TO mentor;
GRANT USAGE, CREATE ON SCHEMA public TO mentor;
SQL
