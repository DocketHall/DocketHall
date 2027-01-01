#!/usr/bin/env bash
# does: Makes a sample of every kind of PDF, and checks each with the scripts and veraPDF
# needs: docker
# time: 2 minutes
source e2e/a11y/tools/wcag-lib.sh
# The image has the libraries of api/requirements*.txt. Docker does nothing when it is up to date.
run docker build -q -t dockethall-api-test:latest --target dev api
if [ -n "$WCAG_DRY_RUN" ]; then
  run e2e/a11y/tools/make-pdf-samples.sh "$WCAG_WORK/samples"
  exit 0
fi
log="$WCAG_WORK/samples.log"
e2e/a11y/tools/make-pdf-samples.sh "$WCAG_WORK/samples" 2>&1 | tee "$log"
made="$(find "$WCAG_WORK/samples" -name '*.pdf' | wc -l | tr -d ' ')"
passed="$(grep -c '^PASS ' "$log" || true)"
if [ "$made" -eq 0 ] || [ "$passed" -ne "$made" ] || ! grep -Eq '^(=+ )?[0-9]+ passed' "$log" || grep -Eq '[0-9]+ (failed|error)' "$log"; then
  echo "$made samples were made, and veraPDF passed $passed. All must pass, and so must the tests above. The output is in $log." >&2
  exit 1
fi
