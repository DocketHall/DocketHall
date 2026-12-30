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

# Automated backup of Postgres + object storage (SeaweedFS or local /data/records)
# for a DocketHall stack.
#
# Incremental mode (recommended):
#   Set RESTIC_REPOSITORY (and RESTIC_PASSWORD or RESTIC_PASSWORD_FILE) to run
#   deduplicated, encrypted incremental snapshots via restic.
#
# Snapshot mode (default when RESTIC_REPOSITORY is unset):
#   Writes timestamped postgres.dump + storage_data.tar.gz + SHA256SUMS locally
#   and optionally syncs off-site via rclone (BACKUP_RCLONE_REMOTE).
#
# Optional env:
#   STACK_NAME             Docker Swarm stack name (default: dockethall)
#   BACKUP_DIR             Local snapshot directory (default: /var/backups/dockethall/<stack>)
#   BACKUP_RETENTION_DAYS  Retention in days (default: 14); restic also keeps every backup of the last 7 days
#   RESTIC_REPOSITORY      restic repo (e.g. s3:s3.us-west-004.backblazeb2.com/bucket/dockethall)
#   RESTIC_PRUNE           Run restic forget --prune after backup (default: true)
#   BACKUP_RCLONE_REMOTE   Optional rclone destination for snapshot mode
#   BACKUP_DOCUMENTS_ELSEWHERE
#                          For an external S3 provider only: set to true once you back
#                          up the documents there; this backup then holds no documents
#
# The backup fails when it cannot include the documents.
# scripts/restore-server.sh puts a backup back.
set -euo pipefail
umask 077

STACK_NAME="${STACK_NAME:-dockethall}"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/dockethall/${STACK_NAME}}"
BACKUP_RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
RESTIC_REPOSITORY="${RESTIC_REPOSITORY:-}"
RESTIC_PRUNE="${RESTIC_PRUNE:-true}"
BACKUP_RCLONE_REMOTE="${BACKUP_RCLONE_REMOTE:-}"
if [ -n "${BACKUP_GPG_PASSPHRASE_FILE:-}" ] && [ -r "${BACKUP_GPG_PASSPHRASE_FILE}" ]; then
  BACKUP_GPG_PASSPHRASE="$(tr -d '\r\n' < "$BACKUP_GPG_PASSPHRASE_FILE")"
fi

DB_CID="$(docker ps -q --filter "label=com.docker.swarm.service.name=${STACK_NAME}_db" | sed -n 1p)"
API_CID="$(docker ps -q --filter "label=com.docker.swarm.service.name=${STACK_NAME}_api" | sed -n 1p)"
SEAWEEDFS_CID="$(docker ps -q --filter "label=com.docker.swarm.service.name=${STACK_NAME}_seaweedfs" | sed -n 1p)"

if [ -z "$DB_CID" ]; then
  echo "ERROR: No running container found for ${STACK_NAME}_db" >&2
  exit 1
fi
# shellcheck source=scripts/document-storage.sh
. "$(dirname "${BASH_SOURCE[0]}")/document-storage.sh"
find_document_storage || exit 1
case "$DOCUMENTS" in
  local)
    if [ -z "$API_CID" ]; then
      echo "ERROR: Documents are stored by ${STACK_NAME}_api, which is not running on this node. No backup was made." >&2
      exit 1
    fi
    ;;
  seaweedfs)
    if [ -z "$SEAWEEDFS_CID" ]; then
      echo "ERROR: Documents are stored in ${STACK_NAME}_seaweedfs, which is not running on this node. No backup was made." >&2
      exit 1
    fi
    ;;
  external)
    if [ "${BACKUP_DOCUMENTS_ELSEWHERE:-false}" != "true" ]; then
      echo "ERROR: Documents are stored at ${ENDPOINT_HOST}, which this script cannot copy. No backup was made." >&2
      echo "       Back up the documents with that provider, then set BACKUP_DOCUMENTS_ELSEWHERE=true" >&2
      echo "       to back up the database alone." >&2
      exit 1
    fi
    echo "WARNING: This backup will NOT hold the documents, which are stored at ${ENDPOINT_HOST}." >&2
    ;;
esac

