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
  TARGET_REF="origin/main"
  if [ -d /etc/civicdesk/gnupg ]; then
    export GNUPGHOME=/etc/civicdesk/gnupg
  fi
  # Verify git commit signatures by default; set CIVICDESK_VERIFY_GIT_SIG=false only for unsigned dev branches.
  if [ "${CIVICDESK_VERIFY_GIT_SIG:-true}" = "true" ]; then
    if ! gpg --batch --list-keys --with-colons 2>/dev/null | grep -q '^pub:'; then
      echo "ERROR: CIVICDESK_VERIFY_GIT_SIG=true but no GPG release signing keys are imported in ${GNUPGHOME:-~/.gnupg}." >&2
      exit 1
    fi
    if ! git verify-commit "$TARGET_REF"; then
      if ! RELEASE_TAG="$(newest_signed_release_tag)"; then
        echo "ERROR: ${TARGET_REF} is not signed with a release key, and there is no signed release tag newer than the installed version." >&2
        exit 1
      fi
      TARGET_REF="refs/tags/${RELEASE_TAG}"
      echo "==> Using signed release ${RELEASE_TAG}"
    fi
  fi
  git merge --ff-only "$TARGET_REF"
fi

echo "==> Rebuilding and restarting demo containers..."
docker compose -f docker-compose.demo.yml up -d --build api web

echo "==> Demo containers:"
docker compose -f docker-compose.demo.yml ps
