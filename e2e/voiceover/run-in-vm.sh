#!/usr/bin/env bash
# Run the VoiceOver tests in a macOS virtual machine, so that this Mac keeps its voice, focus and settings.
#
#   e2e/voiceover/run-in-vm.sh [playwright arguments]
#
# Tests of DocketHall need a throwaway copy of it on this Mac: they send real requests. Give its port:
#   VOICEOVER_APP_PORT=8123 e2e/voiceover/run-in-vm.sh specs/10
#
# Needs an Apple silicon Mac and Tart (https://tart.run), once set up with
#   tart clone ghcr.io/cirruslabs/macos-tahoe-base:latest voiceover     # a 27 GB download
# That image has System Integrity Protection off, which the silent voice needs. Turn it off nowhere else.
set -euo pipefail

TART="${TART:-tart}"
VM="${VOICEOVER_VM:-voiceover}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
in_vm() { "$TART" exec "$VM" /bin/zsh -lc "$1"; }

if ! "$TART" list --quiet --source local | grep -qx "$VM"; then
  echo "There is no virtual machine named $VM. The top of this script says how to make it." >&2
  exit 1
fi
if ! "$TART" exec "$VM" true 2>/dev/null; then
  "$TART" set "$VM" --cpu 4 --memory 4096
  nohup "$TART" run "$VM" --no-graphics --no-audio > "${TMPDIR:-/tmp}/voiceover-vm.log" 2>&1 &
  for _ in $(seq 1 90); do "$TART" exec "$VM" true 2>/dev/null && break; sleep 2; done
fi

tar -c -C "$HERE" --exclude node_modules --exclude playwright-report --exclude test-results . \
  | "$TART" exec -i "$VM" /bin/zsh -lc 'mkdir -p ~/voiceover && rm -rf ~/voiceover/specs && tar -x -C ~/voiceover'
in_vm 'command -v node >/dev/null || brew install node'
in_vm 'cd ~/voiceover && npm ci --ignore-scripts --no-audit --no-fund && npx playwright install webkit'
# Not "setup --ci": that also turns on Do Not Disturb by clicking through menus, which fails in this image.
# The file lets scripts control VoiceOver. Only root may write it here, so setup cannot.
in_vm 'cd ~/voiceover && [ -e ~/.voiceover-ready ] || { printf a | sudo tee /private/var/db/Accessibility/.VoiceOverAppleScriptEnabled >/dev/null && npx --no-install guidepup setup && ./allow-vm-agent.sh && npx --no-install guidepup install voiceover && CI=true ./install-voice.sh && touch ~/.voiceover-ready; }'

port="${VOICEOVER_APP_PORT:-}"
if [ -n "$port" ]; then
  # The virtual machine reaches the app as its own localhost, by way of this Mac.
  mac="$(in_vm "route -n get default | awk '/gateway/ {print \$2}'")"
  node "$HERE/forward.mjs" "$mac" "$port" 127.0.0.1 "$port" & here=$!
  "$TART" exec "$VM" /bin/zsh -lc "exec node ~/voiceover/forward.mjs 127.0.0.1 $port $mac $port" & there=$!
  trap 'kill $here $there 2>/dev/null; in_vm "pkill -f forward.mjs" || true' EXIT
fi
in_vm "cd ~/voiceover && CI=true DEBUG=${DEBUG:-} VOICEOVER_APP_URL=${port:+http://localhost:$port} npx playwright test ${*:-}"
