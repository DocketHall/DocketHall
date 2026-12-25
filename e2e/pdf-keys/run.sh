#!/usr/bin/env bash
# usage: e2e/pdf-keys/run.sh <workdir> <chromium|firefox> <samples> <out> [name...]
# <samples> and <out> are folders inside <workdir>. Docker on a Mac cannot see files under /tmp.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$(cd "$1" && pwd)
viewer=$2 samples=$3 out=$4
shift 4
docker image inspect dockethall-pdf-keys:latest >/dev/null 2>&1 || docker build -q -t dockethall-pdf-keys:latest "$HERE" >/dev/null
# No network: the viewer reaches only the server inside the container, and fetches nothing of its own
docker run --rm --network none --shm-size=1g -v "$HERE:/tool:ro" -v "$WORK:/work" -w /tool -e PYTHONDONTWRITEBYTECODE=1 \
  dockethall-pdf-keys:latest python3 drive.py "$viewer" "/work/$samples" "/work/$out" "$@"
