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

# Nightly backup of the primary stack and every secondary city on this host.
# Run by /etc/cron.d/dockethall with /etc/dockethall/backup.env loaded; see
# backup-offsite.sh for the settings. Each city is backed up even if another
# fails; the exit status is non-zero if any did, and somebody is told (alert.sh).
#
# Optional env:
#   BACKUP_PING_URL  Address to call after each backup that worked. A monitoring service that expects the call tells
#                    you when it stays away, also when this never ran.
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STACKS_DIR="${STACKS_DIR:-/etc/dockethall/stacks}"
PRIMARY_STACK="${STACK_NAME:-dockethall}"
FAILED=""
# shellcheck source=scripts/alert.sh
. "${SCRIPT_DIR}/alert.sh"

STACK_NAME="$PRIMARY_STACK" "${SCRIPT_DIR}/backup-offsite.sh" || FAILED="$PRIMARY_STACK"

for stack_env in "$STACKS_DIR"/*.env; do
  [ -e "$stack_env" ] || continue
  slug="$(basename "$stack_env" .env)"
  [[ "$slug" =~ ^[a-z0-9][a-z0-9-]{0,31}$ ]] && [ "$slug" != "$PRIMARY_STACK" ] || continue
  # restic snapshots are tagged per stack; plain snapshots need a directory each,
  # and not one inside the primary's, which prunes its own old subdirectories.
  # shellcheck disable=SC1090
  (
    prefix="$(unset DOCKETHALL_SECRET_PREFIX; . "$stack_env" >/dev/null 2>&1; printf '%s' "${DOCKETHALL_SECRET_PREFIX-${slug}_}")"
    STACK_NAME="$slug" \
    DOCKETHALL_SECRET_PREFIX="$prefix" \
    BACKUP_DIR="${BACKUP_DIR:+${BACKUP_DIR%/}-${slug}}" \
    BACKUP_RCLONE_REMOTE="${BACKUP_RCLONE_REMOTE:+${BACKUP_RCLONE_REMOTE%/}/${slug}}" \
      "${SCRIPT_DIR}/backup-offsite.sh"
  ) || FAILED="${FAILED} ${slug}"
done

if [ -n "$FAILED" ]; then
  echo "ERROR: Backup failed for: ${FAILED}" >&2
  STACK_NAME="$PRIMARY_STACK" tell_somebody "The nightly backup failed" \
    "No backup was made for: ${FAILED# }. The reason is in /var/log/dockethall/backup.log on the server."
  exit 1
fi

if [ -n "${BACKUP_PING_URL:-}" ]; then
  curl -fsS --max-time 10 --retry 2 -o /dev/null "$BACKUP_PING_URL" || echo "WARNING: BACKUP_PING_URL could not be reached" >&2
fi
