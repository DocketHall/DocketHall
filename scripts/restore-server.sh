#!/usr/bin/env bash
# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

# Put a backup made by backup-offsite.sh back, on the same server or on a newly installed one.
# It replaces the city's database, documents and encryption key.
#
#   sudo ./scripts/restore-server.sh latest                    the newest restic backup
#   sudo ./scripts/restore-server.sh <restic snapshot id>
#   sudo ./scripts/restore-server.sh /path/to/20261230_021500Z a snapshot folder, or its backup.tar.gpg
#
# Options:
#   --yes            Do not ask before replacing everything
#   --key FILE       The encryption key of the backed-up server, when the backup does not hold it
#   --keep-key       The key this server has is the right one, or is to be used although it is not
#
# Optional env:
#   STACK_NAME                   Which city (default: dockethall)
#   RESTIC_REPOSITORY, RESTIC_PASSWORD, BACKUP_GPG_PASSPHRASE_FILE
#                                As for the backup; read from /etc/dockethall/backup.env when not given
#   RESTORE_WORK_DIR             Room for the unpacked backup (default: /var/backups/dockethall)
#
# The backup is unpacked and checked beside the running site. Until "Replacing" is printed, nothing has changed.
set -euo pipefail
umask 077
CALLED_FROM="$PWD"
cd "$(dirname "${BASH_SOURCE[0]}")/.."

usage() { sed -n '/^# Put a backup/,/^# The backup is/p' scripts/restore-server.sh | sed 's/^# \{0,1\}//'; }
fail() { echo "ERROR: $1" >&2; exit 1; }

export STACK_NAME="${STACK_NAME:-dockethall}"
[[ "$STACK_NAME" =~ ^[a-z0-9][a-z0-9-]{0,31}$ ]] || fail "STACK_NAME must match ^[a-z0-9][a-z0-9-]{0,31}$"
SOURCE="" YES=false KEY_FILE="" KEEP_KEY=false
while [ "$#" -gt 0 ]; do
  case "$1" in
    --yes) YES=true ;;
    --key) KEY_FILE="${2:?--key needs a file}"; shift ;;
    --keep-key) KEEP_KEY=true ;;
    -h|--help) usage; exit 0 ;;
    -*) fail "Unknown option $1" ;;
    *) [ -z "$SOURCE" ] || fail "Name one backup only"; SOURCE="$1" ;;
  esac
  shift
