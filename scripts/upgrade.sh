#!/usr/bin/env bash
# Host-side updater invoked by dockethall-upgrade.service when the Admin UI
# writes /var/lib/dockethall-upgrade/request.json.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
UPGRADE_DIR="${UPGRADE_DIR:-/var/lib/dockethall-upgrade}"
INSTALL_DIR="${INSTALL_DIR:-/opt/dockethall}"
ENV_FILE="${ENV_FILE:-/etc/dockethall/upgrade.env}"
STACKS_DIR="${STACKS_DIR:-/etc/dockethall/stacks}"
CRON_FILE="${CRON_FILE:-/etc/cron.d/dockethall}"
STATUS_FILE="${UPGRADE_DIR}/status.json"
LOG_DIR="${LOG_DIR:-/var/log/dockethall}"
LOG_FILE="${LOG_DIR}/upgrade.log"
REQUEST_FILE="${UPGRADE_DIR}/request.json"
# Set by the version before, when this run goes on from a release that had to be installed first: that release.
# Every later version must understand it, so never rename it.
CONTINUED_FROM="${DOCKETHALL_UPGRADE_CONTINUED_FROM:-}"
unset DOCKETHALL_UPGRADE_CONTINUED_FROM

write_status() {
  local state="$1"
  local msg="$2"
  local commit="${3:-}"
  python3 -c '
import datetime, json, os, shutil, sys, tempfile
data = {
    "state": sys.argv[1],
    "message": sys.argv[2],
    "commit": sys.argv[3],
    "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
}
status_path = sys.argv[4]
status_dir = os.path.dirname(status_path) or "."
fd, tmp_path = tempfile.mkstemp(prefix=".status_", suffix=".tmp", dir=status_dir)
try:
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f)
        # By descriptor: the API container owns this directory and could swap the path.
        os.fchmod(f.fileno(), 0o644)
        try:
            os.fchown(f.fileno(), 10001, 10001)
        except OSError:
            pass
    if os.path.isdir(status_path) and not os.path.islink(status_path):
        shutil.rmtree(status_path)  # left by the API container; a file cannot replace it
    os.replace(tmp_path, status_path)
except Exception:
    try:
        os.unlink(tmp_path)
    except OSError:
        pass
    raise
' "$state" "$msg" "$commit" "$STATUS_FILE"
}

# Whatever ends this script, the Admin UI must never be left showing "running".
STATUS_FINAL=false
FAIL_REASON=""
finalise_status() {
  local code=$?
  [ "$STATUS_FINAL" = "true" ] && return 0
  write_status "failed" \
    "Upgrade failed. ${CONTINUED_FROM:+${CONTINUED_FROM} was installed first, but the next step failed. }${FAIL_REASON:+${FAIL_REASON} }Check /var/log/dockethall/upgrade.log for details." \
    "$(git -C "$INSTALL_DIR" rev-parse --short HEAD 2>/dev/null || true)" || true
  exit "$((code == 0 ? 1 : code))"
}
trap finalise_status EXIT
trap 'FAIL_REASON="The updater was interrupted."; exit 143' HUP INT TERM

fail() {
  FAIL_REASON="$1"
  echo "ERROR: $1" >&2
  exit 1
}

mkdir -p "$UPGRADE_DIR"
mkdir -p "$LOG_DIR"
chmod 700 "$LOG_DIR"
if [ -L "$REQUEST_FILE" ]; then
  rm -f "$REQUEST_FILE"
  fail "Symlink request.json rejected."
fi
# The API container owns this directory. The request is never opened, because a named pipe would hold this script
# forever, and whatever has its name is removed, because a folder left there would stop every later upgrade.
rm -rf -- "$REQUEST_FILE"

umask 077
[ -n "$CONTINUED_FROM" ] || : > "$LOG_FILE"
chmod 600 "$LOG_FILE"
exec >> "$LOG_FILE" 2>&1

echo "==> Starting DocketHall upgrade at $(date -u)"
write_status "running" "Pulling latest code from GitHub..."

