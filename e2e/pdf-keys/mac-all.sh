#!/usr/bin/env bash
# usage: e2e/pdf-keys/mac-all.sh <workdir>
# The keys of mac.sh on a file DocketHall did not make and on two of its samples with links, and what they showed.
set -euo pipefail
[ $# -eq 1 ] || { echo "usage: $0 <workdir>" >&2; exit 2; }
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$(cd "$1" && pwd)
if [ "${VOICEOVER_DIRECT:-0}" = "1" ]; then
  inside() { PYTHONDONTWRITEBYTECODE=1 python3 "$@"; }
  mkdir -p "$WORK/mac-keys"
  inside "$HERE/control.py" "$WORK/mac-keys/control-links.pdf"
  "$HERE/mac.sh" "$WORK/mac-keys" "$WORK/mac-keys/control-links.pdf" "$WORK/samples/agenda_packet.pdf" "$WORK/samples/code_book.pdf"
  inside "$HERE/mac_read.py" "$WORK/mac-keys"
  exit 0
fi
docker build -q -t dockethall-pdf-keys:latest "$HERE" >/dev/null
inside() {
  docker run --rm --network none --user "$(id -u):$(id -g)" -v "$HERE:/tool:ro" -v "$WORK:/work" -e PYTHONDONTWRITEBYTECODE=1 \
    dockethall-pdf-keys:latest python3 "$@"
}
mkdir -p "$WORK/mac-keys"
inside /tool/control.py /work/mac-keys/control-links.pdf
"$HERE/mac.sh" "$WORK/mac-keys" "$WORK/mac-keys/control-links.pdf" "$WORK/samples/agenda_packet.pdf" "$WORK/samples/code_book.pdf"
inside /tool/mac_read.py /work/mac-keys
