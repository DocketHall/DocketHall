#!/usr/bin/env bash
# does: Uses every PDF by keyboard alone in Chromium's viewer and in Firefox, with planted faults
# needs: docker
# time: 90 minutes
source scripts/wcag-lib.sh
run e2e/pdf-keys/all.sh "$WCAG_WORK"
