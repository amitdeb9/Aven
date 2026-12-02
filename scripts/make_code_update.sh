#!/bin/bash
# Pack Aven's own code into the small update that apps with the same libraries can install.
#
#   scripts/make_code_update.sh        # → dist/Aven-code-<runtime id>.zip  (about 1 MB)
#
# The zip holds src/, the voice-command list, and two one-line files (version, runtime_id).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PYTHON="${PYTHON:-python3}"
RUNTIME="$("$PYTHON" scripts/runtime_id.py)"
VERSION="$(sed -n 's/^VERSION = "\(.*\)"/\1/p' src/config.py)"
OUT="$ROOT/dist/Aven-code-$RUNTIME.zip"

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
git ls-files src assets/VOICE_COMMANDS.md | while IFS= read -r f; do
  mkdir -p "$STAGE/$(dirname "$f")"
  cp "$f" "$STAGE/$f"
done
printf '%s\n' "$VERSION" > "$STAGE/version"
printf '%s\n' "$RUNTIME" > "$STAGE/runtime_id"

mkdir -p dist
rm -f "$OUT"
(cd "$STAGE" && zip -qr -X "$OUT" .)
echo "✅ $OUT ($(du -h "$OUT" | cut -f1)) — Aven $VERSION for runtime $RUNTIME"
