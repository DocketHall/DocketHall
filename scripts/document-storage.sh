# shellcheck shell=bash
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

# Sourced by backup-offsite.sh and restore-server.sh. Needs STACK_NAME.

# Set DOCUMENTS to where the stack keeps its documents (local, seaweedfs or external) and ENDPOINT_HOST.
# The service's settings can be read even while its container is down or on another node.
# shellcheck disable=SC2034  # both are read by the script that sources this
find_document_storage() {
  local settings backend endpoint
  if ! settings="$(docker service inspect --format '{{range .Spec.TaskTemplate.ContainerSpec.Env}}{{println .}}{{end}}' "${STACK_NAME}_api")"; then
    echo "ERROR: Could not read the settings of ${STACK_NAME}_api, so where its documents are is unknown." >&2
    return 1
  fi
  setting() { printf '%s\n' "$settings" | sed -n "s/^$1=//p" | head -n 1 | tr -d '[:space:]'; }
  # As the app decides it: "local", or else S3 at S3_ENDPOINT (SeaweedFS when empty).
  backend="$(setting STORAGE_BACKEND | tr '[:upper:]' '[:lower:]')"
  endpoint="$(setting S3_ENDPOINT)"
  ENDPOINT_HOST="${endpoint#*://}"
  ENDPOINT_HOST="${ENDPOINT_HOST%%[:/]*}"
  if [ "$backend" = "local" ]; then
    DOCUMENTS=local
  else
    case "$ENDPOINT_HOST" in
      ""|seaweedfs|tasks.seaweedfs|"${STACK_NAME}_seaweedfs") DOCUMENTS=seaweedfs ;;
      *) DOCUMENTS=external ;;
    esac
  fi
}
