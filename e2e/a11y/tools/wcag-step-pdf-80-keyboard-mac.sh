#!/usr/bin/env bash
# does: Checks what the statement says about Preview and Safari: keys scroll a PDF, and reach none of its links
# needs: docker vm
# time: 10 minutes (estimate)
source e2e/a11y/tools/wcag-lib.sh
[ -n "$WCAG_DRY_RUN" ] || "$TART" exec "$VOICEOVER_VM" true 2>/dev/null || nohup "$TART" run "$VOICEOVER_VM" --no-graphics --no-audio > "$WCAG_WORK/vm.log" 2>&1 &
run rm -rf "$WCAG_WORK/mac-keys"
run e2e/pdf-keys/mac-all.sh "$WCAG_WORK"
