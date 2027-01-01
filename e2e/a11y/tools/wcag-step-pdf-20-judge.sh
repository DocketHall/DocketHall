#!/usr/bin/env bash
# does: Has fresh AI judges read the PDF samples that changed since they were last judged
# needs: docker claude
# time: 3 minutes for up to 14 samples
source e2e/a11y/tools/wcag-lib.sh
make() {
  local again=() option count
  while read -r option; do again+=("$option"); done < <(which_ones)
  in_docker pdf_changed.py pick /work/samples --way judge --out /work/to-judge "${again[@]}" || return 1
  [ -z "$WCAG_DRY_RUN" ] || return 0
  count="$(find "$WCAG_WORK/to-judge" -name '*.pdf' 2>/dev/null | wc -l | tr -d ' ')"
  [ "$count" -gt 0 ] || return 0
  # Each judge gets up to 14 samples, and the whole exam.
  in_docker pdf_judge.py bundle /work/to-judge "/work/$(basename "$1")" --batches "$(((count + 13) / 14))" || return 1
  rm -rf "$WCAG_WORK/to-judge"
}
score() { in_docker pdf_changed.py score /work/samples --way judge --out "/work/$(basename "$1")" --judge "$2" --date "$(date +%F)"; }
run rm -rf "$WCAG_WORK/to-judge"
judge_round "$WCAG_WORK/pdf-bundle" make score
in_docker pdf_changed.py refused /work/samples --way judge
