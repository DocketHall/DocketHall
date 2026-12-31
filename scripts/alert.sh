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

# Sourced by the scripts that run by themselves, where nobody sees what they print.
#
# tell_somebody <subject> <text> emails the administrators of the city's site, through the site itself, and calls
# ALERT_WEBHOOK_URL if it is set. The email needs a running site with email set up; the address works without.
# ALERT_WEBHOOK_URL gets a POST with {"text": "..."}, as Slack, Teams and most monitoring services expect. It is read
# from /etc/dockethall/health.env.

ALERT_ENV_FILE="${ALERT_ENV_FILE:-${HEALTH_ENV_FILE:-/etc/dockethall/health.env}}"

# call_address <address> [curl options]: curl, with the address kept out of the list of processes, where every account
# on the server could read it. Whoever has such an address can use it.
call_address() {
  local address="${1//\\/\\\\}"
  shift
  curl -fsS --retry 2 -o /dev/null --config <(printf 'url = "%s"\n' "${address//\"/\\\"}") "$@"
}

tell_somebody() {
  local subject="$1" text="$2" url cid told=""
  # Read by itself, so that nothing else in the file changes the script that asks.
  # shellcheck disable=SC1090
  url="${ALERT_WEBHOOK_URL:-$( . "$ALERT_ENV_FILE" >/dev/null 2>&1; printf '%s' "${ALERT_WEBHOOK_URL:-}")}"
  if [ -n "$url" ]; then
    if python3 -c 'import json, sys; print(json.dumps({"text": sys.argv[1]}))' "${subject} on $(hostname): ${text}" \
      | call_address "$url" --max-time 15 -H 'Content-Type: application/json' --data-binary @-; then
      told=yes
    else
      echo "WARNING: ALERT_WEBHOOK_URL could not be reached" >&2
    fi
  fi
  cid="$(docker ps -q --filter "label=com.docker.swarm.service.name=${STACK_NAME:-dockethall}_api" --filter status=running 2>/dev/null | sed -n 1p)" || true
  if [ -n "$cid" ] && printf '%s\n' "$text" | docker exec -i "$cid" python3 -m app.setup.tell_admins "$subject" >/dev/null 2>&1; then
    told=yes
  fi
  [ -n "$told" ] || echo "WARNING: nobody could be told. Set up email on the site, or ALERT_WEBHOOK_URL in ${ALERT_ENV_FILE}" >&2
}
