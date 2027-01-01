#!/usr/bin/env bash
# usage: e2e/pdf-keys/all.sh <workdir>
# The whole keyboard test, from the samples in <workdir>/samples to e2e/a11y/pdf_keyboard_answers.json.
# Needs Docker, and the API's test image (see e2e/a11y/PDF_TESTING.md). Preview and Safari are tried apart,
# with mac.sh. To try some samples only, use run.sh.
set -euo pipefail
[ $# -eq 1 ] || { echo "usage: $0 <workdir>" >&2; exit 2; }
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
WORK=$(cd "$1" && pwd)
docker build -q -t dockethall-pdf-keys:latest "$HERE" >/dev/null
run="keys-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$WORK/$run/planted-files"
docker run --rm --user "$(id -u):$(id -g)" -v "$HERE:/tool:ro" -v "$WORK:/work" -w /tool -e PYTHONDONTWRITEBYTECODE=1 \
  dockethall-pdf-keys:latest python3 planted.py /work/samples/code_book.pdf "/work/$run/planted-files"
# Two containers at a time: with more, a busy machine loses key presses
for set in planted samples; do
  pids=()
  for viewer in chromium firefox; do
    if [ "$set" = planted ]; then from="$run/planted-files" to="$run/$viewer-planted"; else from=samples to="$run/$viewer"; fi
    "$HERE/run.sh" "$WORK" "$viewer" "$from" "$to" > "$WORK/$run/$(basename "$to").log" 2>&1 & pids+=($!)
  done
  for pid in "${pids[@]}"; do wait "$pid" || { echo "A run failed. See the logs in $WORK/$run." >&2; exit 1; }; done
done
echo "Runs are in $WORK/$run"
"$ROOT/e2e/a11y/tools/pdf-in-docker.sh" "$WORK" pdf_keys_save.py /work/samples "/work/$run" --date "$(date +%F)"
