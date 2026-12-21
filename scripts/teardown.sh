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
set -euo pipefail
STACK_NAME="${STACK_NAME:-civicdesk}"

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

docker stack rm "$STACK_NAME"

if [ "$PURGE" = true ]; then
  if [ -z "${CIVICDESK_SECRET_PREFIX+x}" ]; then
    if [ "$STACK_NAME" = "civicdesk" ]; then
      CIVICDESK_SECRET_PREFIX=""
    else
      CIVICDESK_SECRET_PREFIX="${STACK_NAME}_"
    fi
  fi
  echo "Waiting for services to stop..."
  while docker ps -q --filter "label=com.docker.stack.namespace=$STACK_NAME" | grep -q .; do sleep 2; done
  sleep 3
  docker volume rm "${STACK_NAME}_records_data" "${STACK_NAME}_pgdata" "${STACK_NAME}_seaweedfs_data" "${STACK_NAME}_upgrade_data" 2>/dev/null || true
  for sec in \
    postgres_password session_secret secrets_encryption_key \
    platform_admin_token smtp_password gemini_api_key \
    platform_support_password admin_initial_password \
    s3_access_key s3_secret_key seaweedfs_s3_config; do
    docker secret rm "${CIVICDESK_SECRET_PREFIX}${sec}" 2>/dev/null || true
  done
  for cfg in $(docker config ls --format '{{.Name}}' 2>/dev/null | grep -E "^${CIVICDESK_SECRET_PREFIX}civicdesk_db_init_" || true); do
    docker config rm "$cfg" 2>/dev/null || true
  done
  echo "Purged volumes, secrets and configs."
fi
