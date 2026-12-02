#!/bin/bash
# Build Aven.app and its .dmg installer for one Mac architecture.
#
#   scripts/build_app.sh            # this Mac's architecture
#   scripts/build_app.sh x86_64     # needs an x86_64 Python (Intel Mac or CI runner)
#
# Output: dist/Aven.app and dist/Aven-AppleSilicon-arm64.dmg (or Aven-Intel-x86_64.dmg)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PYTHON="${PYTHON:-$ROOT/.venv/bin/python}"
ARCH="${1:-}"
if [ -z "$ARCH" ]; then
  if [ "$(uname -m)" = "arm64" ]; then ARCH=arm64; else ARCH=x86_64; fi
fi
case "$ARCH" in
  arm64)  DMG_NAME="Aven-AppleSilicon-arm64.dmg" ;;
  x86_64) DMG_NAME="Aven-Intel-x86_64.dmg" ;;
  *) echo "unknown arch: $ARCH" >&2; exit 1 ;;
esac

echo "▶ llama-server ($ARCH)"
scripts/fetch_llama_server.sh "$ARCH"

echo "▶ PyInstaller"
rm -rf build dist
AVEN_ARCH="$ARCH" "$PYTHON" -m PyInstaller --noconfirm --clean --log-level WARN Aven.spec

echo "▶ Signing"
scripts/sign_and_notarize.sh sign dist/Aven.app

echo "▶ Disk image"
STAGE="$(mktemp -d)"
cp -R dist/Aven.app "$STAGE/"
ln -s /Applications "$STAGE/Applications"
# ULMO = LZMA: a clearly smaller download than zlib (UDZO); needs macOS 10.15+, Aven needs 13
hdiutil create -volname "Aven" -srcfolder "$STAGE" -ov -format ULMO "dist/$DMG_NAME" >/dev/null
rm -rf "$STAGE"

scripts/sign_and_notarize.sh notarize "dist/$DMG_NAME"

echo "▶ Code update"
PYTHON="$PYTHON" scripts/make_code_update.sh

echo "✅ dist/Aven.app ($(du -sh dist/Aven.app | cut -f1))  dist/$DMG_NAME ($(du -sh "dist/$DMG_NAME" | cut -f1))"
