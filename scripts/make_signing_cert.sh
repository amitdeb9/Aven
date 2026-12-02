#!/bin/bash
# One-time setup: give Aven a fixed signature so macOS keeps its permissions across updates.
#
#   scripts/make_signing_cert.sh
#
# macOS ties Microphone / Accessibility / Automation permissions to the app's signature.
# Without a certificate every build is signed differently ("ad-hoc"), so each update loses
# them. This creates a free self-signed code-signing certificate, keeps a backup in
# ~/.aven-signing (private to you) and stores it as GitHub secrets, which the release
# workflow already reads. It is not an Apple Developer ID: the "unidentified developer"
# warning on first open stays, but permissions survive every later update.
set -euo pipefail

NAME="Aven Self-Signed"
DIR="$HOME/.aven-signing"
mkdir -p "$DIR" && chmod 700 "$DIR"
cd "$DIR"

if [ ! -f aven-signing.p12 ]; then
  cat > cert.cnf <<CNF
[req]
distinguished_name = dn
x509_extensions = ext
prompt = no
[dn]
CN = $NAME
[ext]
basicConstraints = critical,CA:false
keyUsage = critical,digitalSignature
extendedKeyUsage = critical,codeSigning
CNF
  openssl rand -base64 24 > password.txt
  openssl req -x509 -newkey rsa:2048 -nodes -keyout key.pem -out cert.pem -days 7300 -config cert.cnf 2>/dev/null
  # -legacy: the format macOS's `security import` understands (OpenSSL 3); LibreSSL has no such flag
  openssl pkcs12 -export -legacy -inkey key.pem -in cert.pem -out aven-signing.p12 \
      -passout file:password.txt -name "$NAME" 2>/dev/null \
    || openssl pkcs12 -export -inkey key.pem -in cert.pem -out aven-signing.p12 \
      -passout file:password.txt -name "$NAME"
  rm -f key.pem cert.cnf
  chmod 600 ./*
  echo "✅ Certificate created in $DIR (keep this folder — it is the only copy)"
else
  echo "Using the existing certificate in $DIR"
fi

REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_DIR"
base64 -i "$DIR/aven-signing.p12" | gh secret set MACOS_CERT_P12
gh secret set MACOS_CERT_PASSWORD < "$DIR/password.txt"
gh secret set APPLE_SIGN_IDENTITY --body "$NAME"
echo "✅ GitHub secrets saved. Every release from now on is signed with \"$NAME\"."