done
if [ -z "$SOURCE" ]; then usage >&2; exit 1; fi
# Paths are meant from where the script was called.
from_caller() { if [ -n "$1" ] && [[ "$1" != /* ]] && [ -e "${CALLED_FROM}/$1" ]; then printf '%s' "${CALLED_FROM}/$1"; else printf '%s' "$1"; fi; }
SOURCE="$(from_caller "$SOURCE")"
KEY_FILE="$(from_caller "$KEY_FILE")"
[ -z "$KEY_FILE" ] || { [ -f "$KEY_FILE" ] && [ -s "$KEY_FILE" ]; } || fail "${KEY_FILE} cannot be read, or is empty."

container() { docker ps -q --filter "label=com.docker.swarm.service.name=${STACK_NAME}_$1" --filter status=running | sed -n 1p; }
DB_CID="$(container db)"
[ -n "$DB_CID" ] || fail "${STACK_NAME}_db is not running on this server. Install DocketHall first, then restore."
# shellcheck source=scripts/document-storage.sh
. scripts/document-storage.sh
find_document_storage
HELPER_IMAGE="$(docker inspect --format '{{.Config.Image}}' "$DB_CID")"  # already here; it has sh and tar

WORK_ROOT="${RESTORE_WORK_DIR:-/var/backups/dockethall}"
mkdir -p "$WORK_ROOT"
WORK="$(mktemp -d "${WORK_ROOT%/}/.restore.XXXXXX")"
SIDE_DB="dockethall_restore"
SIDE_DIR=".restoring"
case "$DOCUMENTS" in
  local) VOLUME="${STACK_NAME}_records_data" ;;
  seaweedfs) VOLUME="${STACK_NAME}_seaweedfs_data" ;;
  *) VOLUME="" ;;
esac
psql_admin() { docker exec -e PGOPTIONS="-c client_min_messages=warning" "$(container db)" psql -U dockethall -d postgres -v ON_ERROR_STOP=1 -qAtc "$1"; }
in_volume() { docker run --rm -i --network none -v "${VOLUME}:/to" "$HELPER_IMAGE" sh -euc "$1"; }
REPLACING=false
finish() {
  local code=$?
  rm -rf "$WORK"
  if [ "$REPLACING" = "false" ]; then
    psql_admin "DROP DATABASE IF EXISTS ${SIDE_DB}" >/dev/null 2>&1 || true
    [ -z "$VOLUME" ] || in_volume "rm -rf /to/${SIDE_DIR}" >/dev/null 2>&1 || true
    [ "$code" -eq 0 ] || echo "Nothing was changed." >&2
  elif [ "$code" -ne 0 ]; then
    echo "ERROR: The restore stopped part way and the site is off. Once the cause is gone, run the same command again." >&2
  fi
}
trap finish EXIT

echo "==> Fetching the backup"
if [ -d "$SOURCE" ]; then
  if [ -s "${SOURCE}/backup.tar.gpg" ]; then SOURCE="${SOURCE}/backup.tar.gpg"; fi
elif [ ! -f "$SOURCE" ]; then
  [[ "$SOURCE" =~ ^(latest|[0-9a-f]{8,64})$ ]] || fail "There is no backup at ${SOURCE}."
fi
# What the caller gives wins over the settings of the nightly job.
for _name in RESTIC_REPOSITORY RESTIC_PASSWORD RESTIC_PASSWORD_FILE BACKUP_GPG_PASSPHRASE BACKUP_GPG_PASSPHRASE_FILE; do
  if [ -z "${!_name:-}" ] && [ -r /etc/dockethall/backup.env ]; then
    # shellcheck disable=SC1091
    _value="$( . /etc/dockethall/backup.env >/dev/null 2>&1; printf '%s' "${!_name:-}")"
    if [ -n "$_value" ]; then export "${_name}=${_value}"; fi
  fi
done
if [ -d "$SOURCE" ]; then
  BACKUP="$(cd "$SOURCE" && pwd)"
elif [ -f "$SOURCE" ]; then
  if [ -n "${BACKUP_GPG_PASSPHRASE_FILE:-}" ]; then BACKUP_GPG_PASSPHRASE="$(tr -d '\r\n' < "$BACKUP_GPG_PASSPHRASE_FILE")"; fi
  [ -n "${BACKUP_GPG_PASSPHRASE:-}" ] || fail "Set BACKUP_GPG_PASSPHRASE_FILE to open an encrypted backup."
  gpg --batch --quiet --pinentry-mode loopback --passphrase-fd 3 --decrypt "$SOURCE" 3<<<"$BACKUP_GPG_PASSPHRASE" | tar -C "$WORK" -xf - \
    || fail "The backup could not be opened: the passphrase is wrong, or the file is damaged."
  BACKUP="$WORK"
else
  [ -n "${RESTIC_REPOSITORY:-}" ] || fail "Set RESTIC_REPOSITORY and RESTIC_PASSWORD, as on the server that made the backup."
  command -v restic >/dev/null 2>&1 || fail "restic is not installed."
  RESTIC_ARGS=()
  if [ "$SOURCE" = "latest" ]; then RESTIC_ARGS+=(--tag "$STACK_NAME"); fi
  restic restore "$SOURCE" ${RESTIC_ARGS[@]+"${RESTIC_ARGS[@]}"} --target "$WORK" || fail "restic could not fetch the backup."
  DUMP="$(find "$WORK" -name postgres.dump -type f | sed -n 1p)"
  [ -n "$DUMP" ] || fail "That snapshot holds no DocketHall backup."
  BACKUP="$(dirname "$DUMP")"
fi
[ -s "${BACKUP}/postgres.dump" ] || fail "The backup holds no database (postgres.dump)."
if [ -f "${BACKUP}/SHA256SUMS" ]; then
  echo "==> Checking its checksums"
  SHA256=(sha256sum); command -v sha256sum >/dev/null 2>&1 || SHA256=(shasum -a 256)
  (cd "$BACKUP" && "${SHA256[@]}" -c SHA256SUMS) || fail "The backup is damaged."
fi

# The encryption key opens two-factor settings and saved passwords. With another one, nobody who uses two-factor can sign in.
if [ -z "$KEY_FILE" ] && [ -s "${BACKUP}/secrets_encryption_key.key" ]; then KEY_FILE="${BACKUP}/secrets_encryption_key.key"; fi
if [ -z "$KEY_FILE" ] && [ "$KEEP_KEY" != "true" ]; then
  fail "This backup does not hold the encryption key. Give the old server's /etc/dockethall/secrets_encryption_key.key with --key FILE.
       On the server that made the backup, use --keep-key. Without the right key, people with two-factor sign-in cannot sign in and saved passwords are lost."
fi

KEY=""
if [ -n "$KEY_FILE" ]; then KEY="$(tr -d '\r\n' < "$KEY_FILE")"; [ -n "$KEY" ] || fail "${KEY_FILE} holds no key."; fi

# What to copy the documents from: a folder (restic) or an archive.
documents() {
  if [ -d "${BACKUP}/storage_data" ]; then tar -C "${BACKUP}/storage_data" -cf - .; else gzip -dc "${BACKUP}/storage_data.tar.gz"; fi
}
if [ -n "$VOLUME" ]; then
  [ -d "${BACKUP}/storage_data" ] || [ -s "${BACKUP}/storage_data.tar.gz" ] || fail "The backup holds no documents (storage_data)."
  LISTING="${WORK}/documents.list"
  documents | tar -tf - > "$LISTING" || fail "The documents in the backup are damaged."
  if grep -qx './DOCUMENTS-NOT-INCLUDED.txt' "$LISTING"; then
    fail "This backup holds no documents, because they were stored elsewhere. Set up this server with the same storage first."
  fi
  FOUND=local; if grep -qE '^\./(filerldb2|m9333)/' "$LISTING"; then FOUND=seaweedfs; fi
  [ "$FOUND" = "$DOCUMENTS" ] || fail "The backup is of a server with '${FOUND}' document storage, and this one uses '${DOCUMENTS}'.
       Deploy with STORAGE_BACKEND=$([ "$FOUND" = "local" ] && echo "local S3_REPLICAS=0" || echo "s3 S3_REPLICAS=1") first, then restore."
else
  echo "WARNING: The documents are stored at ${ENDPOINT_HOST}, and are not restored by this script." >&2
fi

echo "==> Restoring the database beside the running one"
psql_admin "DROP DATABASE IF EXISTS ${SIDE_DB}"
# The application's own login; the api sets its password and rights, and gives it the tables, when it starts.
psql_admin "DO \$\$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dockethall_app') THEN CREATE ROLE dockethall_app; END IF; END \$\$"
psql_admin "CREATE DATABASE ${SIDE_DB} OWNER dockethall TEMPLATE template0"
docker exec -i "$DB_CID" pg_restore -U dockethall -d "$SIDE_DB" --no-owner --no-acl --exit-on-error < "${BACKUP}/postgres.dump" || fail "The database in the backup could not be restored."
API_CID="$(container api)"
if [ -n "$API_CID" ]; then
  ./scripts/check-stored-data.sh "$(docker inspect --format '{{.Config.Image}}' "$API_CID")" "$SIDE_DB" \
    || fail "The installed version cannot use this backup, or could not check it, for the reasons above."
fi
if [ -n "$VOLUME" ]; then
  echo "==> Unpacking the documents beside the present ones"
  documents | in_volume "rm -rf /to/${SIDE_DIR}; mkdir /to/${SIDE_DIR}; tar -C /to/${SIDE_DIR} -xf -" || fail "The documents could not be unpacked."
fi

if [ "$YES" != "true" ]; then
  echo
  echo "This replaces ALL data of '${STACK_NAME}' on this server with the backup: records, accounts, settings and documents."
  read -r -p "Type the name of the stack to go on: " ANSWER || ANSWER=""
  [ "$ANSWER" = "$STACK_NAME" ] || fail "Not confirmed."
fi

echo "==> Replacing the data. The site is off until this is done"
REPLACING=true
SERVICES=("${STACK_NAME}_api" "${STACK_NAME}_worker")
if [ "$DOCUMENTS" = "seaweedfs" ]; then SERVICES+=("${STACK_NAME}_seaweedfs"); fi
for svc in "${SERVICES[@]}"; do docker service scale --detach "${svc}=0" >/dev/null; done
for name in api worker seaweedfs; do
  [[ " ${SERVICES[*]} " == *" ${STACK_NAME}_${name} "* ]] || continue
  for _ in $(seq 180); do [ -n "$(container "$name")" ] || break; sleep 1; done
  [ -z "$(container "$name")" ] || fail "${STACK_NAME}_${name} did not stop."
done

if [ -n "$KEY" ]; then
  # As deploy.sh names them.
  if [ -n "${DOCKETHALL_SECRET_PREFIX+x}" ]; then
    PREFIX="$DOCKETHALL_SECRET_PREFIX"
  elif [ "$STACK_NAME" = "dockethall" ]; then
    PREFIX=""
  else
    PREFIX="${STACK_NAME}_"
    # shellcheck disable=SC1090
    if [ -r "/etc/dockethall/stacks/${STACK_NAME}.env" ]; then PREFIX="$( . "/etc/dockethall/stacks/${STACK_NAME}.env" >/dev/null 2>&1; printf '%s' "${DOCKETHALL_SECRET_PREFIX-$PREFIX}")"; fi
  fi
  SECRET="${PREFIX}secrets_encryption_key"
  for svc in api worker; do docker service update --detach --quiet --secret-rm "$SECRET" "${STACK_NAME}_${svc}" >/dev/null; done
  if docker secret inspect "$SECRET" >/dev/null 2>&1; then docker secret rm "$SECRET" >/dev/null; fi
  printf '%s' "$KEY" | docker secret create "$SECRET" - >/dev/null
  if [ -d /etc/dockethall ] && [ -w /etc/dockethall ]; then KEPT_KEY="/etc/dockethall/${SECRET}.key"; else KEPT_KEY="./.${SECRET}.key"; fi
  printf '%s\n' "$KEY" > "${KEPT_KEY}.new"
  chmod 600 "${KEPT_KEY}.new"
  mv -f "${KEPT_KEY}.new" "$KEPT_KEY"
fi

psql_admin "DROP DATABASE IF EXISTS dockethall WITH (FORCE)"
psql_admin "ALTER DATABASE ${SIDE_DB} RENAME TO dockethall"
if [ -n "$VOLUME" ]; then
  # The backup does not keep who owns the files, and the app cannot read those of another user.
  OWNER="0:0"; if [ "$DOCUMENTS" = "local" ]; then OWNER="10001:\$(stat -c %g /to)"; fi
  in_volume "find /to -mindepth 1 -maxdepth 1 ! -name ${SIDE_DIR} -exec rm -rf {} +
    find /to/${SIDE_DIR} -mindepth 1 -maxdepth 1 -exec mv {} /to/ \;
    rmdir /to/${SIDE_DIR}
    chown -R ${OWNER} /to" </dev/null
fi

echo "==> Starting the site"
# A server without a settings file would otherwise go back to the default storage.
if [ "$DOCUMENTS" = "local" ]; then export STORAGE_BACKEND=local; fi
./scripts/deploy.sh > "${WORK}/deploy.log" 2>&1 || { cat "${WORK}/deploy.log" >&2; exit 1; }
PORT="$(docker service inspect --format '{{range .Endpoint.Ports}}{{.PublishedPort}} {{end}}' "${STACK_NAME}_web" | awk 'NR==1 {print $1}')"
PROBLEM=""
for _ in $(seq 100); do
  if PROBLEM="$(HEALTH_URL="http://127.0.0.1:${PORT}/api/health" HEALTH_ENV_FILE=/dev/null DISK_WARN_PCT=101 ./scripts/health-check.sh 2>&1)"; then PROBLEM=""; break; fi
  sleep 3
done
[ -z "$PROBLEM" ] || { echo "$PROBLEM" >&2; fail "The data is in place, but the site did not start. See: docker service logs ${STACK_NAME}_api"; }
echo "==> Restored. Sign in with an account from the backup, and open a few records and files."
