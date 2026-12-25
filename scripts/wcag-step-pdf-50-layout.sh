#!/usr/bin/env bash
# does: Turns every PDF in a phone-sized browser window, and reflows it from its tags, with planted faults
# needs: docker node
# time: 5 minutes (estimate)
source scripts/wcag-lib.sh
run npm --prefix e2e ci --no-audit --no-fund
(cd e2e && run npx playwright install chromium)
run rm -rf "$WCAG_WORK/planted" "$WCAG_WORK/planted-seen" "$WCAG_WORK/seen"
in_docker pdf_layout.py planted /work/planted
run node e2e/a11y/pdf_layout/run.mjs "$WCAG_WORK/planted" "$WCAG_WORK/planted-seen"
run node e2e/a11y/pdf_layout/run.mjs "$WCAG_WORK/samples" "$WCAG_WORK/seen"
in_docker pdf_layout.py check /work --date "$(date +%F)"
