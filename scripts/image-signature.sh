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

# Sourced by deploy.sh and install-vps.sh: checks that a published image was signed by
# this project's release workflow before it is deployed.

OFFICIAL_IMAGE_REGISTRY="ghcr.io/dockethall/"
# Only the release workflow, running for main or for a version tag.
RELEASE_IDENTITY_REGEXP='^https://github\.com/DocketHall/DocketHall/\.github/workflows/release\.yml@refs/(heads/main|tags/v[^/]+)$'

# Pinned verifier. Update the version and both checksums together, from the release's
# cosign_checksums.txt, and keep cosign-release in .github/workflows/release.yml the same.
COSIGN_VERSION=2.6.6
COSIGN_SHA256_AMD64=5fa3aa8eb78b8bdb29f129ee080a7581b411fa2240e270174f8b0ce18ef78905
COSIGN_SHA256_ARM64=542d347f063b024a68bdf6f84927f5093b9684c843021a04b0ecdf2fef9e39d7
COSIGN_DIR="${DOCKETHALL_COSIGN_DIR:-/usr/local/lib/dockethall}"
COSIGN=""

# On unless switched off when images come from the official registry; elsewhere only on request.
image_verification_enabled() {
  case "${DOCKETHALL_VERIFY_IMAGE_SIG:-}" in
    false) return 1 ;;
    "") [ "${DOCKETHALL_REGISTRY:-}" = "$OFFICIAL_IMAGE_REGISTRY" ] ;;
    *) return 0 ;;
  esac
}

# Set COSIGN to a cosign already on the PATH, or to the pinned one, installing it if needed.
ensure_cosign() {
  local arch sum target tmp
  if COSIGN="$(command -v cosign)"; then return 0; fi
  case "$(uname -s)/$(uname -m)" in
    Linux/x86_64) arch=amd64 sum="$COSIGN_SHA256_AMD64" ;;
    Linux/aarch64|Linux/arm64) arch=arm64 sum="$COSIGN_SHA256_ARM64" ;;
    *)
      echo "ERROR: cosign is needed to check image signatures and cannot be installed automatically here. Install it (https://docs.sigstore.dev/cosign/system_config/installation/) and try again." >&2
      return 1
      ;;
  esac
  target="${COSIGN_DIR}/cosign-${COSIGN_VERSION}"
  if ! echo "${sum}  ${target}" | sha256sum -c - >/dev/null 2>&1; then
    echo "==> Installing cosign ${COSIGN_VERSION} to check image signatures"
    mkdir -p "$COSIGN_DIR" && tmp="$(mktemp "${COSIGN_DIR}/.cosign.XXXXXX")" || return 1
    if ! curl --proto '=https' --tlsv1.2 -fsSL --retry 3 -o "$tmp" \
        "https://github.com/sigstore/cosign/releases/download/v${COSIGN_VERSION}/cosign-linux-${arch}" \
      || ! echo "${sum}  ${tmp}" | sha256sum -c - >/dev/null; then
      rm -f "$tmp"
      echo "ERROR: cosign ${COSIGN_VERSION} could not be downloaded, or did not match its pinned checksum." >&2
      return 1
    fi
    chmod 755 "$tmp" && mv -f "$tmp" "$target" || return 1
  fi
  COSIGN="$target"
}

# Check the signature on one exact image. The tag is used only to know which version it must be.
verify_image() {  # repository@sha256:... tag
  local args=() commit
  if [ -n "${DOCKETHALL_COSIGN_KEY:-}" ]; then
    args=(--key "$DOCKETHALL_COSIGN_KEY")
  else
    args=(
      --certificate-oidc-issuer "${DOCKETHALL_COSIGN_OIDC_ISSUER:-https://token.actions.githubusercontent.com}"
      --certificate-identity-regexp "${DOCKETHALL_COSIGN_IDENTITY_REGEXP:-$RELEASE_IDENTITY_REGEXP}"
    )
    # A genuine image of another version must not pass for this one.
    if [ -z "${DOCKETHALL_COSIGN_OIDC_ISSUER:-}${DOCKETHALL_COSIGN_IDENTITY_REGEXP:-}" ]; then
      if [[ "$2" =~ ^sha-([0-9a-f]{40})$ ]]; then
        args+=(--certificate-github-workflow-sha "${BASH_REMATCH[1]}")
      elif [[ "$2" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
        args+=(--certificate-github-workflow-ref "refs/tags/$2")
        # The checkout knows the tag's commit only if the tag has been fetched.
        if commit="$(git rev-parse --verify --quiet "refs/tags/$2^{commit}")"; then
          args+=(--certificate-github-workflow-sha "$commit")
        else
          echo "WARNING: Tag $2 is not in this checkout, so the image's commit is not checked. Run 'git fetch --tags' first to check it." >&2
        fi
      fi
    fi
  fi
  # The updater runs without HOME; cosign would then write its cache into the checkout.
  if HOME="${HOME:-/root}" "$COSIGN" verify "${args[@]}" "$1" >/dev/null; then
    echo "==> Signature verified: $1"
    return 0
  fi
  cat >&2 <<EOF
ERROR: No valid release signature was found for $1 (tag $2). Nothing was deployed.
       If this version was published in the last few minutes, wait for its release workflow to finish and try again.
       To deploy without this check, set DOCKETHALL_VERIFY_IMAGE_SIG=false (see docs/SELF_HOSTING.md).
EOF
  return 1
}
