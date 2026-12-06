#!/bin/bash
set -eo pipefail
if [[ $(id -u) == 0 ]]; then
  install -d -o omm -g dbgrp -m 700 /var/lib/voltgrid
  exec setpriv --reuid=omm --regid=dbgrp --init-groups -- bash "$0"
fi
source /home/omm/.bashrc
export PGDATA=/var/lib/voltgrid PGPORT=5432 PGHOST=/tmp
[[ "$DB_PASSWORD" =~ ^[A-Za-z0-9!@%_+=.-]{8,64}$ ]] || exit 1
if [[ ! -f "$PGDATA/PG_VERSION" ]]; then
  gs_initdb -D "$PGDATA" --nodename=voltgrid --pwpasswd="$DB_PASSWORD" --encoding=UTF8 --locale=C
fi
gs_guc set -D "$PGDATA" -c "listen_addresses='*'" -c "timezone='Asia/Shanghai'" -c "port=5432" -c "password_encryption_type=1" -c "unix_socket_directory='/tmp'"
gs_guc set -D "$PGDATA" -h 'host all voltgrid 0.0.0.0/0 md5'
gs_guc set -D "$PGDATA" -c "logging_collector=off" -c "max_process_memory=2GB" -c "shared_buffers=128MB" -c "session_timeout=0"
sed -i "s/^#enable_numa = true/enable_numa = false/" "$PGDATA/mot.conf"
gs_ctl start -D "$PGDATA" -w
trap 'gs_ctl stop -D "$PGDATA" -m fast; exit' TERM INT
if ! gsql -d postgres -Atc "SELECT 1 FROM pg_roles WHERE rolname='voltgrid'" | grep -qx 1; then
  gsql -v ON_ERROR_STOP=1 -d postgres -c "CREATE USER voltgrid PASSWORD '$DB_PASSWORD'"
elif ! gsql -h 127.0.0.1 -p 5432 -U voltgrid -W "$DB_PASSWORD" -d postgres -Atc "SELECT 1" >/dev/null 2>&1; then
  gsql -v ON_ERROR_STOP=1 -d postgres -c "ALTER USER voltgrid PASSWORD '$DB_PASSWORD'"
fi
if ! gsql -d postgres -Atc "SELECT 1 FROM pg_database WHERE datname='voltgrid'" | grep -qx 1; then
  gsql -v ON_ERROR_STOP=1 -d postgres -c "CREATE DATABASE voltgrid OWNER voltgrid"
fi
if ! gsql -d voltgrid -Atc "SELECT 1 FROM pg_namespace WHERE nspname='voltgrid'" | grep -qx 1; then
  gsql -v ON_ERROR_STOP=1 -d voltgrid -c "CREATE SCHEMA voltgrid AUTHORIZATION voltgrid"
fi
touch /tmp/voltgrid-ready
while gs_ctl status -D "$PGDATA" >/dev/null; do sleep 3 & wait $!; done
exit 1
