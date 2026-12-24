# shellcheck shell=bash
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

# Sourced after release-tag.sh by upgrade.sh, upgrade-demo.sh and install-vps.sh. Run from the repo root.
# Finds the release to install first when the newest version cannot update the installed one directly.
# See "How old a version can be upgraded" in docs/RELEASE_PROCESS.md.

RELEASES_FILE=scripts/supported-releases.json

# Print the oldest release that this version can update directly, or nothing if it states no limit.
# Returns 1 if its list cannot be read.
oldest_direct_release() {  # ref
  git cat-file -e "$1:${RELEASES_FILE}" 2>/dev/null || return 0
  git show "$1:${RELEASES_FILE}" | python3 -c '
import json, re, sys
oldest = json.load(sys.stdin)["oldest_direct"]
if oldest is not None:
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", oldest):
        sys.exit("oldest_direct is not a release")
    print(oldest)'
}

# Whether this version can update every one of these installed commits directly.
# The tag of the oldest release is only compared with, never installed, so its signature does not matter.
accepts_upgrade_from() {  # ref commit...
  local ref="$1" oldest commit
  shift
  oldest="$(oldest_direct_release "$ref")" || return 1
  [ -n "$oldest" ] || return 0
  for commit in "$@"; do
    git merge-base --is-ancestor "refs/tags/${oldest}^{commit}" "$commit" 2>/dev/null || return 1
  done
}

# Print the newest signed release on the way to this version that can update every one of these commits.
# It contains the checkout, so nothing moves backwards. Returns 1 if there is none that changes anything.
release_on_the_way() {  # target commit...
  local target="$1" tag release commit changes
  shift
  while read -r tag; do
    [[ "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || continue
    release="$(git rev-parse --verify --quiet "refs/tags/${tag}^{commit}")" || continue
    git merge-base --is-ancestor HEAD "$release" || continue
    git merge-base --is-ancestor "$release" "$target" || continue
    changes=false
    for commit in "$@"; do [ "$commit" = "$release" ] || changes=true; done
    [ "$changes" = "true" ] || continue
    accepts_upgrade_from "$release" "$@" || continue
    release_tag_ok "$tag" || continue
    printf '%s\n' "$tag"
    return 0
  done < <(git tag --list 'v*' --sort=-v:refname)
  return 1
}
