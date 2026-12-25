#!/usr/bin/env bash
# Hear PDFs with VoiceOver in the virtual machine that run-in-vm.sh sets up.
#   e2e/voiceover/run-pdf-in-vm.sh <app> <steps> <outdir> <file.pdf>...
#   e2e/voiceover/run-pdf-in-vm.sh Preview walk notes samples/memo.pdf
#   e2e/voiceover/run-pdf-in-vm.sh Safari pages notes samples/memo.pdf
# <app> is a name, or the path of an .app inside the machine.
# Run it only when nothing else is using the machine: it takes over its VoiceOver.
set -euo pipefail

TART="${TART:-tart}"
VM="${VOICEOVER_VM:-voiceover}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
app="$1" steps="$2" out="$3"
shift 3

if pgrep -f '^(/bin/)?bash [^ ]*(run-in-vm|run-pdf-in-vm|hear)\.sh' | grep -vx "$$" | grep -q .; then
  echo "Another run is using the virtual machine. Wait for it to end." >&2
  exit 1
fi
"$TART" exec "$VM" true  # run-in-vm.sh starts the machine and sets it up

tar -c -C "$HERE" speech.js pdf | "$TART" exec -i "$VM" /bin/zsh -lc 'mkdir -p ~/voiceover && tar -x -C ~/voiceover'
# A new folder in the machine for each run.
work="$("$TART" exec "$VM" /bin/zsh -c 'd=$(mktemp -d ~/pdf-listen.XXXXXX) && mkdir "$d/files" "$d/notes" && print -r -- "$d"')"
names=()
for file in "$@"; do
  name="$(basename "$file")"
  [[ "$name" =~ ^[A-Za-z0-9._-]+$ ]] || { echo "Rename $name: letters, digits, dots and dashes only." >&2; exit 1; }
  "$TART" exec -i "$VM" /bin/zsh -c "cat > '$work/files/$name'" < "$file"
  names+=("$work/files/$name")
done
"$TART" exec "$VM" /bin/zsh -lc "cd ~/voiceover && CI=true node pdf/listen.mjs '$app' '$steps' '$work/notes' ${names[*]}"
mkdir -p "$out"
"$TART" exec "$VM" /bin/zsh -c "cd '$work/notes' && tar -c ." | tar -x -C "$out"
