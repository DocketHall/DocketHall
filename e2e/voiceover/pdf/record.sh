#!/usr/bin/env bash
# usage: e2e/voiceover/pdf/record.sh <samples> <recording>
# Records what VoiceOver says for every sample: the public kinds in Preview, Safari and Chrome, then the rest in
# Preview. A file that already has its "=== end ===" line is skipped, so running it again goes on where it stopped.
# <samples> may hold only some of the samples. To record a file again, delete its notes. Takes about five hours. VOICEOVER_VM, TART and BATCH are optional.
set -euo pipefail
[ $# -eq 2 ] || { echo "usage: $0 <samples> <recording>" >&2; exit 2; }
SAMPLES=$(cd "$1" && pwd)
mkdir -p "$2"
OUT=$(cd "$2" && pwd)
HERE="$(cd "$(dirname "$0")/.." && pwd)"
export TART="${TART:-tart}"
VM="${VOICEOVER_VM:-voiceover}"
BATCH="${BATCH:-2}"
# The recording keeps the very files VoiceOver reads, because the judge must be shown the same ones.
mkdir -p "$OUT/samples"
for file in "$SAMPLES"/*.pdf; do
  name=$(basename "$file" .pdf)
  if [ -e "$OUT/samples/$name.pdf" ] && [ -e "$OUT/preview/$name.txt" ] && ! cmp -s "$file" "$OUT/samples/$name.pdf"; then
    echo "$name.pdf changed since it was recorded. Delete its notes, or start a new recording folder." >&2
    exit 1
  fi
  cp "$file" "$OUT/samples/$name.pdf"
done
SAMPLES="$OUT/samples"
if [ "${VOICEOVER_DIRECT:-0}" = "1" ]; then
  # Chrome for Testing installed locally by Playwright on a throwaway macOS runner
  CHROME="${VOICEOVER_CHROME:-$(ls -d "$HOME"/Library/Caches/ms-playwright/chromium-*/chrome-mac-*/*.app 2>/dev/null | tail -1 || true)}"
else
  for _ in $(seq 90); do "$TART" exec "$VM" true 2>/dev/null && break; sleep 2; done
  # Chrome for Testing, which Playwright installed inside the machine
  CHROME="${VOICEOVER_CHROME:-$("$TART" exec "$VM" /bin/zsh -c 'ls -d ~/Library/Caches/ms-playwright/chromium-*/chrome-mac-arm64/*.app 2>/dev/null | tail -1')}"
fi
# The kinds that residents and applicants receive
PUBLIC="agenda_packet agenda_summary agenda_minutes resolution code_book code_section permit_summary permit_receipt certificate_of_occupancy utility_bill_receipt utility_statement compliance_certificate"
TABLES="agenda_packet code_book certificate_of_occupancy utility_bill_receipt utility_statement compliance_certificate permit_receipt permit_summary"
[ -n "$CHROME" ] || { echo "Chrome for Testing is not available. See e2e/a11y/PDF_TESTING.md, step 4." >&2; exit 1; }

wanted=()
run() { # app parts folder names...
  local app=$1 parts=$2 dir=$3 files=() name
  shift 3
  for name in "$@"; do
    [ -e "$SAMPLES/$name.pdf" ] || continue
    wanted+=("${dir#"$OUT"/}/$name.txt")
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
[ ${#rest[@]} -eq 0 ] || run Preview read+title+lists+tables "$OUT/preview" "${rest[@]}"
unfinished=$(cd "$OUT" && for file in "${wanted[@]}"; do
  grep -qx '=== end ===' "$file" 2>/dev/null || echo "$file"; done)
slow=$(grep -l "Preview is not responding" "$OUT"/preview/*.txt 2>/dev/null || true)
[ -z "$unfinished$slow" ] || { printf 'Delete these notes and run this again:\n%s\n%s\n' "$unfinished" "$slow" >&2; exit 1; }
echo "Recording ended."
