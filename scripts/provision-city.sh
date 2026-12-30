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

# Provision an isolated DocketHall stack for a municipality.
#
# Example:
#   STACK_NAME=northfield DOCKETHALL_PORT=8081 \
#   APP_BASE_URL=https://portal.northfield.gov COOKIE_SECURE=true \
#   SMTP_HOST=smtp.postmarkapp.com SMTP_PORT=587 \
#   SMTP_SENDER_EMAIL=alerts@northfield.gov SMTP_PASSWORD=... \
#   ./scripts/provision-city.sh
set -euo pipefail

cd "$(dirname "$0")/.."

if [ -z "${STACK_NAME:-}" ]; then
  echo "Usage: STACK_NAME=<slug> [DOCKETHALL_PORT=8080] [APP_BASE_URL=https://...] $0" >&2
  exit 1
fi
if ! [[ "$STACK_NAME" =~ ^[a-z0-9][a-z0-9-]{0,31}$ ]]; then
  echo "ERROR: STACK_NAME must match ^[a-z0-9][a-z0-9-]{0,31}$" >&2
  exit 1
fi

export STACK_NAME
export DOCKETHALL_PORT="${DOCKETHALL_PORT:-8080}"
if ! [[ "$DOCKETHALL_PORT" =~ ^[0-9]+$ ]] || [ "$DOCKETHALL_PORT" -lt 1024 ] || [ "$DOCKETHALL_PORT" -gt 65535 ]; then
  echo "ERROR: DOCKETHALL_PORT must be an integer between 1024 and 65535" >&2
  exit 1
fi
export COOKIE_SECURE="${COOKIE_SECURE:-true}"
export APP_BASE_URL="${APP_BASE_URL:-}"
export SEED_CITY_PROFILE="${SEED_CITY_PROFILE:-}"

if [ -z "${FRONTEND_SUBNET:-}" ]; then
  _EXISTING_SUBNETS=""
  if command -v docker >/dev/null 2>&1; then
    _NET_IDS="$(docker network ls -q 2>/dev/null || true)"
    if [ -n "$_NET_IDS" ]; then
      # shellcheck disable=SC2086
      _EXISTING_SUBNETS="$(docker network inspect --format '{{range .IPAM.Config}}{{.Subnet}} {{end}}' $_NET_IDS 2>/dev/null || true)"
    fi
  fi
  _BASE_OCTET=$(( ((DOCKETHALL_PORT - 1024) % 250) + 1 ))
  _CHOSEN_SUBNET=""
  _OFFSET=0
  while [ "$_OFFSET" -lt 250 ]; do
    _CAND_OCTET=$(( ((_BASE_OCTET - 1 + _OFFSET) % 250) + 1 ))
    _CAND_SUBNET="10.241.${_CAND_OCTET}.0/24"
    case " ${_EXISTING_SUBNETS} " in
      *" ${_CAND_SUBNET} "*)
        # Allow reusing our own existing frontend network subnet on re-provision
        _OWN_SUBNET=""
        if command -v docker >/dev/null 2>&1; then
          _OWN_SUBNET="$(docker network inspect --format '{{range .IPAM.Config}}{{.Subnet}}{{end}}' "${STACK_NAME}_frontend" 2>/dev/null || true)"
        fi
        if [ "$_OWN_SUBNET" = "$_CAND_SUBNET" ]; then
          _CHOSEN_SUBNET="$_CAND_SUBNET"
          break
        fi
        ;;
      *)
        _CHOSEN_SUBNET="$_CAND_SUBNET"
        break
        ;;
    esac
    _OFFSET=$(( _OFFSET + 1 ))
  done
  if [ -z "$_CHOSEN_SUBNET" ]; then
    echo "ERROR: Unable to find an unused 10.241.X.0/24 FRONTEND_SUBNET; specify FRONTEND_SUBNET explicitly." >&2
    exit 1
  fi
  export FRONTEND_SUBNET="$_CHOSEN_SUBNET"
fi
export TRUSTED_PROXIES="${TRUSTED_PROXIES:-127.0.0.1,${FRONTEND_SUBNET}}"
if [ -z "${TRUST_DOCKER_HOST_GATEWAY+x}" ]; then
  if [ -x /usr/local/sbin/dockethall-firewall.sh ]; then
    export TRUST_DOCKER_HOST_GATEWAY="true"
  else
    export TRUST_DOCKER_HOST_GATEWAY="false"
  fi
