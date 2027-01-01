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

# Build images, create Swarm secrets (if missing) and deploy the DocketHall stack.
#
#   ./scripts/deploy.sh
#
# Optional env: STACK_NAME (default dockethall), DOCKETHALL_TAG (default latest),
#               DOCKETHALL_REGISTRY (e.g. "registry.example.com/" — images are pushed if set)
set -euo pipefail

cd "$(dirname "$0")/.."
STACK_NAME="${STACK_NAME:-dockethall}"
if ! [[ "$STACK_NAME" =~ ^[a-z0-9][a-z0-9-]{0,31}$ ]]; then
  echo "ERROR: STACK_NAME must match ^[a-z0-9][a-z0-9-]{0,31}$" >&2
  exit 1
fi
export STACK_NAME

# Load stack-scoped persisted defaults without clobbering caller-provided env vars.
# Primary stack uses /etc/dockethall/upgrade.env; secondary multi-city stacks use
# /etc/dockethall/stacks/<STACK_NAME>.env so cross-city settings never bleed.
load_stack_env_defaults() {
  local env_file="$1"
  [ -r "$env_file" ] || return 0
  local _saved_vars="" _k _v
  for _k in STACK_NAME DOCKETHALL_PORT DOCKETHALL_TAG DOCKETHALL_UPGRADE_COMMIT \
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
    if [ -n "${!_k+x}" ]; then
      eval "_PRE_${_k}=\"\${!_k}\""
      _saved_vars="${_saved_vars} ${_k}"
    fi
  done
  set -a
  # shellcheck disable=SC1090
  . "$env_file"
  set +a
  for _k in $_saved_vars; do
    eval "_v=\"\${_PRE_${_k}}\""
    export "${_k}=${_v}"
    unset "_PRE_${_k}"
  done
}

if [ -n "${DOCKETHALL_ENV_FILE:-}" ]; then
  STACK_ENV_FILE="$DOCKETHALL_ENV_FILE"
elif [ "$STACK_NAME" = "dockethall" ]; then
  STACK_ENV_FILE="/etc/dockethall/upgrade.env"
else
  STACK_ENV_FILE="/etc/dockethall/stacks/${STACK_NAME}.env"
fi
load_stack_env_defaults "$STACK_ENV_FILE"
if [ -z "${DOCKETHALL_SECRET_PREFIX+x}" ]; then
  if [ "$STACK_NAME" = "dockethall" ]; then
    DOCKETHALL_SECRET_PREFIX=""
  else
    DOCKETHALL_SECRET_PREFIX="${STACK_NAME}_"
  fi
fi
export DOCKETHALL_SECRET_PREFIX
# Env files written by older installers do not record the port: keep the one the
# running stack already publishes, or the host's reverse proxy loses the site.
if [ -z "${DOCKETHALL_PORT:-}" ] && command -v docker >/dev/null 2>&1; then
  DOCKETHALL_PORT="$(docker service inspect --format '{{range .Endpoint.Ports}}{{.PublishedPort}} {{end}}' "${STACK_NAME}_web" 2>/dev/null | awk 'NR==1 {print $1}' || true)"
  if ! [[ "$DOCKETHALL_PORT" =~ ^[0-9]+$ ]]; then DOCKETHALL_PORT=""; fi
fi
export DOCKETHALL_PORT="${DOCKETHALL_PORT:-8080}"
# The address in emailed links. A host with no env file would otherwise lose it at the next deploy.
if [ -z "${APP_BASE_URL:-}" ] && [ -n "${DOMAIN:-}" ]; then
  APP_BASE_URL="https://${DOMAIN}"
fi
if [ -z "${APP_BASE_URL:-}" ] && command -v docker >/dev/null 2>&1; then
  APP_BASE_URL="$(docker service inspect --format '{{range .Spec.TaskTemplate.ContainerSpec.Env}}{{println .}}{{end}}' "${STACK_NAME}_api" 2>/dev/null | sed -n 's/^APP_BASE_URL=//p' | sed -n 1p || true)"
fi
export APP_BASE_URL="${APP_BASE_URL:-}"
if [ -z "$APP_BASE_URL" ]; then
  echo "WARNING: APP_BASE_URL is not set. Emails will go out without links and password resets cannot be sent." >&2
  echo "         Deploy again with it, for example: APP_BASE_URL=https://portal.example.gov ./scripts/deploy.sh" >&2
