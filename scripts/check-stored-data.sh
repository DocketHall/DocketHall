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

# Before an upgrade: ask the new version whether anything in the running site's
# database would stop it from starting. Run by deploy.sh with the new API image.
#
#   scripts/check-stored-data.sh IMAGE [DATABASE]
#
# With DATABASE it reads that database instead of the site's own, as restore-server.sh does,
# and also fails when the check cannot run: a restore must not go on without it.
#
# Changes nothing. Ends with 3 when records must be corrected first, after listing
# them, or when the database is too old for the new version. When the check itself cannot run it says so and ends with 0: the new
# version repeats it as it starts, and Docker then keeps the old containers.
set -euo pipefail

IMAGE="${1:?usage: check-stored-data.sh IMAGE [DATABASE]}"
DATABASE="${2:-}"
STACK_NAME="${STACK_NAME:-dockethall}"

echo "==> Checking stored records against the new version"
CID="$(docker ps -q --filter "label=com.docker.swarm.service.name=${STACK_NAME}_api" --filter status=running | sed -n 1p)"
if [ -z "$CID" ]; then
  echo "    no running site to check"
  exit 0
fi

# The database's network admits only the stack's own containers, so the check shares the
# running API's network and takes its database settings.
SETTINGS=(-e POSTGRES_PASSWORD)
PASSWORD_FILE=""
while IFS= read -r line; do
  case "$line" in
    POSTGRES_PASSWORD_FILE=*) PASSWORD_FILE="${line#*=}" ;;
    POSTGRES_HOST=*|POSTGRES_PORT=*|POSTGRES_DB=*|POSTGRES_USER=*|MULTI_TENANT=*) SETTINGS+=(-e "$line") ;;
  esac
done < <(docker inspect --format '{{range .Config.Env}}{{println .}}{{end}}' "$CID")
if [ -n "$DATABASE" ]; then SETTINGS+=(-e "POSTGRES_DB=${DATABASE}"); fi

CODE=0
if [ -n "$PASSWORD_FILE" ] && POSTGRES_PASSWORD="$(docker exec "$CID" cat "$PASSWORD_FILE")"; then
  export POSTGRES_PASSWORD
  docker run --rm --network "container:${CID}" --read-only --tmpfs /tmp --cap-drop ALL \
    "${SETTINGS[@]}" "$IMAGE" python3 -m app.upgrade_check || CODE=$?
else
  CODE=1
fi

case "$CODE" in
  0) ;;
  3)
    echo "ERROR: The new version cannot use this database, for the reasons above. Nothing was deployed and ${STACK_NAME} keeps running." >&2
    echo "       Where records are listed, correct each one, then upgrade again." >&2
    exit 3
    ;;
  *)
    if [ -n "$DATABASE" ]; then
      echo "ERROR: The database ${DATABASE} could not be checked (exit ${CODE})." >&2
      exit "$CODE"
    fi
    echo "WARNING: The stored records could not be checked (exit ${CODE}); continuing." >&2
    ;;
esac
