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

# Provision an isolated CivicDesk stack for a municipality.
#
# Example:
#   STACK_NAME=northfield CIVICDESK_PORT=8081 \
#   APP_BASE_URL=https://portal.northfield.gov COOKIE_SECURE=true \
#   SMTP_HOST=smtp.postmarkapp.com SMTP_PORT=587 \
#   SMTP_SENDER_EMAIL=alerts@northfield.gov SMTP_PASSWORD=... \
#   ./scripts/provision-city.sh
set -euo pipefail

cd "$(dirname "$0")/.."

if [ -z "${STACK_NAME:-}" ]; then
  echo "Usage: STACK_NAME=<slug> [CIVICDESK_PORT=8080] [APP_BASE_URL=https://...] $0" >&2
  exit 1
fi
if ! [[ "$STACK_NAME" =~ ^[a-z0-9][a-z0-9-]{0,31}$ ]]; then
  echo "ERROR: STACK_NAME must match ^[a-z0-9][a-z0-9-]{0,31}$" >&2
  exit 1
fi

export STACK_NAME
export CIVICDESK_PORT="${CIVICDESK_PORT:-8080}"
if ! [[ "$CIVICDESK_PORT" =~ ^[0-9]+$ ]] || [ "$CIVICDESK_PORT" -lt 1024 ] || [ "$CIVICDESK_PORT" -gt 65535 ]; then
  echo "ERROR: CIVICDESK_PORT must be an integer between 1024 and 65535" >&2
  exit 1
fi
export COOKIE_SECURE="${COOKIE_SECURE:-true}"
export APP_BASE_URL="${APP_BASE_URL:-}"
export SEED_CITY_PROFILE="${SEED_CITY_PROFILE:-}"

if [ -z "${FRONTEND_SUBNET:-}" ]; then
  _SUBNET_OCTET=$(( ((CIVICDESK_PORT - 1024) % 250) + 1 ))
  export FRONTEND_SUBNET="10.241.${_SUBNET_OCTET}.0/24"
fi
export TRUSTED_PROXIES="${TRUSTED_PROXIES:-127.0.0.1,${FRONTEND_SUBNET}}"

echo "==> Provisioning CivicDesk stack '${STACK_NAME}' on port ${CIVICDESK_PORT} (subnet ${FRONTEND_SUBNET})"
./scripts/deploy.sh
