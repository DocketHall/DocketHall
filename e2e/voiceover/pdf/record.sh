#!/usr/bin/env bash
# usage: e2e/voiceover/pdf/record.sh <samples> <recording>
# Records what VoiceOver says for every sample: the public kinds in Preview, Safari and Chrome, then the rest in
# Preview. A file that already has its "=== end ===" line is skipped, so running it again goes on where it stopped.
# To record a file again, delete its notes. Takes about five hours. VOICEOVER_VM, TART and BATCH are optional.
set -euo pipefail
[ $# -eq 2 ] || { echo "usage: $0 <samples> <recording>" >&2; exit 2; }
SAMPLES=$(cd "$1" && pwd)
mkdir -p "$2"
OUT=$(cd "$2" && pwd)
HERE="$(cd "$(dirname "$0")/.." && pwd)"
export TART="${TART:-tart}"
VM="${VOICEOVER_VM:-voiceover}"
BATCH="${BATCH:-2}"
# The kinds that residents and applicants receive
PUBLIC="agenda_packet agenda_summary agenda_minutes resolution code_book code_section permit_summary permit_receipt certificate_of_occupancy utility_bill_receipt utility_statement compliance_certificate"
TABLES="agenda_packet code_book certificate_of_occupancy utility_bill_receipt utility_statement compliance_certificate permit_receipt permit_summary"
# Chrome for Testing, which Playwright installed inside the machine
CHROME="${VOICEOVER_CHROME:-$("$TART" exec "$VM" /bin/zsh -c 'ls -d ~/Library/Caches/ms-playwright/chromium-*/chrome-mac-arm64/*.app | tail -1')}"

run() { # app parts folder names...
  local app=$1 parts=$2 dir=$3 files=() name
  shift 3
  for name in "$@"; do
    grep -qx '=== end ===' "$dir/$name.txt" 2>/dev/null || files+=("$SAMPLES/$name.pdf")
  done
  # A few files in each run, so that a run that stops loses little
  local start
  for ((start = 0; start < ${#files[@]}; start += BATCH)); do
    "$HERE/run-pdf-in-vm.sh" "$app" "$parts" "$dir" "${files[@]:start:BATCH}" || echo "A batch failed. Run this script again." >&2
    sleep 25
  done
}

rest=()
for file in "$SAMPLES"/*.pdf; do
  name=$(basename "$file" .pdf)
  [[ " $PUBLIC " == *" $name "* ]] || rest+=("$name")
done
run Preview read+title+lists+tables "$OUT/preview" $PUBLIC
run Safari read+title+lists+jumps+tables "$OUT/safari" $PUBLIC
run "$CHROME" read+title+lists "$OUT/chrome" $PUBLIC
run "$CHROME" chrometables "$OUT/chrome/table-moves" $TABLES  # Chrome needs its own way through tables
run Preview read+title+lists+tables "$OUT/preview" "${rest[@]}"
echo "Recording ended."
