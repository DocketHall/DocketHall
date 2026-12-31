#!/usr/bin/env bash
# does: Records what VoiceOver says for the PDF samples that changed since they were last recorded
# needs: docker vm
# time: 15 minutes for one sample in three apps; 3 hours of recording for 30 samples; 5 hours for every sample (estimate)
source e2e/a11y/tools/wcag-lib.sh
again=()
while read -r option; do again+=("$option"); done < <(which_ones)
if [ -n "$WCAG_DRY_RUN" ] && [ -d "$WCAG_WORK/samples" ]; then
  say "samples to record:"
  e2e/a11y/tools/pdf-in-docker.sh "$WCAG_WORK" pdf_changed.py needed /work/samples --way voiceover "${again[@]}" | sed 's/^/      /'
fi
recording="$WCAG_WORK/recording"
run mkdir -p "$recording"
run rm -rf "$WCAG_WORK/to-record"
in_docker pdf_changed.py to-record /work/samples --way voiceover --recording /work/recording --out /work/to-record "${again[@]}"
[ -n "$WCAG_DRY_RUN" ] || [ -d "$WCAG_WORK/to-record" ] || { say "Nothing new to record."; rmdir "$recording/samples" "$recording" 2>/dev/null || true; exit 0; }
if [ -n "$WCAG_DRY_RUN" ]; then
  run caffeinate -is e2e/voiceover/pdf/record.sh "$WCAG_WORK/to-record" "$recording"
else
  "$TART" exec "$VOICEOVER_VM" true 2>/dev/null || nohup "$TART" run "$VOICEOVER_VM" --no-graphics --no-audio > "$WCAG_WORK/vm.log" 2>&1 &
  for try in 1 2 3; do
    status=0
    caffeinate -is e2e/voiceover/pdf/record.sh "$WCAG_WORK/to-record" "$recording" || status=$?
    [ "$status" -ne 0 ] || break
    # Its notes that ended early, or in which Preview did not answer, are of no use. The next try makes them again.
    grep -rl "Preview is not responding" "$recording/preview" 2>/dev/null | while read -r note; do rm -f "$note"; done
    say "try $try did not finish"
  done
  [ "$status" -eq 0 ] || { echo "The recording did not finish. Run this again to go on where it stopped." >&2; exit 1; }
  "$TART" exec "$VOICEOVER_VM" sw_vers -productVersion > "$recording/macos.txt"
fi
run "$WCAG_PYTHON" e2e/a11y/tools/pdf_heard_words.py "$recording" e2e/voiceover/pdf/heard