if [ -f "$ENV_FILE" ]; then
  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +a
fi

cd "$INSTALL_DIR"
if [ -n "$(git status --porcelain)" ]; then
  fail "Working tree is dirty; refusing automated upgrade."
fi
UPGRADE_BRANCH="${DOCKETHALL_UPGRADE_BRANCH:-main}"
if ! [[ "$UPGRADE_BRANCH" =~ ^[A-Za-z0-9._/-]+$ ]]; then
  fail "Invalid DOCKETHALL_UPGRADE_BRANCH '${UPGRADE_BRANCH}'."
fi
# shellcheck source=scripts/release-tag.sh
. "${SCRIPT_DIR}/release-tag.sh"
fetch_branch_and_release_tags "$UPGRADE_BRANCH"
REMOTE_REF="refs/remotes/origin/${UPGRADE_BRANCH}"
# Accept only code signed with the pinned release key; set DOCKETHALL_VERIFY_GIT_SIG=false in $ENV_FILE only for unsigned dev branches.
if [ "${DOCKETHALL_VERIFY_GIT_SIG:-true}" = "true" ]; then
  use_installed_release_key \
    || fail "The release signing key ${RELEASE_KEY_FINGERPRINT} could not be loaded from the installed version."
  REMOTE_REF="$(verified_release_ref "$UPGRADE_BRANCH" HEAD)" \
    || fail "origin/${UPGRADE_BRANCH} is not signed with the release key, and there is no signed release tag newer than the installed version."
else
  echo "WARNING: DOCKETHALL_VERIFY_GIT_SIG=${DOCKETHALL_VERIFY_GIT_SIG}: installing origin/${UPGRADE_BRANCH} without checking who signed it. Remove the setting from ${ENV_FILE} to install signed releases only."
fi

