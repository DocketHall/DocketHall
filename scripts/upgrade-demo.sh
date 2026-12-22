#!/usr/bin/env bash
# Upgrade a Docker Compose demo installation in place (pulls latest git code,
# rebuilds api and multi-stage web images, and restarts containers).
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [ -d .git ]; then
  echo "==> Fetching latest changes..."
  # shellcheck source=scripts/release-tag.sh
  . "${ROOT_DIR}/scripts/release-tag.sh"
  fetch_branch_and_release_tags main
  TARGET_REF="refs/remotes/origin/main"
  # Accept only code signed with the pinned release key; set CIVICDESK_VERIFY_GIT_SIG=false only for unsigned dev branches.
  if [ "${CIVICDESK_VERIFY_GIT_SIG:-true}" = "true" ]; then
    if ! use_installed_release_key; then
      echo "ERROR: The release signing key ${RELEASE_KEY_FINGERPRINT} could not be loaded from the installed version." >&2
      exit 1
    fi
    if ! TARGET_REF="$(verified_release_ref main HEAD)"; then
      echo "ERROR: origin/main is not signed with the release key, and there is no signed release tag newer than the installed version." >&2
      exit 1
    fi
  fi
  git merge --ff-only "$TARGET_REF"
fi

echo "==> Rebuilding and restarting demo containers..."
docker compose -f docker-compose.demo.yml up -d --build api web

echo "==> Demo containers:"
docker compose -f docker-compose.demo.yml ps
