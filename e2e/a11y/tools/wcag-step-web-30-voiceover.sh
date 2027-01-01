#!/usr/bin/env bash
# does: Uses the web pages with VoiceOver in the virtual machine, on a new throwaway copy
# needs: docker node vm
# time: 35 minutes
source e2e/a11y/tools/wcag-lib.sh
gate="e2e/a11y/tools/wcag_gate.py"
if [ -z "$WCAG_FRESH" ] && "$WCAG_PYTHON" "$gate" current voiceover; then
  say "The last VoiceOver run was with this same app and these same tests, so it still counts."
  exit 0
fi
trap '[ -n "$WCAG_DRY_RUN" ] || remove_copy' EXIT
start_copy
status=0
run env "VOICEOVER_APP_PORT=$WCAG_PORT" "VOICEOVER_COMMIT=$(git rev-parse --short=8 HEAD)" caffeinate -is e2e/voiceover/run-in-vm.sh || status=$?
[ "$status" -eq 0 ] || { echo "A VoiceOver test failed. What it heard is in e2e/voiceover/results.json. Fix the page, commit, and run this again." >&2; exit 1; }
run "$WCAG_PYTHON" "$gate" record voiceover --date "$(date +%F)"
