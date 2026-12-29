#!/usr/bin/env bash
# Hear PDFs with VoiceOver in the virtual machine that run-in-vm.sh sets up.
#   e2e/voiceover/run-pdf-in-vm.sh <app> <parts> <outdir> <file.pdf>...
#   e2e/voiceover/run-pdf-in-vm.sh Preview read+title+lists+tables notes samples/memo.pdf
# <app> is a name, or the path of an .app inside the machine. <parts> are joined with "+": read, title, lists,
# jumps, tables, chrometables, or do:<keys> (see pdf/listen.mjs). Each file's notes are copied out as it ends.
# VOICEOVER_VM names the machine (default "voiceover"), and TART the tart program.
# Set VOICEOVER_DIRECT=1 on a throwaway macOS runner to run VoiceOver directly without a Tart VM.
# Run it only when nothing else is using that machine: it takes over its VoiceOver.
set -euo pipefail

TART="${TART:-tart}"
VM="${VOICEOVER_VM:-voiceover}"
DIRECT="${VOICEOVER_DIRECT:-0}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
app="$1" steps="$2" out="$3"
shift 3

mkdir -p "$out"
if [ "$DIRECT" = "1" ]; then
  abs_files=()
  for file in "$@"; do
    abs_files+=("$(cd "$(dirname "$file")" && pwd)/$(basename "$file")")
  done
  (cd "$HERE" && CI=true node pdf/listen.mjs "$app" "$steps" "$out" "${abs_files[@]}") \
    | while IFS= read -r line; do
        case "$line" in "HEARD "*) echo "$(date +%T) $line" ;; "VoiceOver did not"*) echo "$line" ;; esac
      done
  exit 0
fi

if pgrep -f "tart exec (-i )?$VM " >/dev/null; then
  echo "Another run is using the machine $VM. Wait for it to end." >&2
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
pull() { "$TART" exec "$VM" /bin/zsh -c "cd '$work/notes' && tar -c ." | tar -x -C "$out"; }
"$TART" exec "$VM" /bin/zsh -lc "cd ~/voiceover && CI=true node pdf/listen.mjs '$app' '$steps' '$work/notes' ${names[*]}" \
  | while IFS= read -r line; do
      case "$line" in "HEARD "*) echo "$(date +%T) $line"; pull ;; "VoiceOver did not"*) echo "$line" ;; esac
    done
pull
