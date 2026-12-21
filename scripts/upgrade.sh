#!/usr/bin/env bash
# Host-side updater invoked by civicdesk-upgrade.service when the Admin UI
# writes /var/lib/civicdesk-upgrade/request.json.
set -euo pipefail

UPGRADE_DIR="${UPGRADE_DIR:-/var/lib/civicdesk-upgrade}"
INSTALL_DIR="${INSTALL_DIR:-/opt/civicdesk}"
ENV_FILE="${ENV_FILE:-/etc/civicdesk/upgrade.env}"
STATUS_FILE="${UPGRADE_DIR}/status.json"
LOG_DIR="${LOG_DIR:-/var/log/civicdesk}"
LOG_FILE="${LOG_DIR}/upgrade.log"
REQUEST_FILE="${UPGRADE_DIR}/request.json"

mkdir -p "$UPGRADE_DIR"
mkdir -p "$LOG_DIR"
chmod 700 "$LOG_DIR"
if [ -L "$REQUEST_FILE" ]; then
  rm -f "$REQUEST_FILE"
  echo "ERROR: Symlink request.json rejected." >&2
  exit 1
fi
# Open request.json with O_NOFOLLOW if present to guard against TOCTOU symlink replacement
if [ -e "$REQUEST_FILE" ]; then
  python3 -c '
import os, sys
fd = os.open(sys.argv[1], os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
os.close(fd)
' "$REQUEST_FILE"
fi
rm -f "$REQUEST_FILE"

write_status() {
  local state="$1"
  local msg="$2"
  local commit="${3:-}"
  python3 -c '
import datetime, json, os, sys, tempfile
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
    os.chmod(tmp_path, 0o644)
    try:
        os.chown(tmp_path, 10001, 10001)
    except OSError:
        pass
    os.replace(tmp_path, status_path)
except Exception:
    try:
        os.unlink(tmp_path)
    except OSError:
        pass
    raise
' "$state" "$msg" "$commit" "$STATUS_FILE"
}

umask 077
: > "$LOG_FILE"
chmod 600 "$LOG_FILE"
exec >> "$LOG_FILE" 2>&1

trap 'write_status "failed" "Upgrade failed. Check /var/log/civicdesk/upgrade.log for details." "$(git -C "$INSTALL_DIR" rev-parse --short HEAD 2>/dev/null || true)"' ERR

echo "==> Starting CivicDesk upgrade at $(date -u)"
write_status "running" "Pulling latest code from GitHub..."

if [ -f "$ENV_FILE" ]; then
  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +a
fi

cd "$INSTALL_DIR"
if [ -n "$(git status --porcelain)" ]; then
  echo "ERROR: Working tree is dirty; refusing automated upgrade."
  exit 1
fi
if [ -d /etc/civicdesk/gnupg ]; then
  export GNUPGHOME=/etc/civicdesk/gnupg
fi
UPGRADE_BRANCH="${CIVICDESK_UPGRADE_BRANCH:-main}"
if ! [[ "$UPGRADE_BRANCH" =~ ^[A-Za-z0-9._/-]+$ ]]; then
  echo "ERROR: Invalid CIVICDESK_UPGRADE_BRANCH '${UPGRADE_BRANCH}'" >&2
  exit 1
fi
git fetch --prune origin "$UPGRADE_BRANCH"
REMOTE_REF="origin/${UPGRADE_BRANCH}"
# Verify git commit signatures by default; set CIVICDESK_VERIFY_GIT_SIG=false in $ENV_FILE only for unsigned dev branches.
if [ "${CIVICDESK_VERIFY_GIT_SIG:-true}" = "true" ]; then
  if ! gpg --batch --list-keys --with-colons 2>/dev/null | grep -q '^pub:'; then
    echo "ERROR: CIVICDESK_VERIFY_GIT_SIG=true but no GPG release signing keys are imported in ${GNUPGHOME:-~/.gnupg}." >&2
    exit 1
  fi
  git verify-commit "$REMOTE_REF"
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
    if grep -q '^CIVICDESK_TAG=' "$envf"; then
      awk -v tag="$new_tag" '
        /^CIVICDESK_TAG=/ { print "CIVICDESK_TAG=" tag; next }
        { print }
      ' "$envf" > "$tmpf"
    else
      cat "$envf" > "$tmpf"
      printf 'CIVICDESK_TAG=%q\n' "$new_tag" >> "$tmpf"
    fi
    mv -f "$tmpf" "$envf"
  )
}

CIVICDESK_ENV_FILE="$ENV_FILE" CIVICDESK_UPGRADE_COMMIT="$FULL_COMMIT" ./scripts/deploy.sh
if [[ "$FULL_COMMIT" =~ ^[0-9a-fA-F]{40}$ ]]; then
  update_persisted_tag "$ENV_FILE" "sha-${FULL_COMMIT}"
fi

if [ -d /etc/civicdesk/stacks ]; then
  for stack_env in /etc/civicdesk/stacks/*.env; do
    [ -r "$stack_env" ] || continue
    stack_slug="$(basename "$stack_env" .env)"
    if [[ "$stack_slug" =~ ^[a-z0-9][a-z0-9-]{0,31}$ ]]; then
      echo "==> Upgrading secondary stack '${stack_slug}' to ${NEW_COMMIT}"
      (
        STACK_NAME="$stack_slug" \
        CIVICDESK_ENV_FILE="$stack_env" \
        CIVICDESK_UPGRADE_COMMIT="$FULL_COMMIT" \
        ./scripts/deploy.sh
      )
      if [[ "$FULL_COMMIT" =~ ^[0-9a-fA-F]{40}$ ]]; then
        update_persisted_tag "$stack_env" "sha-${FULL_COMMIT}"
      fi
    fi
  done
fi

write_status "succeeded" "Upgraded to ${NEW_COMMIT}." "$NEW_COMMIT"
echo "==> Upgrade complete at $(date -u)"
