#!/usr/bin/env bash
# Upgrade a Docker Compose demo installation in place (pulls latest git code,
# rebuilds api and multi-stage web images, and restarts containers).
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
STOP=""

if [ -d .git ]; then
  echo "==> Fetching latest changes..."
  # shellcheck source=scripts/release-tag.sh
  . "${ROOT_DIR}/scripts/release-tag.sh"
  fetch_branch_and_release_tags main
  TARGET_REF="refs/remotes/origin/main"
  # Accept only code signed with the pinned release key; set DOCKETHALL_VERIFY_GIT_SIG=false only for unsigned dev branches.
  if [ "${DOCKETHALL_VERIFY_GIT_SIG:-true}" = "true" ]; then
    if ! use_installed_release_key; then
      echo "ERROR: The release signing key ${RELEASE_KEY_FINGERPRINT} could not be loaded from the installed version." >&2
      exit 1
    fi
    if ! TARGET_REF="$(verified_release_ref main HEAD)"; then
      echo "ERROR: origin/main is not signed with the release key, and there is no signed release tag newer than the installed version." >&2
      exit 1
    fi
  fi
  # shellcheck source=scripts/upgrade-path.sh
  . "${ROOT_DIR}/scripts/upgrade-path.sh"
  if ! accepts_upgrade_from "$TARGET_REF" HEAD; then
    if ! use_installed_release_key || ! STOP="$(release_on_the_way "$TARGET_REF" "$(git rev-parse HEAD)")"; then
      echo "ERROR: The newest version cannot update this one directly, and no signed release leads from here to it." >&2
      exit 1
    fi
    TARGET_REF="refs/tags/${STOP}"
    echo "==> The newest version cannot update this one directly; installing ${STOP} first"
  fi
  git merge --ff-only "$TARGET_REF"
fi

echo "==> Rebuilding demo images..."
docker compose -f docker-compose.demo.yml build api web

# As deploy.sh does: ask the new version whether it can use the database, while the old one keeps running.
echo "==> Checking stored records against the new version"
CODE=0
docker compose -f docker-compose.demo.yml run --rm --no-deps -T api python3 -m app.upgrade_check || CODE=$?
case "$CODE" in
  0) ;;
  3)
    echo "ERROR: The new version cannot use this database, for the reasons above. The demo keeps running as it was." >&2
    exit 3
    ;;
  *) echo "WARNING: The stored records could not be checked (exit ${CODE}); continuing." >&2 ;;
esac

echo "==> Restarting demo containers..."
docker compose -f docker-compose.demo.yml up -d api web

echo "==> Demo containers:"
docker compose -f docker-compose.demo.yml ps
if [ -n "$STOP" ]; then
  echo "==> ${STOP} is installed. Once the demo answers again, run this script once more to go on to the newest version."
fi
