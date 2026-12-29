#!/usr/bin/env bash
# A throwaway admin account in this job's own Oracle container. Its password is made up and masked.
set -euo pipefail
ADMIN_PW="P$(openssl rand -hex 12)"
echo "::add-mask::$ADMIN_PW"
docker exec -i "$CONTAINER" sqlplus -s / as sysdba <<SQL
WHENEVER SQLERROR EXIT FAILURE
ALTER SESSION SET CONTAINER = FREEPDB1;
CREATE USER ub_admin IDENTIFIED BY "$ADMIN_PW";
GRANT DBA, ALTER SYSTEM TO ub_admin;
SQL
echo "UB_ADMIN_PW=$ADMIN_PW" >> "$GITHUB_ENV"