fi
export S3_REPLICAS="${S3_REPLICAS:-1}"
export WORKER_REPLICAS="${WORKER_REPLICAS:-0}"
export DOCKETHALL_TAG="${DOCKETHALL_TAG:-latest}"
export DOCKETHALL_REGISTRY="${DOCKETHALL_REGISTRY:-}"
DOCKETHALL_PULL_ONLY="${DOCKETHALL_PULL_ONLY:-false}"
normalize_sha_tag() {
  local raw="$1"
  if [[ "$raw" =~ ^[0-9a-fA-F]{40}$ ]]; then
    echo "sha-${raw}"
  else
    echo "$raw"
  fi
}
if [ -n "${DOCKETHALL_UPGRADE_COMMIT:-}" ]; then
  DOCKETHALL_TAG="$(normalize_sha_tag "$DOCKETHALL_UPGRADE_COMMIT")"
  export DOCKETHALL_TAG
elif [ "$DOCKETHALL_PULL_ONLY" = "true" ] && [ "$DOCKETHALL_TAG" = "latest" ] && [ "${DOCKETHALL_ALLOW_MUTABLE_LATEST:-false}" != "true" ]; then
  HEAD_COMMIT="$(git rev-parse HEAD 2>/dev/null || true)"
  if [ -z "$HEAD_COMMIT" ]; then
    echo "ERROR: DOCKETHALL_PULL_ONLY=true with DOCKETHALL_TAG=latest requires a Git commit SHA or DOCKETHALL_ALLOW_MUTABLE_LATEST=true." >&2
    exit 1
  fi
  DOCKETHALL_TAG="$(normalize_sha_tag "$HEAD_COMMIT")"
  export DOCKETHALL_TAG
elif [ "$DOCKETHALL_PULL_ONLY" = "true" ]; then
  DOCKETHALL_TAG="$(normalize_sha_tag "$DOCKETHALL_TAG")"
  export DOCKETHALL_TAG
fi

# 1. Swarm mode
if [ "$(docker info --format '{{.Swarm.LocalNodeState}}')" != "active" ]; then
  echo "==> Initialising swarm"
  docker swarm init >/dev/null
fi

# A stack that is not here yet must not start, empty, beside the site that has the data.
if ! docker service inspect "${STACK_NAME}_web" >/dev/null 2>&1; then
  # "docker service ls" does not show ports in host mode, so ask each service.
  OTHER_WEB="$(docker service ls -q | xargs docker service inspect --format '{{.Spec.Name}}{{range .Endpoint.Ports}} {{.PublishedPort}}{{end}}' 2>/dev/null \
    | awk -v p="$DOCKETHALL_PORT" '{for (i = 2; i <= NF; i++) if ($i == p && !found++) print $1}' || true)"
  if [ -n "$OTHER_WEB" ]; then
    echo "ERROR: Port ${DOCKETHALL_PORT} is used by ${OTHER_WEB}, so stack '${STACK_NAME}' was not deployed. Nothing was changed." >&2
    echo "       For another city, set DOCKETHALL_PORT to a free port. If ${OTHER_WEB} is this site under an earlier name," >&2
    echo "       see \"Moving a server to the present names\" in docs/SELF_HOSTING.md." >&2
    exit 1
  fi
fi

# 2. Secrets (created once; never overwritten)
create_secret() {  # name value
  if docker secret inspect "$1" >/dev/null 2>&1; then
    echo "    secret $1 exists"
  else
    printf '%s' "$2" | docker secret create "$1" - >/dev/null
    echo "    secret $1 created"
  fi
}
rand() { { LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom || true; } | head -c 32; }

echo "==> Secrets"
create_secret "${DOCKETHALL_SECRET_PREFIX}postgres_password"   "${POSTGRES_PASSWORD:-$(rand)}"
create_secret "${DOCKETHALL_SECRET_PREFIX}session_secret"      "${SESSION_SECRET:-$(rand)}"
ENCRYPTION_KEY_SECRET="${DOCKETHALL_SECRET_PREFIX}secrets_encryption_key"
if [ -d /etc/dockethall ] && [ -w /etc/dockethall ]; then
  ENCRYPTION_KEY_FILE="/etc/dockethall/${DOCKETHALL_SECRET_PREFIX}secrets_encryption_key.key"
else
  ENCRYPTION_KEY_FILE="./.${DOCKETHALL_SECRET_PREFIX}secrets_encryption_key.key"
fi
if docker secret inspect "$ENCRYPTION_KEY_SECRET" >/dev/null 2>&1; then
  echo "    secret $ENCRYPTION_KEY_SECRET exists"
