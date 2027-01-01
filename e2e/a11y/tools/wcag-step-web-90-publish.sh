#!/usr/bin/env bash
# does: Writes WCAG_RESULTS.md, the results the site shows and the tables of the accessibility statement
# needs:
# time: seconds
source e2e/a11y/tools/wcag-lib.sh
run "$WCAG_PYTHON" e2e/a11y/tools/generate_a11y_evidence.py --input "$WCAG_WORK/web-results" --out "$WCAG_WORK/report" --publish
run "$WCAG_PYTHON" e2e/a11y/tools/wcag_gate.py record web --date "$(date +%F)"