# The checkout, and what each stack last ran: a step that failed leaves a stack behind the checkout.
installed_commits() {
  local envf commit
  git rev-parse HEAD
  for envf in "$ENV_FILE" "$STACKS_DIR"/*.env; do
    [ -r "$envf" ] || continue
    commit="$(sed -n 's/^DOCKETHALL_TAG=sha-\([0-9a-f]\{40\}\)$/\1/p' "$envf" | tail -n 1)"
    if [ -n "$commit" ] && git cat-file -e "${commit}^{commit}" 2>/dev/null; then echo "$commit"; fi
  done
}

# When the new version cannot update what is installed, go to a release that can, and on from there.
# shellcheck source=scripts/upgrade-path.sh
. "${SCRIPT_DIR}/upgrade-path.sh"
STOP=""
INSTALLED=()
while read -r commit; do INSTALLED+=("$commit"); done < <(installed_commits)
if ! accepts_upgrade_from "$REMOTE_REF" "${INSTALLED[@]}"; then
  use_installed_release_key \
    || fail "The release signing key ${RELEASE_KEY_FINGERPRINT} could not be loaded from the installed version."
  STOP="$(release_on_the_way "$REMOTE_REF" "${INSTALLED[@]}")" \
    || fail "The newest version cannot update this one directly, and no signed release leads from here to it. This step changed nothing."
  REMOTE_REF="refs/tags/${STOP}"
  # Each step moves the checkout forward, so there is an end to them.
  if [ -n "$CONTINUED_FROM" ] && [ "$(git rev-parse "${REMOTE_REF}^{commit}")" = "$(git rev-parse HEAD)" ]; then
    fail "${STOP} is installed, but a stack is not recorded as running it."
  fi
  echo "==> The newest version cannot update this one directly; installing ${STOP} first"
fi

# Every stack is recorded as running this commit, so there is nothing to back up or restart.
is_everything_on() {  # commit
  local envf
  [ "$(git rev-parse HEAD)" = "$1" ] || return 1
  for envf in "$ENV_FILE" "$STACKS_DIR"/*.env; do
    [ -e "$envf" ] || continue
    grep -qx "DOCKETHALL_TAG=sha-$1" "$envf" || return 1
  done
}
if [ -z "$CONTINUED_FROM" ] && [ -f "$ENV_FILE" ] && is_everything_on "$(git rev-parse "${REMOTE_REF}^{commit}")"; then
  echo "==> Already on the newest version"
  write_status "succeeded" "Already on the newest version." "$(git rev-parse --short HEAD)"
  STATUS_FINAL=true
  exit 0
fi

# As the nightly job does, and before anything changes. Servers without backup settings have no job to repeat.
BACKUP_ENV="${BACKUP_ENV:-/etc/dockethall/backup.env}"
if [ -n "$CONTINUED_FROM" ]; then
  echo "==> The backup from before ${CONTINUED_FROM} was installed is kept; no other is made"
elif [ "${DOCKETHALL_BACKUP_BEFORE_UPGRADE:-true}" != "true" ]; then
  echo "WARNING: Upgrading without a backup, because DOCKETHALL_BACKUP_BEFORE_UPGRADE is not true."
elif [ -r "$BACKUP_ENV" ]; then
  echo "==> Backing up every city before the upgrade"
  write_status "running" "Backing up before the upgrade..."
  # A clean environment: nothing from upgrade.env may reach the backup of another city.
  # shellcheck disable=SC2016  # expanded by the inner shell
  env -i PATH="$PATH" HOME="${HOME:-/root}" STACKS_DIR="$STACKS_DIR" \
    bash -c 'set -a; . "$1"; set +a; exec "$2"' _ "$BACKUP_ENV" "${SCRIPT_DIR}/backup-all.sh" \
    || fail "The backup before the upgrade failed, so nothing was changed."
else
  echo "WARNING: No backup was made, because ${BACKUP_ENV} does not exist."
fi

git merge --ff-only "$REMOTE_REF"
FULL_COMMIT="$(git rev-parse HEAD 2>/dev/null || echo unknown)"
NEW_COMMIT="$(git rev-parse --short HEAD 2>/dev/null || echo unknown)"
echo "==> Deploying commit ${NEW_COMMIT}"
write_status "running" "Updating containers to ${NEW_COMMIT}..." "$NEW_COMMIT"

update_persisted_tag() {
  local envf="$1"
  local new_tag="$2"
  [ -f "$envf" ] && [ -w "$envf" ] || return 0
  local tmpf="${envf}.tmp.$$"
  (
    umask 077
    install -m 600 /dev/null "$tmpf"
    if grep -q '^DOCKETHALL_TAG=' "$envf"; then
      awk -v tag="$new_tag" '
        /^DOCKETHALL_TAG=/ { print "DOCKETHALL_TAG=" tag; next }
        { print }
      ' "$envf" > "$tmpf"
    else
      cat "$envf" > "$tmpf"
      printf 'DOCKETHALL_TAG=%q\n' "$new_tag" >> "$tmpf"
    fi
    mv -f "$tmpf" "$envf"
  )
}

# Deploys are detached, so watch Swarm until the new containers are in service.
# Returns non-zero if the update rolls back, stalls, or runs another commit.
wait_for_stack() {  # stack
  local stack="$1" deadline=$((SECONDS + ${DOCKETHALL_UPGRADE_TIMEOUT:-900}))
  local svc state image replicas cid commit pending
  local services
  while :; do
    pending=""
    services=("${stack}_api" "${stack}_web")
    # The worker is optional: watched only when this stack runs one.
    replicas="$(docker service ls --filter "label=com.docker.stack.namespace=${stack}" --format '{{.Name}} {{.Replicas}}' \
      | awk -v s="${stack}_worker" '$1==s && !found++ {print $2}')"
    if [ -n "$replicas" ] && [ "${replicas##*/}" != "0" ]; then services+=("${stack}_worker"); fi
    for svc in "${services[@]}"; do
      state="$(docker service inspect --format '{{if .UpdateStatus}}{{.UpdateStatus.State}}{{end}}' "$svc" 2>/dev/null || true)"
      case "$state" in
        rollback*|paused)
          echo "ERROR: ${svc} did not start on the new version (update state: ${state})." >&2
          return 1
          ;;
      esac
      image="$(docker service inspect --format '{{.Spec.TaskTemplate.ContainerSpec.Image}}' "$svc" 2>/dev/null || true)"
      replicas="$(docker service ls --filter "label=com.docker.stack.namespace=${stack}" --format '{{.Name}} {{.Replicas}}' \
        | awk -v s="$svc" '$1==s && !found++ {print $2}')"
      if [ "$state" != "completed" ] || [[ "$image" != *":sha-${FULL_COMMIT}"* ]] \
        || [ "${replicas%%/*}" != "${replicas##*/}" ] || [ "${replicas%%/*}" = "0" ]; then
        pending="${pending} ${svc}(${state:-starting}, ${replicas:-0/0})"
      fi
    done
    if [ -z "$pending" ]; then
      cid="$(docker ps -q --filter "label=com.docker.swarm.service.name=${stack}_api" --filter status=running | sed -n 1p)"
      commit="$(docker inspect --format '{{range .Config.Env}}{{println .}}{{end}}' "$cid" 2>/dev/null | sed -n 's/^DOCKETHALL_COMMIT=//p' | sed -n 1p || true)"
      if [ "${#commit}" -ge 7 ] && [[ "$FULL_COMMIT" == "$commit"* ]]; then
        return 0
      fi
      echo "ERROR: ${stack}_api is running commit '${commit:-unknown}', expected ${FULL_COMMIT}." >&2
      return 1
    fi
    if [ "$SECONDS" -ge "$deadline" ]; then
      echo "ERROR: Timed out waiting for:${pending}" >&2
      return 1
    fi
    sleep "${DOCKETHALL_UPGRADE_POLL_SECONDS:-5}"
  done
}

