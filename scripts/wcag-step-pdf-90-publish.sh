#!/usr/bin/env bash
# does: Writes PDF_WCAG_RESULTS.md, the results the site shows and the tables of the accessibility statement
# needs: docker
# time: 1 minute
source scripts/wcag-lib.sh
in_docker generate_a11y_evidence.py --pdf-samples /work/samples --out /work/report --publish
run "$WCAG_PYTHON" scripts/wcag_gate.py record pdf --date "$(date +%F)"
