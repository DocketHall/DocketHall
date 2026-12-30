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

# Health, Swarm replica, database, storage and disk-space check for a DocketHall stack.
# Exits non-zero if any check fails (suitable for cron or uptime monitors).
#
# Usage:
#   ./scripts/health-check.sh
#
# Optional env:
#   STACK_NAME      Docker Swarm stack name (default: dockethall)
#   HEALTH_URL      HTTP health URL (default: http://localhost:8080/api/health)
#   DISK_WARN_PCT   Max allowed root disk % before failing (default: 85)
#   HEALTH_PING_URL Address to call each time everything is well. A monitoring service that expects
#                   the call tells you when it stops, also when the whole server is down.
#
# All of these can be kept in /etc/dockethall/health.env.
set -euo pipefail
# In a pipe, read to the end: with pipefail, a reader that stops early can end the script.

HEALTH_ENV_FILE="${HEALTH_ENV_FILE:-/etc/dockethall/health.env}"
if [ -r "$HEALTH_ENV_FILE" ]; then
  # shellcheck disable=SC1090
  . "$HEALTH_ENV_FILE"
fi

STACK_NAME="${STACK_NAME:-dockethall}"
HEALTH_URL="${HEALTH_URL:-http://localhost:8080/api/health}"
DISK_WARN_PCT="${DISK_WARN_PCT:-85}"

# 1. HTTP /api/health
resp="$(curl -fsS --max-time 5 "$HEALTH_URL")"
if ! echo "$resp" | grep -q '"status":"ok"'; then
  echo "FAIL: unexpected /api/health response: $resp" >&2
  exit 1
fi

# 2. Swarm services convergence (api, web, db, plus seaweedfs and worker if scaled > 0)
for svc in api web db seaweedfs worker; do
  replicas="$(docker service ls --filter "label=com.docker.stack.namespace=${STACK_NAME}" --format '{{.Name}} {{.Replicas}}' | awk -v s="${STACK_NAME}_${svc}" '$1==s && !found++ {print $2}')"
  if [ -z "$replicas" ]; then
    { [ "$svc" = "seaweedfs" ] || [ "$svc" = "worker" ]; } && continue
    echo "FAIL: service ${STACK_NAME}_${svc} not found" >&2
    exit 1
  fi
  cur="${replicas%%/*}"
  des="${replicas##*/}"
  if { [ "$svc" = "seaweedfs" ] || [ "$svc" = "worker" ]; } && [ "$des" = "0" ]; then
    continue
  fi
  if [ "$cur" != "$des" ] || [ "$cur" = "0" ]; then
    echo "FAIL: service ${STACK_NAME}_${svc} replicas=${replicas}" >&2
    exit 1
  fi
done

# 3. The database and the document storage, which /api/health does not look at: Docker restarts
# the api by that answer, and a restart would not bring either of them back.
API_CID="$(docker ps -q --filter "label=com.docker.swarm.service.name=${STACK_NAME}_api" --filter status=running | sed -n 1p)"
if [ -n "$API_CID" ] && ! ready="$(docker exec "$API_CID" python3 -c '
import sys, urllib.error, urllib.request
try:
    print(urllib.request.urlopen("http://127.0.0.1:8000/api/ready", timeout=20).read().decode())
except urllib.error.HTTPError as exc:
    sys.exit(exc.read().decode())
except OSError as exc:
    sys.exit(str(exc))' 2>&1)"; then
  echo "FAIL: the site cannot reach its database or its document storage: ${ready}" >&2
  exit 1
fi

# 4. Disk usage check
disk_pct="$(df -P / | awk 'NR==2 {gsub(/%/, "", $5); print $5}')"
if [ "$disk_pct" -ge "$DISK_WARN_PCT" ]; then
  echo "FAIL: root disk usage is ${disk_pct}% (threshold ${DISK_WARN_PCT}%)" >&2
  exit 1
fi

echo "OK: ${STACK_NAME} healthy (${HEALTH_URL}), disk ${disk_pct}%"

if [ -n "${HEALTH_PING_URL:-}" ]; then
  curl -fsS --max-time 10 --retry 2 -o /dev/null "$HEALTH_PING_URL" || echo "WARNING: HEALTH_PING_URL could not be reached" >&2
fi
