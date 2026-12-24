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

# Says whether servers can still get recent changes: is main too far ahead of the
# newest release tag signed with the release key?
#
#   scripts/release-lag.sh      (in a full clone with tags; changes nothing)
#
# Prints behind=true|false and message=... on one line each, for the release-lag workflow.
set -euo pipefail

cd "$(dirname "$0")/.."
MAX_DAYS="${RELEASE_LAG_MAX_DAYS:-14}"
MAX_COMMITS="${RELEASE_LAG_MAX_COMMITS:-500}"
MAIN=refs/remotes/origin/main

report() {  # behind message
  printf 'behind=%s\nmessage=%s\n' "$1" "$2"
  exit 0
}

# shellcheck source=scripts/release-tag.sh
. scripts/release-tag.sh
if ! use_installed_release_key; then
  echo "ERROR: The release signing key ${RELEASE_KEY_FINGERPRINT} could not be loaded." >&2
  exit 1
fi
git rev-parse --verify --quiet "${MAIN}^{commit}" >/dev/null || { echo "ERROR: origin/main has not been fetched." >&2; exit 1; }

if release_signature_ok commit "$MAIN"; then
  report false "The tip of main is signed with the release key, so servers can install it."
fi
if ! TAG="$(newest_signed_release_tag)"; then
  report true "No vX.Y.Z tag is signed with release key ${RELEASE_KEY_FINGERPRINT}, so servers that check signatures cannot install or upgrade."
fi

# Only the first parent: that is when a change reached main, however old its own commits are.
DATES="$(git log --first-parent --format=%ct "refs/tags/${TAG}..${MAIN}" | sort -n)"
if [ -z "$DATES" ]; then report false "${TAG} contains everything on main."; fi
COMMITS="$(wc -l <<<"$DATES" | tr -d ' ')"
DAYS=$(( ($(date +%s) - $(head -n 1 <<<"$DATES")) / 86400 ))
SUMMARY="main is ${COMMITS} commits ahead of ${TAG}, the newest signed release, and the oldest of them has waited ${DAYS} days"
if [ "$DAYS" -gt "$MAX_DAYS" ] || [ "$COMMITS" -gt "$MAX_COMMITS" ]; then
  report true "${SUMMARY} (limits: ${MAX_COMMITS} commits, ${MAX_DAYS} days). Servers that check signatures do not have these changes."
fi
report false "${SUMMARY}."
