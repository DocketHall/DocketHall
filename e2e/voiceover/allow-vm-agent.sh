#!/usr/bin/env bash
# Inside the virtual machine: let Tart's agent, which runs our commands, control VoiceOver and the browser.
# Guidepup's setup allows this for Terminal and sshd only, and nobody is there to answer the prompt.
set -euo pipefail
[ "$(sysctl -n kern.hv_vmm_present)" = 1 ] || { echo "This is only for a virtual machine." >&2; exit 1; }

agent="$(realpath "$(command -v tart-guest-agent)")"
db="$HOME/Library/Application Support/com.apple.TCC/TCC.db"
sqlite3 "$db" <<SQL
CREATE TEMP TABLE allowed AS SELECT * FROM access WHERE service = 'kTCCServiceAppleEvents' AND client = '/usr/sbin/sshd';
UPDATE allowed SET client = '$agent', csreq = NULL;
INSERT OR REPLACE INTO access SELECT * FROM allowed;
SQL
killall tccd 2>/dev/null || true