# After a service went back to its previous version, take the others back as well, so that the web and api match.
# Returns non-zero unless the previous version is then in service.
put_back() {  # stack
  local stack="$1" deadline=$((SECONDS + ${DOCKETHALL_UPGRADE_TIMEOUT:-300}))
  local svc state image replicas pending
  for svc in api web worker; do
    state="$(docker service inspect --format '{{if .UpdateStatus}}{{.UpdateStatus.State}}{{end}}' "${stack}_${svc}" 2>/dev/null || true)"
    image="$(docker service inspect --format '{{.Spec.TaskTemplate.ContainerSpec.Image}}' "${stack}_${svc}" 2>/dev/null || true)"
    if [[ "$state" != rollback* ]] && [[ "$image" == *":sha-${FULL_COMMIT}"* ]]; then
      docker service rollback --detach=true "${stack}_${svc}" >/dev/null 2>&1 || true
    fi
  done
  while :; do
    pending=""
    for svc in api web; do
      image="$(docker service inspect --format '{{.Spec.TaskTemplate.ContainerSpec.Image}}' "${stack}_${svc}" 2>/dev/null || true)"
      replicas="$(docker service ls --filter "label=com.docker.stack.namespace=${stack}" --format '{{.Name}} {{.Replicas}}' \
        | awk -v s="${stack}_${svc}" '$1==s && !found++ {print $2}')"
      if [[ "$image" == *":sha-${FULL_COMMIT}"* ]] || [ "${replicas%%/*}" != "${replicas##*/}" ] || [ "${replicas%%/*}" = "0" ]; then
        pending="${pending} ${stack}_${svc}"
      fi
    done
    [ -n "$pending" ] || return 0
    if [ "$SECONDS" -ge "$deadline" ]; then
      echo "ERROR: The previous version is not running:${pending}" >&2
      return 1
    fi
    sleep "${DOCKETHALL_UPGRADE_POLL_SECONDS:-5}"
  done
}

