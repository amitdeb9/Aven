#!/bin/bash
# Install or update Aven from the latest GitHub release.
#
#   Install:  curl -fsSL https://raw.githubusercontent.com/amitdeb9/jarvis/main/scripts/install.sh | bash
#   Update:   curl -fsSL https://raw.githubusercontent.com/amitdeb9/jarvis/main/scripts/install.sh | bash -s update
#
# Always downloads only the newest release, for this Mac's chip (Apple Silicon or Intel).
#
# Updating is usually a ~1 MB "code update" that takes seconds: most releases only change
# Aven's own code, which is unpacked next to the app's settings and picked up by the app
# (see launcher.py). The full app is downloaded only when its libraries changed.
set -euo pipefail

REPO="amitdeb9/jarvis"
APP="${AVEN_APP:-/Applications/Aven.app}"   # AVEN_APP / AVEN_HOME: only for testing this script
MODE="${1:-install}"

case "$(uname -m)" in
  arm64)  DMG="Aven-AppleSilicon-arm64.dmg" ;;
  x86_64) DMG="Aven-Intel-x86_64.dmg" ;;
  *) echo "❌ Unsupported Mac: $(uname -m)" >&2; exit 1 ;;
esac

LATEST="$(curl -fsSL "https://api.github.com/repos/$REPO/releases/latest" | sed -n 's/.*"tag_name": *"v\{0,1\}\([^"]*\)".*/\1/p' | head -1)"
[ -n "$LATEST" ] || { echo "❌ Couldn't reach GitHub — check your internet connection." >&2; exit 1; }

UPDATES="${AVEN_HOME:-$HOME/Library/Application Support/Aven}/updates"
INSTALLED=""
RUNTIME=""
if [ -d "$APP" ]; then
  INSTALLED="$(defaults read "$APP/Contents/Info" CFBundleShortVersionString 2>/dev/null || true)"
  RUNTIME="$(defaults read "$APP/Contents/Info" AvenRuntime 2>/dev/null || true)"
  # A code update already in place counts as the installed version
  if [ -n "$RUNTIME" ] && [ -f "$UPDATES/current.json" ] \
     && [ "$(plutil -extract runtime raw -o - "$UPDATES/current.json" 2>/dev/null)" = "$RUNTIME" ]; then
    CODE_VERSION="$(plutil -extract version raw -o - "$UPDATES/current.json" 2>/dev/null || true)"
    if [ -n "$CODE_VERSION" ] && [ -d "$UPDATES/$CODE_VERSION/src" ] \
       && [ "$(printf '%s\n%s\n' "$INSTALLED" "$CODE_VERSION" | sort -t. -k1,1n -k2,2n -k3,3n | tail -1)" = "$CODE_VERSION" ]; then
      INSTALLED="$CODE_VERSION"
    fi
  fi
fi

quit_aven() {
  if pgrep -xq Aven; then
    echo "Closing the running Aven…"
    osascript -e 'tell application "Aven" to quit' >/dev/null 2>&1 || true
    for _ in 1 2 3 4 5 6 7 8 9 10; do pgrep -xq Aven || break; sleep 0.3; done
    pkill -x Aven 2>/dev/null || true
  fi
}

# Small code update: only when this app's libraries match the release's
code_update() {
  [ -n "$RUNTIME" ] || return 1
  local url="https://github.com/$REPO/releases/download/v$LATEST/Aven-code-$RUNTIME.zip"
  local tmp; tmp="$(mktemp -d)"
  curl -fsL -o "$tmp/code.zip" "$url" 2>/dev/null || { rm -rf "$tmp"; return 1; }
  mkdir -p "$tmp/code" && unzip -q "$tmp/code.zip" -d "$tmp/code" 2>/dev/null || { rm -rf "$tmp"; return 1; }
  if [ "$(cat "$tmp/code/runtime_id" 2>/dev/null)" != "$RUNTIME" ] || [ "$(cat "$tmp/code/version" 2>/dev/null)" != "$LATEST" ] \
     || [ ! -f "$tmp/code/src/main.py" ]; then
    rm -rf "$tmp"; return 1
  fi
  quit_aven
  mkdir -p "$UPDATES"
  rm -rf "$UPDATES/$LATEST" "$UPDATES/starting"
  mv "$tmp/code" "$UPDATES/$LATEST"
  touch "$UPDATES/$LATEST/.complete"
  printf '{"version": "%s", "runtime": "%s", "dir": "%s"}\n' "$LATEST" "$RUNTIME" "$LATEST" > "$UPDATES/current.json"
  find "$UPDATES" -mindepth 1 -maxdepth 1 -type d ! -name "$LATEST" -exec rm -rf {} +
  rm -rf "$tmp"
  return 0
}

if [ "$MODE" = "update" ]; then
  if [ -z "$INSTALLED" ]; then
    echo "Aven isn't installed yet — installing $LATEST."
  elif [ "$INSTALLED" = "$LATEST" ]; then
    echo "✅ Aven is already up to date ($INSTALLED)."
    exit 0
  else
    echo "⬆️  Updating Aven $INSTALLED → $LATEST"
    if code_update; then
      echo "✅ Aven $LATEST installed (quick update). Opening it…"
      open "$APP"
      exit 0
    fi
    echo "This version needs the full download."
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

quit_aven

rm -rf "$APP"
ditto "$MOUNT/Aven.app" "$APP"
xattr -dr com.apple.quarantine "$APP" 2>/dev/null || true   # not notarized yet: skip the "can't be opened" prompt

echo "✅ Aven $LATEST is in Applications. Opening it…"
open "$APP"
