#!/bin/sh
# Build DeepGlottt.app (the app window, the local model, the Claude bridge and Glotti,
# the desktop pet) and put it in ~/Applications.
#   apps/mac/build.sh
# Needs: Xcode command line tools (swiftc), Ollama (brew install ollama) with the
# deepglottt-main model (pulled on first run if missing).
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
# Network addresses live in apps/mac/local.env (gitignored); see local.env.example.
if [ ! -f "$HERE/local.env" ]; then
  echo "Copy apps/mac/local.env.example to apps/mac/local.env and fill it in." >&2
  exit 1
fi
. "$HERE/local.env"
plist_set() {  # plist key value
  /usr/libexec/PlistBuddy -c "Delete :$2" "$1" >/dev/null 2>&1 || true
  /usr/libexec/PlistBuddy -c "Add :$2 string $3" "$1"
}
OUT="$HERE/build/DeepGlottt.app"
rm -rf "$HERE/build" && mkdir -p "$OUT/Contents/MacOS" "$OUT/Contents/Resources"
cp "$HERE/Info.plist" "$OUT/Contents/Info.plist"
plist_set "$OUT/Contents/Info.plist" DGMacAddress "$DEEPGLOTTT_MAC_ADDRESS"
plist_set "$OUT/Contents/Info.plist" DGAppURL "$DEEPGLOTTT_APP_URL"
plist_set "$OUT/Contents/Info.plist" DGBridgeClients "$DEEPGLOTTT_BRIDGE_CLIENTS"
plist_set "$OUT/Contents/Info.plist" DGServerURL "$DEEPGLOTTT_SERVER_URL"
# "Show Glotti at login" registers this launch agent (the pet only).
mkdir -p "$OUT/Contents/Library/LaunchAgents"
cp "$HERE/com.deepglottt.mac.pet.plist" "$OUT/Contents/Library/LaunchAgents/"
cp "$HERE/claude_bridge.py" "$OUT/Contents/Resources/claude_bridge.py"
swiftc -O -swift-version 5 -target arm64-apple-macos13 \
  -framework Cocoa -framework WebKit -framework SwiftUI -framework ServiceManagement -framework AVFoundation \
  -o "$OUT/Contents/MacOS/DeepGlottt" "$HERE/main.swift" "$HERE/Pet.swift" "$HERE/Desk.swift"
# Icon from the app's droplet logo.
ICONSET="$HERE/build/DeepGlottt.iconset"; mkdir -p "$ICONSET"
for size in 16 32 128 256 512; do
  sips -z $size $size "$ROOT/web/public/brand/color-logo.png" --out "$ICONSET/icon_${size}x${size}.png" >/dev/null
  sips -z $((size*2)) $((size*2)) "$ROOT/web/public/brand/color-logo.png" --out "$ICONSET/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$OUT/Contents/Resources/DeepGlottt.icns"
codesign --force --deep -s - "$OUT"
mkdir -p "$HOME/Applications"
pkill -x DeepGlottt 2>/dev/null || true
rm -rf "$HOME/Applications/DeepGlottt.app"
cp -R "$OUT" "$HOME/Applications/"
# Register the deepglottt:// link with Launch Services.
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$HOME/Applications/DeepGlottt.app"
# Make sure the model exists (one-time download, ~8 GB).
if [ -x /opt/homebrew/opt/ollama/bin/ollama ]; then
  export OLLAMA_HOST="$DEEPGLOTTT_MAC_ADDRESS:11434"
  if curl -s -m 2 "http://$OLLAMA_HOST/api/version" >/dev/null; then
    /opt/homebrew/opt/ollama/bin/ollama list | grep -q deepglottt-main || {
      /opt/homebrew/opt/ollama/bin/ollama pull gemma4:12b
      /opt/homebrew/opt/ollama/bin/ollama cp gemma4:12b deepglottt-main
    }
  fi
fi
echo "Installed ~/Applications/DeepGlottt.app"

# Glotti used to be a separate app; it is part of DeepGlottt.app now.
pkill -x Glotti 2>/dev/null || true
rm -rf "$HOME/Applications/Glotti.app"
