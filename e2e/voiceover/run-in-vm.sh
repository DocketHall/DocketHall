#!/usr/bin/env bash
# Run the VoiceOver tests in a macOS virtual machine, so that this Mac keeps its voice, focus and settings.
#
#   e2e/voiceover/run-in-vm.sh [playwright arguments]
#
# Tests of DocketHall need a throwaway copy of it on this Mac: they send real requests. Give its port:
#   VOICEOVER_APP_PORT=8123 e2e/voiceover/run-in-vm.sh specs/10
#
# With no arguments it runs every test and saves results.json, which the accessibility report reads. Commit that file.
# VOICEOVER_COMMIT names the commit the copy was built from, when that is not this folder's.
#
# Set VOICEOVER_DIRECT=1 on a throwaway macOS runner (such as GitHub Actions macos-*) where SIP is off, to run
# VoiceOver and Playwright directly without a Tart virtual machine.
#
# Needs an Apple silicon Mac and Tart (https://tart.run), once set up with
#   tart clone ghcr.io/cirruslabs/macos-tahoe-base:latest voiceover     # a 27 GB download
# That image has System Integrity Protection off, which the silent voice needs. Turn it off nowhere else.
set -euo pipefail

TART="${TART:-tart}"
VM="${VOICEOVER_VM:-voiceover}"
DIRECT="${VOICEOVER_DIRECT:-0}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
E2E_ROOT="$(cd "$HERE/.." && pwd)"
in_vm() { "$TART" exec "$VM" /bin/zsh -lc "$1"; }

if [ "$DIRECT" = "1" ]; then
  if csrutil status 2>/dev/null | grep -qi "enabled"; then
    echo "System Integrity Protection is enabled. The silent VoiceOver voice requires SIP disabled on a throwaway runner." >&2
    exit 1
  fi
else
  if ! "$TART" list --quiet --source local | grep -qx "$VM"; then
    echo "There is no virtual machine named $VM. The top of this script says how to make it." >&2
    exit 1
  fi
  if ! "$TART" exec "$VM" true 2>/dev/null; then
    "$TART" set "$VM" --cpu 4 --memory 4096
    nohup "$TART" run "$VM" --no-graphics --no-audio > "${TMPDIR:-/tmp}/voiceover-vm.log" 2>&1 &
    for _ in $(seq 1 90); do "$TART" exec "$VM" true 2>/dev/null && break; sleep 2; done
  fi
fi

port="${VOICEOVER_APP_PORT:-}"
commit="${VOICEOVER_COMMIT:-}"
if [ -z "$commit" ]; then
  commit="$(git -C "$HERE" rev-parse --short=8 HEAD)"
  # Only what is tested counts: the app and these tests, not their last results.
  [ -z "$(git -C "$HERE/../.." status --porcelain -- api web e2e/voiceover ':!web/node_modules' ':!e2e/voiceover/results.json')" ] || commit="$commit plus uncommitted changes"
fi
app_built() { [ -z "$port" ] || curl -fsSI "http://localhost:$port/" | tr -d '\r' | sed -n 's/^[Ll]ast-[Mm]odified: //p'; }
built="$(app_built)"
if [ -n "$built" ] && [ -z "${VOICEOVER_COMMIT:-}" ] \
  && [ "$(date -j -u -f '%a, %d %b %Y %T GMT' "$built" +%s)" -lt "$(git -C "$HERE" log -1 --format=%ct)" ]; then
  echo "The app on port $port was built before this folder's last commit. Rebuild it, or name its commit in VOICEOVER_COMMIT." >&2
  exit 1
fi

setup_direct_tcc() {
  local db="$HOME/Library/Application Support/com.apple.TCC/TCC.db"
  local client
  for client in /bin/zsh /bin/bash /bin/sh; do
    [ -e "$client" ] || continue
    sqlite3 "$db" <<SQL || true
CREATE TEMP TABLE IF NOT EXISTS allowed AS SELECT * FROM access WHERE service = 'kTCCServiceAppleEvents' AND client = '/usr/sbin/sshd' LIMIT 1;
DELETE FROM allowed;
INSERT INTO allowed SELECT * FROM access WHERE service = 'kTCCServiceAppleEvents' AND client = '/usr/sbin/sshd' LIMIT 1;
UPDATE allowed SET client = '$client', csreq = NULL;
INSERT OR REPLACE INTO access SELECT * FROM allowed;
SQL
  done
  killall tccd 2>/dev/null || true
}

