#!/bin/bash
# Install or update Aven from the latest GitHub release.
#
#   Install:  curl -fsSL https://raw.githubusercontent.com/amitdeb9/jarvis/main/scripts/install.sh | bash
#   Update:   curl -fsSL https://raw.githubusercontent.com/amitdeb9/jarvis/main/scripts/install.sh | bash -s update
#
# Always downloads only the newest release, for this Mac's chip (Apple Silicon or Intel).
set -euo pipefail

REPO="amitdeb9/jarvis"
APP="/Applications/Aven.app"
MODE="${1:-install}"

case "$(uname -m)" in
  arm64)  DMG="Aven-AppleSilicon-arm64.dmg" ;;
  x86_64) DMG="Aven-Intel-x86_64.dmg" ;;
  *) echo "❌ Unsupported Mac: $(uname -m)" >&2; exit 1 ;;
esac

LATEST="$(curl -fsSL "https://api.github.com/repos/$REPO/releases/latest" | sed -n 's/.*"tag_name": *"v\{0,1\}\([^"]*\)".*/\1/p' | head -1)"
[ -n "$LATEST" ] || { echo "❌ Couldn't reach GitHub — check your internet connection." >&2; exit 1; }

INSTALLED=""
if [ -d "$APP" ]; then
  INSTALLED="$(defaults read "$APP/Contents/Info" CFBundleShortVersionString 2>/dev/null || true)"
fi

if [ "$MODE" = "update" ]; then
  if [ -z "$INSTALLED" ]; then
    echo "Aven isn't installed yet — installing $LATEST."
  elif [ "$INSTALLED" = "$LATEST" ]; then
    echo "✅ Aven is already up to date ($INSTALLED)."
    exit 0
  else
    echo "⬆️  Updating Aven $INSTALLED → $LATEST"
  fi
else
  echo "⬇️  Installing Aven $LATEST"
fi

TMP="$(mktemp -d)"
MOUNT="$TMP/mount"
cleanup() { hdiutil detach "$MOUNT" -quiet >/dev/null 2>&1 || true; rm -rf "$TMP"; }
trap cleanup EXIT

curl -fL --progress-bar -o "$TMP/$DMG" "https://github.com/$REPO/releases/download/v$LATEST/$DMG"

mkdir -p "$MOUNT"
hdiutil attach "$TMP/$DMG" -nobrowse -readonly -mountpoint "$MOUNT" -quiet

if pgrep -xq Aven; then
  echo "Closing the running Aven…"
  osascript -e 'tell application "Aven" to quit' >/dev/null 2>&1 || true
  sleep 1
  pkill -x Aven 2>/dev/null || true
fi

rm -rf "$APP"
ditto "$MOUNT/Aven.app" "$APP"
xattr -dr com.apple.quarantine "$APP" 2>/dev/null || true   # not notarized yet: skip the "can't be opened" prompt

echo "✅ Aven $LATEST is in Applications. Opening it…"
open "$APP"
