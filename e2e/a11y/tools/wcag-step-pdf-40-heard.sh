#!/usr/bin/env bash
# does: Has fresh AI judges read what VoiceOver said for those samples
# needs: docker claude
# time: 1 minute for one sample; 5 for all (estimate)
source e2e/a11y/tools/wcag-lib.sh
make() {
  local again=() option
  while read -r option; do again+=("$option"); done < <(which_ones)
  in_docker pdf_changed.py bundle-heard /work/samples --way voiceover --recording /work/recording --out "/work/$(basename "$1")" "${again[@]}"
}
score() {
  in_docker pdf_changed.py score /work/samples --way voiceover --out "/work/$(basename "$1")" --judge "$2" --date "$(date +%F)" \
    --macos "$(cat "$WCAG_WORK/recording/macos.txt" 2>/dev/null || echo "<version>")"
}
judge_round "$WCAG_WORK/heard-bundle" make score
in_docker pdf_changed.py refused /work/samples --way voiceover
# Judged, so the next run records only what changes after this.
[ -n "$WCAG_DRY_RUN" ] || [ ! -d "$WCAG_WORK/recording" ] || put_away "$WCAG_WORK/recording"