stage_storage_dir() {
  local target="$1"
  case "$DOCUMENTS" in
    local)
      echo "==> Copying local storage (${STACK_NAME}_api:/data/records)"
      docker cp "${API_CID}:/data/records" "$target"
      ;;
    seaweedfs)
      echo "==> Copying SeaweedFS data (${STACK_NAME}_seaweedfs)"
      docker cp "${SEAWEEDFS_CID}:/data" "$target"
      ;;
    external)
      mkdir -p "$target"
      echo "The documents are not in this backup. They are stored at ${ENDPOINT_HOST}." > "${target}/DOCUMENTS-NOT-INCLUDED.txt"
      ;;
  esac
}
DONE_NOTE=""
if [ "$DOCUMENTS" = "external" ]; then DONE_NOTE=" (database only: the documents are NOT in it)"; fi

if [ -n "$RESTIC_REPOSITORY" ]; then
  if ! command -v restic >/dev/null 2>&1; then
    echo "ERROR: RESTIC_REPOSITORY is set but restic is not installed" >&2
    exit 1
  fi
  if [ -z "${RESTIC_PASSWORD:-}" ] && [ -z "${RESTIC_PASSWORD_FILE:-}" ]; then
    echo "ERROR: RESTIC_PASSWORD or RESTIC_PASSWORD_FILE must be set when RESTIC_REPOSITORY is configured" >&2
    exit 1
  fi
  STAGE_ROOT="/var/backups/dockethall/.stage"
  STAGE="${STAGE_ROOT}/${STACK_NAME}"
  mkdir -p "$STAGE_ROOT"
  chmod 700 "$STAGE_ROOT"
  exec 9>"/var/lock/dockethall-backup-${STACK_NAME}.lock"
  if command -v flock >/dev/null 2>&1 && ! flock -n 9; then
    echo "ERROR: Another backup for stack '${STACK_NAME}' is already running." >&2
    exit 1
  fi
  rm -rf "$STAGE"
  mkdir -p "$STAGE"
  chmod 700 "$STAGE"
  trap 'rm -rf "$STAGE"' EXIT

  echo "==> Dumping Postgres (${STACK_NAME}_db)"
  docker exec "$DB_CID" pg_dump -U dockethall -d dockethall -Fc > "${STAGE}/postgres.dump"
  test -s "${STAGE}/postgres.dump"

  stage_storage_dir "${STAGE}/storage_data"

  if [ -z "${DOCKETHALL_SECRET_PREFIX+x}" ]; then
    if [ "$STACK_NAME" = "dockethall" ]; then _SEC_PREFIX=""; else _SEC_PREFIX="${STACK_NAME}_"; fi
  else
    _SEC_PREFIX="$DOCKETHALL_SECRET_PREFIX"
  fi
  _ENC_KEY_FILE="/etc/dockethall/${_SEC_PREFIX}secrets_encryption_key.key"
  if [ -r "$_ENC_KEY_FILE" ]; then
    install -m 600 "$_ENC_KEY_FILE" "${STAGE}/secrets_encryption_key.key"
  else
    echo "WARNING: ${_ENC_KEY_FILE} not found/readable; encrypted DB secrets (2FA/Stripe/SSO) will require manual key recovery." >&2
  fi

  if ! restic cat config >/dev/null 2>&1; then
    echo "==> Initializing restic repository (config not found)"
    restic init
  fi

  echo "==> Running incremental restic backup"
  restic backup --tag "$STACK_NAME" "$STAGE"

  if [ "$RESTIC_PRUNE" = "true" ]; then
    echo "==> Pruning snapshots (keep ${BACKUP_RETENTION_DAYS} daily, and all of the last 7 days)"
    # --keep-daily alone keeps one a day: trying a failed upgrade again would delete the backup from before the first try.
    restic forget --tag "$STACK_NAME" --keep-daily "$BACKUP_RETENTION_DAYS" --keep-within 7d --prune
  fi
  echo "==> Incremental backup complete${DONE_NOTE}"
  exit 0
fi

STAMP="$(date -u +%Y%m%d_%H%M%SZ)"
DEST="${BACKUP_DIR}/${STAMP}"
mkdir -p "$BACKUP_DIR" "$DEST"
chmod 700 "$BACKUP_DIR" "$DEST"
_INCOMPLETE_DEST="$DEST"
cleanup_incomplete_dest() {
  if [ -n "${_INCOMPLETE_DEST:-}" ] && [ -d "${_INCOMPLETE_DEST}" ]; then
    rm -rf "${_INCOMPLETE_DEST}"
  fi
}
trap cleanup_incomplete_dest EXIT

