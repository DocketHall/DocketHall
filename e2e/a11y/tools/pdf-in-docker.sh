#!/usr/bin/env bash
# usage: e2e/a11y/tools/pdf-in-docker.sh <workdir> <script.py> [args...]
# Runs a Python script of this folder in the API's test image, which has the PDF libraries. <workdir> is /work inside.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
WORK=$(cd "$1" && pwd)
SCRIPT=$2
shift 2
docker run --rm --user "$(id -u):$(id -g)" -v "$ROOT:/workspace" -v "$WORK:/work" -w /workspace \
  -e PYTHONDONTWRITEBYTECODE=1 -e HOME=/tmp -e "A11Y_COMMIT=$(git -C "$ROOT" rev-parse --short HEAD)" dockethall-api-test:latest python "e2e/a11y/tools/$SCRIPT" "$@"
