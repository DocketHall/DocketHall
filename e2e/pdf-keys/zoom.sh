#!/usr/bin/env bash
# usage: e2e/pdf-keys/zoom.sh <workdir> <chromium|firefox> <files> <out> <name:page,page...>...
# Can every word of these pages be reached at 200% and 400% zoom, whole and sharp? See zoom.py.
# <files> and <out> are folders inside <workdir>. The first page named is also the one that gets the planted faults.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$(cd "$1" && pwd)
viewer=$2 files=$3 out=$4
shift 4
mkdir -p "$WORK/$out"
"$HERE/../../e2e/a11y/tools/pdf-in-docker.sh" "$WORK" pdf_zoom_pages.py "/work/$files" "/work/$out/pages" "$@"
docker image inspect dockethall-pdf-keys:latest >/dev/null 2>&1 || docker build -q -t dockethall-pdf-keys:latest "$HERE" >/dev/null
docker run --rm --network none --shm-size=1g -v "$HERE:/tool:ro" -v "$WORK:/work" -w /tool -e PYTHONDONTWRITEBYTECODE=1 \
  dockethall-pdf-keys:latest python3 zoom.py "$viewer" "/work/$out/pages" "/work/$out"
