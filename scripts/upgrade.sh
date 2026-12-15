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
  echo "ERROR: Symlink request.json rejected." >&2
  exit 1
fi
rm -f "$REQUEST_FILE"

write_status() {
  local state="$1"
  local msg="$2"
  local commit="${3:-}"
  python3 -c '
import json, os, sys, datetime
data = {
    "state": sys.argv[1],
    "message": sys.argv[2],
    "commit": sys.argv[3],
    "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
}
flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
fd = os.open(sys.argv[4], flags, 0o644)
try:
    os.fchown(fd, 10001, 10001)
except OSError:
    pass
with os.fdopen(fd, "w", encoding="utf-8") as f:
    json.dump(data, f)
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
git fetch --prune --tags
# Verify git commit signatures by default; set CIVICDESK_VERIFY_GIT_SIG=false in $ENV_FILE only for unsigned dev branches.
if [ "${CIVICDESK_VERIFY_GIT_SIG:-true}" = "true" ]; then
  if ! gpg --batch --list-keys --with-colons 2>/dev/null | grep -q '^pub:'; then
    echo "ERROR: CIVICDESK_VERIFY_GIT_SIG=true but no GPG release signing keys are imported in ${GNUPGHOME:-~/.gnupg}." >&2
    exit 1
  fi
  git verify-commit FETCH_HEAD
fi
git merge --ff-only FETCH_HEAD
FULL_COMMIT="$(git rev-parse HEAD 2>/dev/null || echo unknown)"
NEW_COMMIT="$(git rev-parse --short HEAD 2>/dev/null || echo unknown)"
echo "==> Deploying commit ${NEW_COMMIT}"
write_status "running" "Updating containers to ${NEW_COMMIT}..." "$NEW_COMMIT"

CIVICDESK_UPGRADE_COMMIT="$FULL_COMMIT" ./scripts/deploy.sh

write_status "succeeded" "Upgraded to ${NEW_COMMIT}." "$NEW_COMMIT"
echo "==> Upgrade complete at $(date -u)"
