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

# Remove the stack. Volumes and secrets are kept unless --purge --yes is given.
# A purge that leaves anything behind lists it and exits non-zero.
set -euo pipefail
STACK_NAME="${STACK_NAME:-dockethall}"

PURGE=false
YES=false
for arg in "$@"; do
  case "$arg" in
    --purge) PURGE=true ;;
    --yes) YES=true ;;
  esac
done

if [ "$PURGE" = true ] && [ "$YES" != true ] && [ "${CONFIRM_PURGE:-0}" != "1" ]; then
  echo "Refusing to purge volumes/database without --yes (or CONFIRM_PURGE=1)." >&2
  exit 1
fi

# A city's own secret prefix is saved in its settings file. Without it, a purge
# would look for the wrong names and find nothing to remove.
if [ -z "${DOCKETHALL_SECRET_PREFIX+x}" ]; then
  if [ -n "${DOCKETHALL_ENV_FILE:-}" ]; then
    ENV_FILE="$DOCKETHALL_ENV_FILE"
  elif [ "$STACK_NAME" = "dockethall" ]; then
    ENV_FILE="/etc/dockethall/upgrade.env"
  else
    ENV_FILE="/etc/dockethall/stacks/${STACK_NAME}.env"
  fi
  if [ "$PURGE" = true ] && { { [ -e "$ENV_FILE" ] && [ ! -r "$ENV_FILE" ]; } \
       || { [ -z "${DOCKETHALL_ENV_FILE:-}" ] && [ -d /etc/dockethall ] && [ ! -x /etc/dockethall ]; }; }; then
    echo "ERROR: ${ENV_FILE} cannot be read. Run as root, or set DOCKETHALL_SECRET_PREFIX. Nothing was removed." >&2
    exit 1
  fi
  DEFAULT_PREFIX="${STACK_NAME}_"
  if [ "$STACK_NAME" = "dockethall" ]; then DEFAULT_PREFIX=""; fi
  DOCKETHALL_SECRET_PREFIX="$DEFAULT_PREFIX"
  if [ -r "$ENV_FILE" ]; then
    # shellcheck disable=SC1090
    DOCKETHALL_SECRET_PREFIX="$( . "$ENV_FILE" >/dev/null 2>&1; printf '%s' "${DOCKETHALL_SECRET_PREFIX-$DEFAULT_PREFIX}")"
  fi
fi

docker stack rm "$STACK_NAME"

REMAINING=()
remove() {  # volume|secret|config name
  local error
  if error="$(docker "$1" rm "$2" 2>&1 >/dev/null)"; then return 0; fi
  # Something that was never there is not left behind.
  if printf '%s' "$error" | grep -qiE "no such (volume|secret|config)|(secret|config|volume):? [^ ]+ not found"; then return 0; fi
  REMAINING+=("$1 $2: ${error}")
}

if [ "$PURGE" = true ]; then
  echo "Waiting for services to stop..."
  while docker ps -q --filter "label=com.docker.stack.namespace=$STACK_NAME" | grep -q .; do sleep 2; done
  sleep 3
  for vol in records_data pgdata seaweedfs_data upgrade_data; do
    remove volume "${STACK_NAME}_${vol}"
  done
  for sec in \
    postgres_password session_secret secrets_encryption_key \
    platform_admin_token smtp_password gemini_api_key \
    platform_support_password platform_support_totp_secret admin_initial_password \
    s3_access_key s3_secret_key seaweedfs_s3_config; do
    remove secret "${DOCKETHALL_SECRET_PREFIX}${sec}"
  done
  if CONFIGS="$(docker config ls --format '{{.Name}}')"; then
    for cfg in $(printf '%s\n' "$CONFIGS" | grep -E "^${DOCKETHALL_SECRET_PREFIX}dockethall_db_init_" || true); do
      remove config "$cfg"
    done
  else
    REMAINING+=("configs: they could not be listed")
  fi
  # Volumes are local to each node, and only this node's can be removed from here.
  if ! NODES="$(docker node ls -q)"; then
    REMAINING+=("volumes on other nodes: the nodes could not be listed")
  elif [ "$(printf '%s\n' "$NODES" | grep -c .)" -gt 1 ]; then
    REMAINING+=("volumes on other nodes: run 'docker volume ls' on each one and remove those named ${STACK_NAME}_*")
  fi

  if [ "${#REMAINING[@]}" -gt 0 ]; then
    echo "ERROR: The purge is NOT complete. These remain, or could not be checked:" >&2
    printf '  - %s\n' "${REMAINING[@]}" >&2
    exit 1
  fi
  echo "Purged volumes, secrets and configs."
  echo "Files on this server, such as those in /etc/dockethall and /var/backups/dockethall, were not removed."
fi