else
  if [ -n "${SECRETS_ENCRYPTION_KEY:-}" ]; then
    ENCRYPTION_KEY_VAL="$SECRETS_ENCRYPTION_KEY"
  elif [ -s "$ENCRYPTION_KEY_FILE" ]; then
    ENCRYPTION_KEY_VAL="$(tr -d '\r\n' < "$ENCRYPTION_KEY_FILE")"
    echo "    loaded $ENCRYPTION_KEY_SECRET from ${ENCRYPTION_KEY_FILE}"
  else
    ENCRYPTION_KEY_VAL="$(rand)"
  fi
  create_secret "$ENCRYPTION_KEY_SECRET" "$ENCRYPTION_KEY_VAL"
  if [ ! -s "$ENCRYPTION_KEY_FILE" ]; then
    (
      umask 077
      install -m 600 /dev/null "$ENCRYPTION_KEY_FILE"
      printf '%s\n' "$ENCRYPTION_KEY_VAL" > "$ENCRYPTION_KEY_FILE"
    )
    echo "    WARNING: encryption key written to ${ENCRYPTION_KEY_FILE} (mode 0600) — back this up off-host to recover 2FA and integration secrets"
  fi
fi
create_secret "${DOCKETHALL_SECRET_PREFIX}platform_admin_token" "${PLATFORM_ADMIN_TOKEN:-$'\n'}"
create_secret "${DOCKETHALL_SECRET_PREFIX}smtp_password"       "${SMTP_PASSWORD:-$'\n'}"
create_secret "${DOCKETHALL_SECRET_PREFIX}gemini_api_key"      "${GEMINI_API_KEY:-$'\n'}"
create_secret "${DOCKETHALL_SECRET_PREFIX}platform_support_password" "${PLATFORM_SUPPORT_PASSWORD:-$'\n'}"
SUPPORT_TOTP_SECRET="${DOCKETHALL_SECRET_PREFIX}platform_support_totp_secret"
if [ -z "${PLATFORM_SUPPORT_TOTP_SECRET:-}" ] && [ -n "${PLATFORM_SUPPORT_USERNAME:-}" ] \
   && ! docker secret inspect "$SUPPORT_TOTP_SECRET" >/dev/null 2>&1; then
  case "${MANAGED_HOSTING:-false}" in
    1|true|yes)
      echo "WARNING: PLATFORM_SUPPORT_TOTP_SECRET is not set, so platform support cannot sign in to this managed site." >&2
      echo "         See 'Platform support sign-in' in docs/SELF_HOSTING.md for how to set it." >&2
      ;;
  esac
fi
create_secret "$SUPPORT_TOTP_SECRET" "${PLATFORM_SUPPORT_TOTP_SECRET:-$'\n'}"
ADMIN_PW_SECRET="${DOCKETHALL_SECRET_PREFIX}admin_initial_password"
if ! docker secret inspect "$ADMIN_PW_SECRET" >/dev/null 2>&1; then
  GENERATED_ADMIN_PW="${ADMIN_INITIAL_PASSWORD:-$(rand)}"
  create_secret "$ADMIN_PW_SECRET" "$GENERATED_ADMIN_PW"
  if [ -d /etc/dockethall ] && [ -w /etc/dockethall ]; then
    ADMIN_PW_OUT="/etc/dockethall/${DOCKETHALL_SECRET_PREFIX}initial-admin-password"
  else
    ADMIN_PW_OUT="./.${DOCKETHALL_SECRET_PREFIX}initial-admin-password"
  fi
  (
    umask 077
    install -m 600 /dev/null "$ADMIN_PW_OUT"
    printf '%s\n' "$GENERATED_ADMIN_PW" > "$ADMIN_PW_OUT"
  )
  echo "    initial 'admin' password written to ${ADMIN_PW_OUT} (mode 0600)"
else
  echo "    secret $ADMIN_PW_SECRET exists"
fi

S3_ACCESS_SECRET="${DOCKETHALL_SECRET_PREFIX}s3_access_key"
S3_SECRET_SECRET="${DOCKETHALL_SECRET_PREFIX}s3_secret_key"
S3_CONFIG_SECRET="${DOCKETHALL_SECRET_PREFIX}seaweedfs_s3_config"
HAS_S3_ACCESS=0
HAS_S3_SECRET=0
HAS_S3_CONFIG=0
docker secret inspect "$S3_ACCESS_SECRET" >/dev/null 2>&1 && HAS_S3_ACCESS=1 || true
docker secret inspect "$S3_SECRET_SECRET" >/dev/null 2>&1 && HAS_S3_SECRET=1 || true
docker secret inspect "$S3_CONFIG_SECRET" >/dev/null 2>&1 && HAS_S3_CONFIG=1 || true

