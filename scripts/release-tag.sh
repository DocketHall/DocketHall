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

# Sourced by upgrade.sh, upgrade-demo.sh and demo-reset.sh. Run from the repo root.

# Fetch the branch, the release tags and enough history to compare them.
fetch_branch_and_release_tags() {  # branch
  local depth=()
  if [ "$(git rev-parse --is-shallow-repository 2>/dev/null || echo false)" = "true" ]; then
    depth=(--unshallow)
  fi
  git fetch --prune ${depth[@]+"${depth[@]}"} origin \
    "+refs/heads/$1:refs/remotes/origin/$1" "+refs/tags/v*:refs/tags/v*"
}

# Print the newest vX.Y.Z tag that carries a valid signature and contains the
# installed commit, so an upgrade can never move backwards. Returns 1 if none.
newest_signed_release_tag() {
  local tag
  while read -r tag; do
    [[ "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || continue
    # The signed tag object must name this same tag; a ref can point anywhere.
    [ "$(git for-each-ref --format='%(tag)' "refs/tags/${tag}")" = "$tag" ] || continue
    git verify-tag "$tag" >/dev/null 2>&1 || continue
    git merge-base --is-ancestor HEAD "${tag}^{commit}" || continue
    printf '%s\n' "$tag"
    return 0
  done < <(git tag --list 'v*' --sort=-v:refname)
  return 1
}
