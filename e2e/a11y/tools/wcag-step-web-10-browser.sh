#!/usr/bin/env bash
# does: Checks every page in a browser, with the planted faults, on a new throwaway copy
# needs: docker node
# time: 15 to 20 minutes
source e2e/a11y/tools/wcag-lib.sh
trap '[ -n "$WCAG_DRY_RUN" ] || remove_copy' EXIT
results="$WCAG_WORK/web-results"
start_copy
run npm --prefix e2e ci --no-audit --no-fund
run node e2e/a11y/judging.js answers "$WCAG_WORK/answers-to-use.json"
run rm -rf "$results"
cd e2e
run npx playwright install chromium
status=0
# One more try for a page that was slow, as in CI
run env "DOCKETHALL_LIVE_URL=http://localhost:$WCAG_PORT" "A11Y_EVIDENCE_DIR=$results" "A11Y_ANSWERS=$WCAG_WORK/answers-to-use.json" \
  npx playwright test --project wcag --workers 4 --retries 1 --reporter list || status=$?
cd ..
if [ "$status" -ne 0 ]; then
  "$WCAG_PYTHON" e2e/a11y/tools/generate_a11y_evidence.py --input "$results" --out "$WCAG_WORK/report"
  echo "The browser checks found problems. They are listed above and in $WCAG_WORK/report/WCAG_RESULTS.md. Fix them, commit, and run this again." >&2
  exit 1
fi