DOCKETHALL_ENV_FILE="$ENV_FILE" DOCKETHALL_UPGRADE_COMMIT="$FULL_COMMIT" ./scripts/deploy.sh || {
  code=$?
  [ "$code" -ne 3 ] || fail "The new version cannot use the stored data as it is; the upgrade log says why. Nothing was deployed and the site keeps running."
  exit "$code"
}
write_status "running" "Waiting for containers to become healthy..." "$NEW_COMMIT"
PRIMARY_STACK="${STACK_NAME:-dockethall}"
wait_for_stack "$PRIMARY_STACK" || {
  if put_back "$PRIMARY_STACK"; then
    fail "The new version did not start, so the previous one was put back."
  fi
  fail "The new version did not start, and the previous one is not running either. On the server, run ${INSTALL_DIR}/scripts/deploy.sh to start it again."
}
update_persisted_tag "$ENV_FILE" "sha-${FULL_COMMIT}"

# Each secondary city is deployed from its own env file in a clean environment:
# deploy.sh lets existing variables win, so nothing sourced above may reach it.
# Only where images come from is shared by the whole host.
deploy_secondary_stack() {  # slug env-file
  local slug="$1" stack_env="$2" name
  local vars=(PATH="$PATH" HOME="${HOME:-/root}")
  for name in DOCKER_HOST DOCKER_CONFIG; do
    if [ -n "${!name:-}" ]; then vars+=("${name}=${!name}"); fi
  done
  for name in DOCKETHALL_PULL_ONLY DOCKETHALL_REGISTRY DOCKETHALL_VERIFY_IMAGE_SIG DOCKETHALL_COSIGN_KEY \
              DOCKETHALL_COSIGN_OIDC_ISSUER DOCKETHALL_COSIGN_IDENTITY_REGEXP; do
    if [ -n "${!name:-}" ] && ! grep -q "^${name}=" "$stack_env"; then vars+=("${name}=${!name}"); fi
  done
  env -i "${vars[@]}" \
    STACK_NAME="$slug" \
    DOCKETHALL_ENV_FILE="$stack_env" \
    DOCKETHALL_UPGRADE_COMMIT="$FULL_COMMIT" \
    ./scripts/deploy.sh
}

FAILED_STACKS=""
for stack_env in "$STACKS_DIR"/*.env; do
  [ -r "$stack_env" ] || continue
  stack_slug="$(basename "$stack_env" .env)"
  [[ "$stack_slug" =~ ^[a-z0-9][a-z0-9-]{0,31}$ ]] || continue
  echo "==> Upgrading secondary stack '${stack_slug}' to ${NEW_COMMIT}"
  write_status "running" "Updating ${stack_slug} to ${NEW_COMMIT}..." "$NEW_COMMIT"
  if deploy_secondary_stack "$stack_slug" "$stack_env" && wait_for_stack "$stack_slug"; then
    update_persisted_tag "$stack_env" "sha-${FULL_COMMIT}"
  else
    echo "ERROR: Upgrade of stack '${stack_slug}' failed." >&2
    put_back "$stack_slug" || true
    FAILED_STACKS="${FAILED_STACKS} ${stack_slug}"
  fi
done

# Older installers scheduled a nightly backup of the primary stack only.
if [ -w "$CRON_FILE" ]; then
  sed -i.bak 's#/scripts/backup-offsite\.sh#/scripts/backup-all.sh#' "$CRON_FILE" && rm -f "${CRON_FILE}.bak"
fi

[ -z "$FAILED_STACKS" ] || fail "${PRIMARY_STACK} was upgraded to ${NEW_COMMIT}, but these stacks were not:${FAILED_STACKS}."

if [ -n "$STOP" ]; then
  write_status "running" "Installed ${STOP}. Going on to the newest version..." "$NEW_COMMIT"
  echo "==> Going on with the updater of ${STOP}"
  export DOCKETHALL_UPGRADE_CONTINUED_FROM="$STOP"
  exec bash "${INSTALL_DIR}/scripts/upgrade.sh"
fi

write_status "succeeded" "Upgraded to ${NEW_COMMIT}." "$NEW_COMMIT"
STATUS_FINAL=true
echo "==> Upgrade complete at $(date -u)"
