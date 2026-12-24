#!/usr/bin/env bash
# Install the silent voice that hands on what VoiceOver says, and make it VoiceOver's voice.
#
# For throwaway Macs such as GitHub's runners: it changes the user's speech settings, and macOS
# only lets this unsigned voice receive speech where System Integrity Protection is off.
#
# The voice is Bocoup's macos-at-driver-server (MIT). Only its app is used, not its npm dependencies.
set -euo pipefail

VERSION=0.1.2
SHA512=3unWhuH8tCGPcxw3Z+8fmmaFKlP0SUb6vAvXLLiN7KfL16eBE/rtmlkZOOWqmlBiGHIizJhmP7J238lRM5CLXA==
ID=com.bocoup.MacOSATDriverServer.MacOSATDriverServerExtension
VOICE="$ID.MacOSATDriverServerExtension"
LSREGISTER=/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister

if [ "${CI:-}" != "true" ]; then
  echo "This changes the Mac's speech settings. Run it on a CI runner, or set CI=true on a Mac you can throw away." >&2
  exit 1
fi

DIR="${1:-$HOME/silent-voice}"
mkdir -p "$DIR"
curl -fsSL --retry 3 -o "$DIR/voice.tgz" \
  "https://registry.npmjs.org/@bocoup/macos-at-driver-server/-/macos-at-driver-server-$VERSION.tgz"
[ "$(openssl dgst -sha512 -binary "$DIR/voice.tgz" | openssl base64 -A)" = "$SHA512" ] || {
  echo "The downloaded voice does not match its checksum." >&2
  exit 1
}
tar -xzf "$DIR/voice.tgz" -C "$DIR"
APP="$DIR/package/MacOSATDriverServer/Build/Debug/MacOSATDriverServer.app"

"$LSREGISTER" -f -R -trusted "$APP"
for _ in $(seq 1 30); do
  pluginkit -e use -i "$ID" 2>/dev/null || true
  say -v '?' | grep -q MacOSATDriverServerExtensionVoice && break
  sleep 1
done
say -v '?' | grep MacOSATDriverServerExtensionVoice

# VoiceOver reads its voice from here, not from its own settings file.
CHOICE="<dict><key>_type</key><string>Speech.VoiceSelection</string><key>_version</key><integer>0</integer><key>boundLanguage</key><string>en</string><key>voiceId</key><string>$VOICE</string></dict>"
defaults write com.apple.SpeakSelection VoiceOverDefaultVoiceSelections \
  "<array><string>en</string>$CHOICE<string>en-US</string>$CHOICE</array>"
