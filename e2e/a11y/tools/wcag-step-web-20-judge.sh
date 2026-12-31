#!/usr/bin/env bash
# does: Has fresh AI judges read the words and pictures that nobody has judged yet
# needs: node claude
# time: under a minute for a few new items; 10 minutes for all (estimate)
source e2e/a11y/tools/wcag-lib.sh
results="$WCAG_WORK/web-results"
# shellcheck disable=SC2329  # judge_round calls these two
make() { run node e2e/a11y/judging.js bundle "$results" "$1"; }
# shellcheck disable=SC2329
score() { run node e2e/a11y/judging.js score "$1" "$2" "$(date +%F)"; }
status=0
judge_round "$WCAG_WORK/web-bundle" make score || status=$?
# What counts is put into the browser run's results, so that no second run is needed.
# It stops here when a judge said no: VoiceOver would only have to be used again after the page is fixed.
case "$status" in 0|3) run node e2e/a11y/judging.js settle "$results" || exit 1 ;; esac
exit "$status"