fi

# Persist isolated stack configuration on VPS hosts so future upgrades/redeploys
# preserve this city's settings without inheriting /etc/dockethall/upgrade.env.
FIREWALL_FAILED=false
if [ "$STACK_NAME" != "dockethall" ] && [ -d /etc/dockethall ] && [ -w /etc/dockethall ]; then
  STACKS_DIR="/etc/dockethall/stacks"
  STACK_ENV_FILE="${STACKS_DIR}/${STACK_NAME}.env"
  (
    umask 077
    mkdir -p "$STACKS_DIR"
    chmod 700 "$STACKS_DIR"
    install -m 600 /dev/null "$STACK_ENV_FILE"
    # Every setting deploy.sh and docker-stack.yml read, so an upgrade keeps them.
    for _kv_name in STACK_NAME DOCKETHALL_PORT DOCKETHALL_TAG \
                    DOCKETHALL_REGISTRY DOCKETHALL_PULL_ONLY DOCKETHALL_ALLOW_MUTABLE_LATEST \
                    DOCKETHALL_VERIFY_IMAGE_SIG DOCKETHALL_COSIGN_KEY \
                    DOCKETHALL_COSIGN_OIDC_ISSUER DOCKETHALL_COSIGN_IDENTITY_REGEXP \
                    APP_BASE_URL DOMAIN COOKIE_SECURE STORAGE_BACKEND S3_REPLICAS \
                    ENABLE_EXPERIMENTAL_FEATURES \
                    SEED_CITY_PROFILE MULTI_TENANT TENANT_BASE_DOMAIN ALLOW_TENANT_HEADER \
                    FRONTEND_SUBNET TRUSTED_PROXIES FORWARDED_ALLOW_IPS \
                    WEB_TRUSTED_PROXIES TRUST_DOCKER_HOST_GATEWAY \
                    DEFAULT_FEE_SCHEDULE_URL DEFAULT_FEE_SCHEDULE_LABEL \
                    SMTP_HOST SMTP_PORT SMTP_USERNAME SMTP_SENDER_EMAIL MANAGED_HOSTING \
                    DAILY_DIGEST_ENABLED WORKER_REPLICAS POSTGRES_USE_APP_ROLE PLATFORM_SUPPORT_USERNAME DOCKETHALL_GITHUB_REPO \
                    DOCKETHALL_UPGRADE_SOURCE DOCKETHALL_SECRET_PREFIX \
                    PLATFORM_ADMIN_TOKEN_FILE SESSION_SECRET_FILE SECRETS_ENCRYPTION_KEY_FILE \
                    SMTP_PASSWORD_FILE GEMINI_API_KEY_FILE PLATFORM_SUPPORT_PASSWORD_FILE; do
      if [ -n "${!_kv_name+x}" ]; then
        printf '%s=%q\n' "$_kv_name" "${!_kv_name}" >> "$STACK_ENV_FILE"
      fi
    done
  )
  export DOCKETHALL_ENV_FILE="$STACK_ENV_FILE"
  if [ -x /usr/local/sbin/dockethall-firewall.sh ]; then
    /usr/local/sbin/dockethall-firewall.sh || FIREWALL_FAILED=true
  fi
  # The nightly job must cover this city too (older installers scheduled only the primary stack).
  if [ -w /etc/cron.d/dockethall ]; then
    sed -i 's#/scripts/backup-offsite\.sh#/scripts/backup-all.sh#' /etc/cron.d/dockethall
  else
    echo "WARNING: /etc/cron.d/dockethall not found; schedule scripts/backup-all.sh yourself to back this city up nightly." >&2
  fi
fi

echo "==> Provisioning DocketHall stack '${STACK_NAME}' on port ${DOCKETHALL_PORT} (subnet ${FRONTEND_SUBNET})"
./scripts/deploy.sh

if [ "$FIREWALL_FAILED" = "true" ]; then
  echo >&2
  echo "WARNING: '${STACK_NAME}' is deployed, but THE FIREWALL RULES FAILED." >&2
  echo "         Port ${DOCKETHALL_PORT}, and possibly other cities' ports, may be open from outside." >&2
  echo "         Run /usr/local/sbin/dockethall-firewall.sh as root to see why, and block them until it succeeds." >&2
  exit 1
fi