if [ "$HAS_S3_CONFIG" -eq 0 ] && { [ "$HAS_S3_ACCESS" -eq 1 ] || [ "$HAS_S3_SECRET" -eq 1 ]; }; then
  if [ -z "${S3_ACCESS_KEY:-}" ] || [ -z "${S3_SECRET_KEY:-}" ]; then
    echo "ERROR: ${S3_ACCESS_SECRET}/${S3_SECRET_SECRET} already exist, but ${S3_CONFIG_SECRET} is missing." >&2
    echo "       Supply matching S3_ACCESS_KEY and S3_SECRET_KEY env vars or remove all three secrets to regenerate." >&2
    exit 1
  fi
fi

if [ "$HAS_S3_CONFIG" -eq 0 ]; then
  if command -v python3 >/dev/null 2>&1; then
    :
  elif command -v jq >/dev/null 2>&1; then
    :
  else
    echo "ERROR: python3 or jq is required to safely encode ${S3_CONFIG_SECRET} JSON." >&2
    exit 1
  fi
fi

S3_ACCESS_VAL="${S3_ACCESS_KEY:-$(rand)}"
S3_SECRET_VAL="${S3_SECRET_KEY:-$(rand)}"
create_secret "$S3_ACCESS_SECRET" "$S3_ACCESS_VAL"
create_secret "$S3_SECRET_SECRET" "$S3_SECRET_VAL"
if [ "$HAS_S3_CONFIG" -eq 0 ]; then
  if command -v python3 >/dev/null 2>&1; then
    S3_CONFIG_JSON="$(S3_ACCESS_VAL="$S3_ACCESS_VAL" S3_SECRET_VAL="$S3_SECRET_VAL" python3 -c 'import json, os; print(json.dumps({"identities": [{"name": "dockethall", "credentials": [{"accessKey": os.environ["S3_ACCESS_VAL"], "secretKey": os.environ["S3_SECRET_VAL"]}], "actions": ["Admin", "Read", "List", "Tagging", "Write"]}]}, separators=(",", ":")))')"
  else
    S3_CONFIG_JSON="$(jq -cn --arg ak "$S3_ACCESS_VAL" --arg sk "$S3_SECRET_VAL" '{identities:[{name:"dockethall",credentials:[{accessKey:$ak,secretKey:$sk}],actions:["Admin","Read","List","Tagging","Write"]}]}')"
  fi
  create_secret "$S3_CONFIG_SECRET" "$S3_CONFIG_JSON"
else
  echo "    secret $S3_CONFIG_SECRET exists"
fi

if [ "$(uname -s)" = "Linux" ] && [ ! -x /usr/local/sbin/dockethall-firewall.sh ]; then
  echo "WARNING: /usr/local/sbin/dockethall-firewall.sh not found; port ${DOCKETHALL_PORT:-8080} is bound on 0.0.0.0 via Swarm host mode." >&2
  echo "         Run scripts/install-vps.sh or configure a host firewall (UFW/DOCKER-USER) before exposing to untrusted networks." >&2
fi

# 3. Images
IMAGE_api="${DOCKETHALL_REGISTRY}dockethall-api:${DOCKETHALL_TAG}"
IMAGE_web="${DOCKETHALL_REGISTRY}dockethall-web:${DOCKETHALL_TAG}"
STACK_FILES=(-c docker-stack.yml)
if [ "$DOCKETHALL_PULL_ONLY" = "true" ]; then
  echo "==> Pulling pre-built images (${DOCKETHALL_REGISTRY:-local} tag=${DOCKETHALL_TAG})"
  # shellcheck source=scripts/image-signature.sh
  . scripts/image-signature.sh
  VERIFY_IMAGES=false
  if image_verification_enabled; then VERIFY_IMAGES=true; ensure_cosign; fi
  # Resolve each tag once; that digest is what gets checked and what gets deployed.
  for name in api web; do
    IMG_REF="${DOCKETHALL_REGISTRY}dockethall-${name}:${DOCKETHALL_TAG}"
    PULL_OUTPUT="$(docker pull "$IMG_REF")"
    printf '%s\n' "$PULL_OUTPUT"
    DIGEST="$(sed -n 's/^Digest: //p' <<<"$PULL_OUTPUT")"
    if [[ "$DIGEST" =~ ^sha256:[0-9a-f]{64}$ ]]; then
      printf -v "IMAGE_${name}" '%s' "${IMG_REF}@${DIGEST}"
    elif [ "$VERIFY_IMAGES" = "true" ]; then
      echo "ERROR: Docker did not report a digest for ${IMG_REF}, so its signature cannot be checked." >&2
      exit 1
    fi
    if [ "$VERIFY_IMAGES" = "true" ]; then verify_image "${IMG_REF%:*}@${DIGEST}" "$DOCKETHALL_TAG"; fi
  done
  IMAGE_OVERRIDE="$(mktemp)"
  trap 'rm -f "$IMAGE_OVERRIDE"' EXIT
  printf 'services:\n  api:\n    image: "%s"\n  worker:\n    image: "%s"\n  web:\n    image: "%s"\n' \
    "$IMAGE_api" "$IMAGE_api" "$IMAGE_web" > "$IMAGE_OVERRIDE"
  STACK_FILES+=(-c "$IMAGE_OVERRIDE")
