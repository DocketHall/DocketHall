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
# Regenerate the hash-locked Python requirements used by the image and CI:
#   api/requirements.in      ->  api/requirements.txt
#   api/requirements-dev.in  ->  api/requirements-dev.txt
#
#   ./scripts/lock-requirements.sh                          # after editing a .in file
#   ./scripts/lock-requirements.sh --upgrade                # move everything to the newest allowed versions
#   ./scripts/lock-requirements.sh --upgrade-package fastapi
#
# pip-compile runs in the image's own Python. uv then resolves the result again for
# each platform the image is built for, from wheels only, so a lock that would not
# install on one of them is never written. Versions already locked are kept unless
# an --upgrade option says otherwise.
set -euo pipefail

cd "$(dirname "$0")/.."
BASE_IMAGE="$(awk '$1 == "FROM" && $2 ~ /^python:/ {print $2; exit}' api/Dockerfile)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

echo "==> Resolving in ${BASE_IMAGE%%@*}" >&2
# The files travel over stdin/stdout, so no directory has to be shared with Docker.
# shellcheck disable=SC2016  # expanded inside the container
tar -C api -cf - requirements.in requirements.txt requirements-dev.in requirements-dev.txt \
  | docker run --rm -i "$BASE_IMAGE" bash -c '
      set -euo pipefail
      mkdir /lock && cd /lock && tar -xf -
      {
        pip install --quiet --disable-pip-version-check --root-user-action=ignore pip-tools==7.7.0 uv==0.14.0
        pip-compile --quiet --generate-hashes --strip-extras "$@" --output-file=requirements.txt requirements.in
        pip-compile --quiet --generate-hashes --strip-extras "$@" --allow-unsafe --constraint=requirements.txt \
          --output-file=requirements-dev.txt requirements-dev.in
        pins() { sed -nE "s/^([A-Za-z0-9._-]+==[^ ]+).*/\1/p" "$1" | tr "A-Z_" "a-z-" | sort; }
        for arch in x86_64 aarch64; do
          for name in requirements requirements-dev; do
            echo "==> Checking ${name}.txt for linux/${arch}"
            uv pip compile --quiet --no-header --no-annotate --strip-extras --only-binary :all: \
              --python-platform "${arch}-unknown-linux-gnu" --constraint "${name}.txt" "${name}.in" -o "/tmp/${name}"
            diff <(pins "${name}.txt") <(pins "/tmp/${name}")
          done
        done
      } >&2
      tar -cf - requirements.txt requirements-dev.txt
    ' lock "$@" \
  | tar -C "$WORK" -xf -
cp "${WORK}/requirements.txt" "${WORK}/requirements-dev.txt" api/
echo "==> Updated api/requirements.txt and api/requirements-dev.txt"
