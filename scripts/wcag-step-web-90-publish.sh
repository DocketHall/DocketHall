#!/usr/bin/env bash
# does: Writes WCAG_RESULTS.md, the results the site shows and the tables of the accessibility statement
# needs:
# time: seconds
source scripts/wcag-lib.sh
run "$WCAG_PYTHON" scripts/generate_a11y_evidence.py --input "$WCAG_WORK/web-results" --out "$WCAG_WORK/report" --publish
run "$WCAG_PYTHON" scripts/wcag_gate.py record web --date "$(date +%F)"
