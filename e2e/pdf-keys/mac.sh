#!/usr/bin/env bash
# usage: e2e/pdf-keys/mac.sh <outdir> <file.pdf>...
# Inside the macOS virtual machine (VOICEOVER_VM, default voiceover2), VoiceOver off: Tab, Option-Tab and the
# scrolling keys in Preview and in Safari, with a screenshot after each. mac_read.py reads the screenshots.
# Never run these keys on your own Mac.
# Set VOICEOVER_DIRECT=1 on a throwaway macOS runner to run directly without a Tart VM.
set -euo pipefail
TART="${TART:-tart}"
VM="${VOICEOVER_VM:-voiceover2}"
DIRECT="${VOICEOVER_DIRECT:-0}"
HERE=$(cd "$(dirname "$0")" && pwd)
out=$1
shift
mkdir -p "$out"
if [ "$DIRECT" != "1" ]; then
  "$TART" exec "$VM" true
fi
for file in "$@"; do
  name=$(basename "$file" .pdf)
  [[ "$name" =~ ^[A-Za-z0-9._-]+$ ]] || { echo "Rename $name: letters, digits, dots and dashes only." >&2; exit 1; }
  mkdir -p "$out/$name"
  if [ "$DIRECT" = "1" ]; then
    work="$(mktemp -d /tmp/pdfkeys.XXXXXX)"
    cp "$file" "$work/$name.pdf"
    /bin/zsh "$HERE/mac_keys.sh" "$work" "$name" | tar -x -C "$out/$name"
    rm -rf "$work"
  else
    work=$("$TART" exec "$VM" /bin/zsh -c 'mktemp -d /tmp/pdfkeys.XXXXXX')
    "$TART" exec -i "$VM" /bin/zsh -c "cat > '$work/$name.pdf'" < "$file"
    "$TART" exec -i "$VM" /bin/zsh -c "cat > '$work/keys.sh'" < "$HERE/mac_keys.sh"
    "$TART" exec "$VM" /bin/zsh "$work/keys.sh" "$work" "$name" | tar -x -C "$out/$name"
  fi
  echo "$name done"
done
