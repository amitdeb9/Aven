#!/bin/bash
# Code-sign Aven.app and notarize the .dmg with Apple.
#
#   scripts/sign_and_notarize.sh sign dist/Aven.app
#   scripts/sign_and_notarize.sh notarize dist/Aven-AppleSilicon-arm64.dmg
#
# Environment:
#   APPLE_SIGN_IDENTITY  "Developer ID Application: Your Name (TEAMID)"  (unset = ad-hoc, local use only)
#   APPLE_ID, APPLE_TEAM_ID, APPLE_APP_PASSWORD   notarization credentials (app-specific password)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ENTITLEMENTS="$ROOT/entitlements.plist"
IDENTITY="${APPLE_SIGN_IDENTITY:-}"

sign_app() {
  local app="$1"
  if [ -z "$IDENTITY" ]; then
    echo "⚠️  APPLE_SIGN_IDENTITY not set: ad-hoc signing (runs on this Mac; other Macs will warn)."
    codesign --force --deep --sign - --entitlements "$ENTITLEMENTS" "$app"
    return
  fi
  echo "Signing nested code (inside-out) with: $IDENTITY"
  # Every Mach-O inside the bundle must carry its own signature for notarization
  while IFS= read -r -d '' f; do
    if file -b "$f" | grep -q "Mach-O"; then
      codesign --force --timestamp --options runtime --entitlements "$ENTITLEMENTS" --sign "$IDENTITY" "$f"
    fi
  done < <(find "$app/Contents/Frameworks" "$app/Contents/Resources" -type f \( -name "*.dylib" -o -name "*.so" -o -perm -u+x \) -print0 2>/dev/null)
  codesign --force --deep --timestamp --options runtime --entitlements "$ENTITLEMENTS" --sign "$IDENTITY" "$app"
  codesign --verify --deep --strict --verbose=2 "$app"
}

notarize_dmg() {
  local dmg="$1"
  if [ -z "$IDENTITY" ]; then
    echo "Skipping notarization (no signing identity)."; return
  fi
  codesign --force --timestamp --sign "$IDENTITY" "$dmg"
  if [ -z "${APPLE_ID:-}" ] || [ -z "${APPLE_TEAM_ID:-}" ] || [ -z "${APPLE_APP_PASSWORD:-}" ]; then
    echo "⚠️  APPLE_ID / APPLE_TEAM_ID / APPLE_APP_PASSWORD not set: signed but not notarized."; return
  fi
  echo "Submitting $dmg to Apple notary service (this can take a few minutes)…"
  xcrun notarytool submit "$dmg" --apple-id "$APPLE_ID" --team-id "$APPLE_TEAM_ID" \
    --password "$APPLE_APP_PASSWORD" --wait
  xcrun stapler staple "$dmg"
  spctl --assess --type open --context context:primary-signature --verbose=2 "$dmg" || true
}

case "${1:-}" in
  sign) sign_app "$2" ;;
  notarize) notarize_dmg "$2" ;;
  *) echo "usage: $0 sign <Aven.app> | notarize <Aven.dmg>" >&2; exit 1 ;;
esac