if [ "$DIRECT" = "1" ]; then
  # Sync shared ES modules so relative imports match the VM layout cleanly.
  mkdir -p "$E2E_ROOT/a11y" "$E2E_ROOT/fixtures"
  [ -e "$E2E_ROOT/a11y/package.json" ] || printf '{"type":"module"}\n' > "$E2E_ROOT/a11y/package.json"
  [ -e "$E2E_ROOT/fixtures/package.json" ] || printf '{"type":"module"}\n' > "$E2E_ROOT/fixtures/package.json"
  command -v node >/dev/null || brew install node
  (cd "$HERE" && npm ci --ignore-scripts --no-audit --no-fund && npx playwright install webkit)
  if [ ! -e "$HOME/.voiceover-ready" ]; then
    printf a | sudo tee /private/var/db/Accessibility/.VoiceOverAppleScriptEnabled >/dev/null
    (cd "$HERE" && npx --no-install guidepup setup)
    setup_direct_tcc
    (cd "$HERE" && npx --no-install guidepup install voiceover && CI=true ./install-voice.sh)
    touch "$HOME/.voiceover-ready"
  fi
  status=0
  (cd "$HERE" && CI=true DEBUG="${DEBUG:-}" VOICEOVER_APP_URL="${port:+http://localhost:$port}" VOICEOVER_COMMIT="$commit" VOICEOVER_APP_BUILT="$built" npx playwright test "$@") || status=$?
  if [ "$(app_built)" != "$built" ]; then
    echo "The app was rebuilt during the run, so these results are not saved. Run it again." >&2
    exit 1
  fi
  results="$HERE/results.json"
  if [ $# -gt 0 ] || [ -z "$port" ]; then
    mkdir -p "$HERE/test-results"
    if [ -f "$HERE/results.json" ]; then
      mv "$HERE/results.json" "$HERE/test-results/results.json"
      results="$HERE/test-results/results.json"
    fi
  fi
  [ -f "$results" ] || { echo "There are no results to save." >&2; exit 1; }
  echo "Saved $results"
  exit "$status"
fi

# Sync VoiceOver tests and the two shared ES modules they import (with module markers for Node inside the VM).
tar -c -C "$HERE" --exclude results.json --exclude node_modules --exclude playwright-report --exclude test-results . \
  | "$TART" exec -i "$VM" /bin/zsh -lc 'mkdir -p ~/voiceover && rm -rf ~/voiceover/specs ~/voiceover/results.json && tar -x -C ~/voiceover'
"$TART" exec -i "$VM" /bin/zsh -lc 'mkdir -p ~/a11y ~/fixtures && printf "{\"type\":\"module\"}\n" > ~/a11y/package.json && printf "{\"type\":\"module\"}\n" > ~/fixtures/package.json && cat > ~/a11y/states.js' < "$E2E_ROOT/a11y/states.js"
"$TART" exec -i "$VM" /bin/zsh -lc 'cat > ~/fixtures/days.js' < "$E2E_ROOT/fixtures/days.js"
in_vm 'command -v node >/dev/null || brew install node'
in_vm 'cd ~/voiceover && npm ci --ignore-scripts --no-audit --no-fund && npx playwright install webkit'
# Not "setup --ci": that also turns on Do Not Disturb by clicking through menus, which fails in this image.
# The file lets scripts control VoiceOver. Only root may write it here, so setup cannot.
in_vm 'cd ~/voiceover && [ -e ~/.voiceover-ready ] || { printf a | sudo tee /private/var/db/Accessibility/.VoiceOverAppleScriptEnabled >/dev/null && npx --no-install guidepup setup && ./allow-vm-agent.sh && npx --no-install guidepup install voiceover && CI=true ./install-voice.sh && touch ~/.voiceover-ready; }'

if [ -n "$port" ]; then
  # The virtual machine reaches the app as its own localhost, by way of this Mac.
  mac="$(in_vm "route -n get default | awk '/gateway/ {print \$2}'")"
  node "$HERE/forward.mjs" "$mac" "$port" 127.0.0.1 "$port" & here=$!
  "$TART" exec "$VM" /bin/zsh -lc "exec node ~/voiceover/forward.mjs 127.0.0.1 $port $mac $port" & there=$!
  trap 'kill $here $there 2>/dev/null; in_vm "pkill -f forward.mjs" || true' EXIT
fi
status=0
in_vm "cd ~/voiceover && CI=true DEBUG=${DEBUG:-} VOICEOVER_APP_URL=${port:+http://localhost:$port} VOICEOVER_COMMIT='$commit' VOICEOVER_APP_BUILT='$built' npx playwright test ${*:-}" || status=$?

if [ "$(app_built)" != "$built" ]; then
  echo "The app was rebuilt during the run, so these results are not saved. Run it again." >&2
  exit 1
fi
# Failed tests are results too. A part of the tests is not, so it goes where git does not look.
results="$HERE/results.json"
if [ $# -gt 0 ] || [ -z "$port" ]; then
  mkdir -p "$HERE/test-results"
  results="$HERE/test-results/results.json"
fi
if "$TART" exec "$VM" /bin/zsh -c 'cat ~/voiceover/results.json' > "$results.new"; then
  mv "$results.new" "$results"
  echo "Saved $results"
else
  rm -f "$results.new"
  echo "There are no results to save." >&2
  exit 1
fi
exit $status