else
  echo "==> Building images (web/Dockerfile compiles frontend in multi-stage build)"
  COMMIT_SHA="$(git rev-parse --short HEAD 2>/dev/null || echo unknown)"
  IMAGES="api:api web:web"
  for pair in $IMAGES; do
    name="${pair%%:*}"; ctx="${pair#*:}"
    if [ "$name" = "api" ]; then
      docker build -q --build-arg "DOCKETHALL_COMMIT=${COMMIT_SHA}" -t "${DOCKETHALL_REGISTRY}dockethall-${name}:${DOCKETHALL_TAG}" "$ctx"
    else
      docker build -q -t "${DOCKETHALL_REGISTRY}dockethall-${name}:${DOCKETHALL_TAG}" "$ctx"
    fi
    if [ -n "$DOCKETHALL_REGISTRY" ]; then docker push "${DOCKETHALL_REGISTRY}dockethall-${name}:${DOCKETHALL_TAG}"; fi
  done
fi

# 4. Stop here if stored records would keep the new version from starting
./scripts/check-stored-data.sh "$IMAGE_api"

# 5. Deploy
# Swarm configs are immutable, so key the db_init config name to a content hash of db/init.sql.
if command -v sha256sum >/dev/null 2>&1; then
  DB_INIT_CONFIG_HASH="$(sha256sum db/init.sql | cut -c1-12)"
elif command -v shasum >/dev/null 2>&1; then
  DB_INIT_CONFIG_HASH="$(shasum -a 256 db/init.sql | cut -c1-12)"
else
  DB_INIT_CONFIG_HASH="$(python3 -c 'import hashlib; print(hashlib.sha256(open("db/init.sql","rb").read()).hexdigest()[:12])')"
fi
export DB_INIT_CONFIG_HASH

echo "==> Deploying stack '$STACK_NAME'"
DEPLOY_FLAGS=()
if docker stack deploy --help 2>&1 | grep -- '--detach' >/dev/null; then
  DEPLOY_FLAGS+=(--detach=true)
fi
service_spec() { docker service inspect --format '{{json .Spec.TaskTemplate}}' "${STACK_NAME}_$1" 2>/dev/null || true; }
UPDATE_SVCS="api worker web"
for svc in $UPDATE_SVCS; do printf -v "BEFORE_${svc}" '%s' "$(service_spec "$svc")"; done
docker stack deploy "${DEPLOY_FLAGS[@]}" "${STACK_FILES[@]}" "$STACK_NAME"

# Docker refuses an update, and changes nothing, while it is still working on the service itself. Only that is tried again.
update_service() {
  local out try
  for try in 1 2 3 4 5; do
    if out="$(docker service update --detach=true --force --quiet --image "$1" "$2" 2>&1)"; then return 0; fi
    case "$out" in *"update out of sequence"*) sleep "$try" ;; *) break ;; esac
  done
  printf '%s\n' "$out" >&2
  return 1
}
# A freshly built image can have the name of the running one, so "stack deploy" sees no change: force those services.
# One that was not there before has just been created from that image, and needs nothing more.
# Never update a service twice: Docker remembers one earlier version, and could then only roll back to this new one.
# shellcheck disable=SC2034  # read below through ${!IMAGE_VAR}
IMAGE_worker="$IMAGE_api"
for svc in $UPDATE_SVCS; do
  BEFORE_VAR="BEFORE_${svc}"
  if [ -z "${!BEFORE_VAR}" ] || [ "${!BEFORE_VAR}" != "$(service_spec "$svc")" ]; then continue; fi
  IMAGE_VAR="IMAGE_${svc}"
  update_service "${!IMAGE_VAR}" "${STACK_NAME}_${svc}"
done

echo
echo "Dashboard:       http://localhost:${DOCKETHALL_PORT}"
echo "Status:        docker stack services $STACK_NAME"
