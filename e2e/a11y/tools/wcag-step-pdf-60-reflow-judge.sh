#!/usr/bin/env bash
# does: Has fresh AI judges compare the reflowed page with the PDF, for samples that changed since they were last judged
# needs: docker claude
# time: under a minute for one sample; 3 for all (estimate)
source e2e/a11y/tools/wcag-lib.sh
make() {
  local again=() option
  while read -r option; do again+=("$option"); done < <(which_ones)
  in_docker pdf_changed.py bundle-reflow /work/samples --way reflow_judge --out "/work/$(basename "$1")" "${again[@]}"
}
score() { in_docker pdf_changed.py score /work/samples --way reflow_judge --out "/work/$(basename "$1")" --judge "$2" --date "$(date +%F)"; }
judge_round "$WCAG_WORK/reflow-bundle" make score
in_docker pdf_changed.py refused /work/samples --way reflow_judge
