#!/bin/bash
# Download the official prebuilt llama-server (ggml-org/llama.cpp) for one or
# both Mac architectures into bin/<arch>/, verifying the SHA256 first.
#
#   scripts/fetch_llama_server.sh            # this Mac's architecture
#   scripts/fetch_llama_server.sh arm64 x86_64
set -euo pipefail

LLAMA_TAG="b12406"
SHA_arm64="7c1c17a34360d30d37eba65998383418bf3d41ca6b8ce04468ab82573efbcb24"
SHA_x86_64="d6434dd0d499d9db0703f0603c1415495c11b92a198a2cade077796b09e6bf8b"

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ARCHES=("$@")
if [ ${#ARCHES[@]} -eq 0 ]; then
  if [ "$(sysctl -n hw.optional.arm64 2>/dev/null || echo 0)" = "1" ]; then ARCHES=(arm64); else ARCHES=(x86_64); fi
fi

for arch in "${ARCHES[@]}"; do
  case "$arch" in
    arm64)  asset="llama-${LLAMA_TAG}-bin-macos-arm64.tar.gz"; sha="$SHA_arm64" ;;
    x86_64) asset="llama-${LLAMA_TAG}-bin-macos-x64.tar.gz";   sha="$SHA_x86_64" ;;
    *) echo "unknown arch: $arch" >&2; exit 1 ;;
  esac
  dest="$ROOT/bin/$arch"
  if [ -x "$dest/llama-server" ] && [ "$(cat "$dest/.version" 2>/dev/null)" = "$LLAMA_TAG" ]; then
    echo "llama-server $LLAMA_TAG ($arch) already present"; continue
  fi
  tmp="$(mktemp -d)"
  echo "Downloading $asset"
  curl -fsSL -o "$tmp/$asset" "https://github.com/ggml-org/llama.cpp/releases/download/$LLAMA_TAG/$asset"
  echo "$sha  $tmp/$asset" | shasum -a 256 -c -
  tar xzf "$tmp/$asset" -C "$tmp"
  src="$tmp/llama-$LLAMA_TAG"
  rm -rf "$dest" && mkdir -p "$dest"
  # llama-server finds its libraries next to itself (@loader_path); copy real files, not symlinks
  cp -L "$src/llama-server" "$src/LICENSE" "$dest/"
  for lib in "$src"/libllama-server-impl.dylib "$src"/lib*.1.dylib; do cp -L "$lib" "$dest/"; done
  echo "$LLAMA_TAG" > "$dest/.version"
  rm -rf "$tmp"
  echo "Installed $(ls "$dest" | wc -l | tr -d ' ') files into bin/$arch"
done