echo "==> Dumping Postgres (${STACK_NAME}_db)"
docker exec "$DB_CID" pg_dump -U dockethall -d dockethall -Fc > "${DEST}/postgres.dump"
test -s "${DEST}/postgres.dump"

stage_storage_dir "${DEST}/storage_data"
tar -C "${DEST}/storage_data" -czf "${DEST}/storage_data.tar.gz" .
rm -rf "${DEST}/storage_data"
test -s "${DEST}/storage_data.tar.gz"

(
  cd "$DEST"
  _EXTRA_SUMS=()
  if [ -z "${DOCKETHALL_SECRET_PREFIX+x}" ]; then
    if [ "$STACK_NAME" = "dockethall" ]; then _SEC_PREFIX=""; else _SEC_PREFIX="${STACK_NAME}_"; fi
  else
    _SEC_PREFIX="$DOCKETHALL_SECRET_PREFIX"
  fi
  _ENC_KEY_FILE="/etc/dockethall/${_SEC_PREFIX}secrets_encryption_key.key"
  if [ -n "${BACKUP_GPG_PASSPHRASE:-}" ] && [ -r "$_ENC_KEY_FILE" ]; then
    install -m 600 "$_ENC_KEY_FILE" "${DEST}/secrets_encryption_key.key"
    _EXTRA_SUMS+=(secrets_encryption_key.key)
  elif [ ! -r "$_ENC_KEY_FILE" ]; then
    echo "WARNING: ${_ENC_KEY_FILE} not found/readable; encrypted DB secrets (2FA/Stripe/SSO) will require manual key recovery." >&2
  fi
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum postgres.dump storage_data.tar.gz ${_EXTRA_SUMS[@]+"${_EXTRA_SUMS[@]}"} > SHA256SUMS
  else
    shasum -a 256 postgres.dump storage_data.tar.gz ${_EXTRA_SUMS[@]+"${_EXTRA_SUMS[@]}"} > SHA256SUMS
  fi
)

_INCOMPLETE_DEST=""
if [ -n "${BACKUP_GPG_PASSPHRASE:-}" ]; then
  _TAR_FILES=(postgres.dump storage_data.tar.gz SHA256SUMS)
  if [ -f "${DEST}/secrets_encryption_key.key" ]; then
    _TAR_FILES+=(secrets_encryption_key.key)
  fi
  tar -C "$DEST" -cf - "${_TAR_FILES[@]}" | \
    gpg --batch --yes --symmetric --cipher-algo AES256 --passphrase-fd 3 3<<<"$BACKUP_GPG_PASSPHRASE" \
      -o "${DEST}/backup.tar.gpg"
  test -s "${DEST}/backup.tar.gpg"
  chmod 600 "${DEST}/backup.tar.gpg"
  rm -f "${DEST}/postgres.dump" "${DEST}/storage_data.tar.gz" "${DEST}/SHA256SUMS" "${DEST}/secrets_encryption_key.key"
fi
echo "==> Snapshot saved to ${DEST}${DONE_NOTE}"

if [ -n "$BACKUP_RCLONE_REMOTE" ]; then
  if ! command -v rclone >/dev/null 2>&1; then
    echo "ERROR: BACKUP_RCLONE_REMOTE is set but rclone is not installed" >&2
    exit 1
  fi
  if [ -n "${BACKUP_GPG_PASSPHRASE:-}" ]; then
    echo "==> Syncing encrypted backup to ${BACKUP_RCLONE_REMOTE}/${STAMP}"
    rclone copy "${DEST}/backup.tar.gpg" "${BACKUP_RCLONE_REMOTE%/}/${STAMP}"
  elif [ "${ALLOW_UNENCRYPTED_OFFSITE:-false}" = "true" ]; then
    echo "==> WARNING: Syncing unencrypted snapshot to ${BACKUP_RCLONE_REMOTE}/${STAMP}" >&2
    rclone copy "$DEST" "${BACKUP_RCLONE_REMOTE%/}/${STAMP}"
  else
    echo "ERROR: Refusing unencrypted off-site upload via rclone. Set RESTIC_REPOSITORY, BACKUP_GPG_PASSPHRASE, or ALLOW_UNENCRYPTED_OFFSITE=true." >&2
    exit 1
  fi
fi

echo "==> Pruning local snapshots older than ${BACKUP_RETENTION_DAYS} days"
find "$BACKUP_DIR" -mindepth 1 -maxdepth 1 -type d -mtime "+${BACKUP_RETENTION_DAYS}" -exec rm -rf {} +
