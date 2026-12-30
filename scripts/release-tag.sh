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

# Sourced by upgrade.sh, upgrade-demo.sh, demo-reset.sh, release-lag.sh and the release workflow.
# Run from the repo root.

# >>> release verification: install-vps.sh carries an identical copy (it runs before any checkout can be trusted)
# The one key that signs DocketHall releases: scripts/release-signing-key.asc.
RELEASE_KEY_FINGERPRINT=F920545F4D322CD95D01A0E766BE10D892319828
# GitHub's web-merge key, which earlier versions installed as the release key.
RETIRED_KEY_FINGERPRINT=968479A1AFF927E37D1A566BB5690EEEBB952194

# True only for a good signature whose primary key is the release key. Any other
# key in the keyring is ignored, so the keyring's contents never decide what is trusted.
release_signature_ok() {  # commit|tag ref
  local status
  status="$(git verify-"$1" --raw "$2" 2>&1)" || return 1
  printf '%s\n' "$status" | awk -v key="$RELEASE_KEY_FINGERPRINT" '
    $1 == "[GNUPG:]" && $2 == "VALIDSIG" { total++; if ($NF == key) good++ }
    END { exit !(total == 1 && good == 1) }'
}

# A signed tag object must name this same tag; a ref can point anywhere.
release_tag_ok() {  # tag
  [ "$(git for-each-ref --format='%(tag)' "refs/tags/$1")" = "$1" ] && release_signature_ok tag "refs/tags/$1"
}

# Print the newest signed vX.Y.Z tag. With an installed commit, only a tag that
# contains it counts, so an upgrade can never move backwards. Returns 1 if none.
newest_signed_release_tag() {  # [installed-commit]
  local tag
  while read -r tag; do
    [[ "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || continue
    release_tag_ok "$tag" || continue
    [ -z "${1:-}" ] || git merge-base --is-ancestor "$1" "refs/tags/${tag}^{commit}" || continue
    printf '%s\n' "$tag"
    return 0
  done < <(git tag --list 'v*' --sort=-v:refname)
  return 1
}

# Print the ref to run: the branch tip if the release key signed it, otherwise the
# newest signed release tag. Returns 1 if neither exists.
verified_release_ref() {  # branch [installed-commit]
  local tag
  if release_signature_ok commit "refs/remotes/origin/$1"; then
    printf '%s\n' "refs/remotes/origin/$1"
    return 0
  fi
  echo "==> origin/$1 is not signed with the release key; looking for a signed release tag" >&2
  tag="$(newest_signed_release_tag "${2:-}")" || return 1
  echo "==> Using signed release ${tag}" >&2
  printf '%s\n' "refs/tags/${tag}"
}

# Fetch the branch, the release tags and enough history to compare them.
fetch_branch_and_release_tags() {  # branch
  local depth=()
  if [ "$(git rev-parse --is-shallow-repository 2>/dev/null || echo false)" = "true" ]; then
    depth=(--unshallow)
  fi
  git fetch --prune ${depth[@]+"${depth[@]}"} origin \
    "+refs/heads/$1:refs/remotes/origin/$1" "+refs/tags/v*:refs/tags/v*"
}

# Select the server's release keyring, drop the retired key from it and import the
# release key read from stdin. Returns 1 if the release key is not available after that.
use_release_keyring() {
  local dir="${RELEASE_GNUPGHOME:-/etc/dockethall/gnupg}"
  if [ -d "$dir" ]; then
    export GNUPGHOME="$dir"
    if gpg --batch --list-keys "$RETIRED_KEY_FINGERPRINT" >/dev/null 2>&1; then
      gpg --batch --yes --delete-keys "$RETIRED_KEY_FINGERPRINT" >&2 \
        && echo "==> Removed the retired signing key ${RETIRED_KEY_FINGERPRINT}" >&2 \
        || echo "WARNING: could not remove the retired signing key ${RETIRED_KEY_FINGERPRINT}; it is no longer trusted" >&2
    fi
  fi
  gpg --batch --quiet --import >&2 || true
  gpg --batch --list-keys "$RELEASE_KEY_FINGERPRINT" >/dev/null 2>&1
}
# <<< release verification

# The key comes from the commit that is already installed and was verified when it
# was installed, never from the working tree or from what was just fetched.
use_installed_release_key() {
  use_release_keyring < <(git show HEAD:scripts/release-signing-key.asc)
}
