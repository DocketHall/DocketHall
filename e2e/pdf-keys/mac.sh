#!/usr/bin/env bash
# usage: e2e/pdf-keys/mac.sh <outdir> <file.pdf>...
# Inside the macOS virtual machine (VOICEOVER_VM, default voiceover2), VoiceOver off: Tab, Option-Tab and the
# scrolling keys in Preview and in Safari, with a screenshot after each. mac_read.py reads the screenshots.
# Never run these keys on your own Mac.
set -euo pipefail
TART="${TART:-tart}"
VM="${VOICEOVER_VM:-voiceover2}"
HERE=$(cd "$(dirname "$0")" && pwd)
out=$1
shift
mkdir -p "$out"
"$TART" exec "$VM" true
for file in "$@"; do
  name=$(basename "$file" .pdf)
  [[ "$name" =~ ^[A-Za-z0-9._-]+$ ]] || { echo "Rename $name: letters, digits, dots and dashes only." >&2; exit 1; }
  work=$("$TART" exec "$VM" /bin/zsh -c 'mktemp -d /tmp/pdfkeys.XXXXXX')
  "$TART" exec -i "$VM" /bin/zsh -c "cat > '$work/$name.pdf'" < "$file"
  "$TART" exec -i "$VM" /bin/zsh -c "cat > '$work/keys.sh'" < "$HERE/mac_keys.sh"
  mkdir -p "$out/$name"
  "$TART" exec "$VM" /bin/zsh "$work/keys.sh" "$work" "$name" | tar -x -C "$out/$name"
  echo "$name done"
done
