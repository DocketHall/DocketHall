# Runs inside the virtual machine, from mac.sh: <folder> <name>. Writes the screenshots to stdout, as a tar.
[[ $(sysctl -n kern.hv_vmm_present) = 1 ]] || { echo "This is only for a virtual machine." >&2; exit 1; }
cd "$1" || exit 1
name=$2
shot() { screencapture -x -t png "$1.png" }
code() { osascript -e "tell application \"System Events\" to key code $1 $2" >/dev/null; sleep 0.7 }
typed() { osascript -e "tell application \"System Events\" to keystroke \"$1\" $2" >/dev/null; sleep 0.7 }
walk() { # <app>
  shot $1-load
  for i in {01..25}; do code 48 ""; shot $1-tab-$i; done
  for i in {01..10}; do code 48 "using option down"; shot $1-opt-$i; done
}
scroll() { # <app>: Page Down, then End and Home
  shot $1-scroll-00
  for i in {01..04}; do code 121 ""; sleep 0.5; shot $1-scroll-$i; done
  code 119 ""; sleep 1; shot $1-end
  code 115 ""; sleep 1; shot $1-home
}
osascript -e 'if application "VoiceOver" is running then tell application "VoiceOver" to quit' >/dev/null 2>&1
pkill -x Preview; pkill -x Safari; pkill -x "System Settings"; pkill -x Tips; sleep 1
# Every keyboard setting that could make links reachable and that a script can turn on. In this machine only.
defaults write -g AppleKeyboardUIMode -int 3
defaults write com.apple.Safari WebKitTabToLinksPreferenceKey -bool true
defaults write com.apple.Safari com.apple.Safari.ContentPageGroupIdentifier.WebKit2TabsToLinks -bool true
{
  echo "macOS $(sw_vers -productVersion), Safari $(defaults read /Applications/Safari.app/Contents/Info CFBundleShortVersionString)"
  echo "Keyboard navigation: $(defaults read -g AppleKeyboardUIMode)"
  echo "Safari, Press Tab to highlight each item on a webpage: $(defaults read com.apple.Safari WebKitTabToLinksPreferenceKey)"
  echo "Full Keyboard Access: $(defaults read com.apple.Accessibility FullKeyboardAccessEnabled 2>/dev/null || echo 0)"
} > settings.txt
open -F -a Preview "$name.pdf"; sleep 6
walk preview
pkill -x Preview; sleep 1
open -F -a Preview "$name.pdf"; sleep 6
scroll preview
pkill -x Preview
python3 -m http.server 8799 --bind 127.0.0.1 >/dev/null 2>&1 &
server=$!
safari() { # open, then load again from the address bar, which puts the keyboard in the page
  pkill -x Safari; sleep 1
  open -F -a Safari "http://127.0.0.1:8799/$name.pdf"; sleep 6
  typed l "using command down"; typed "http://127.0.0.1:8799/$name.pdf?$1"; code 36 ""; sleep 5
}
safari walk; walk safari
safari scroll; scroll safari
# Leaving: the address bar from inside the document
typed l "using command down"; shot safari-leave
pkill -x Safari
kill $server
tar -c ./*.png settings.txt
