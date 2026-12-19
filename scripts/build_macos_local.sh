#!/bin/bash
# Gatorrent LOCAL macOS test build with a STABLE signing identity.
#
# Why: macOS TCC remembers the Downloads-folder grant for a code
# identity (bundle ID + designated requirement anchored to the
# signing certificate), not for the app name.  Ad-hoc signing
# (`codesign --sign -`) has no certificate, so identity = binary
# hash, every rebuild looks like a brand-new app, and macOS
# re-asks.  Signing every local build with the same self-signed
# "Gatorrent Local Signing" certificate + the same bundle ID makes
# the designated requirement identical across rebuilds, so one
# Allow persists.
#
# This is a LOCAL test build only: self-signed, not notarized, not
# a release.  Release builds need Developer ID + notarization
# (same mechanism, Apple-anchored certificate) and Gary's approval.
#
# Usage: scripts/build_macos_local.sh [path-to-Gatorrent.app]
#   With no argument it only ensures the signing identity exists
#   and prints it.  With an .app path it stamps the Info.plist
#   identity keys and re-signs the bundle with the stable identity.
set -euo pipefail

IDENTITY="Gatorrent Local Signing"
BUNDLE_ID="com.garebear.gatorrent"
APP="${1:-}"

if [ "$(uname)" != "Darwin" ]; then
  echo "macOS only (signing identity lives in the login keychain)." >&2
  exit 1
fi

# 1. Ensure the self-signed code-signing certificate exists once.
#    Reusing the same certificate is the whole point: never delete
#    and recreate it, or TCC grants reset again.
#    NOTE: no -v here. A self-signed cert is not "valid" (trusted),
#    so `find-identity -v` hides it, the check below always failed,
#    and every rebuild minted a duplicate same-name identity until
#    codesign refused as ambiguous (2026-12-18). List ALL identities.
#    Gary's original cert leaf (designated requirement anchor from
#    the first stable build); prefer it if duplicates exist so the
#    TCC grant survives.
PREFERRED_LEAF="BB9DDDCD011B046ACA9490E4129CB8105EDB5C05"
identity_hash() {
  local h
  h="$(security find-identity -p codesigning | grep -i "$PREFERRED_LEAF" \
    | awk 'NR==1{print $2}')"
  if [ -z "$h" ]; then
    h="$(security find-identity -p codesigning | grep "$IDENTITY" \
      | awk 'NR==1{print $2}')"
  fi
  printf '%s' "$h"
}
if ! security find-identity -p codesigning | grep -q "$IDENTITY"; then
  echo "Creating self-signed code-signing identity: $IDENTITY"
  TMP="$(mktemp -d)"
  cat > "$TMP/cert.cnf" <<EOF
[req]
distinguished_name = dn
x509_extensions = ext
prompt = no
[dn]
CN = $IDENTITY
[ext]
basicConstraints = critical,CA:false
keyUsage = critical,digitalSignature
extendedKeyUsage = critical,codeSigning
EOF
  openssl req -x509 -newkey rsa:2048 -nodes -days 3650 \
    -keyout "$TMP/key.pem" -out "$TMP/cert.pem" -config "$TMP/cert.cnf"
  openssl pkcs12 -export -inkey "$TMP/key.pem" -in "$TMP/cert.pem" \
    -out "$TMP/identity.p12" -passout pass:gatorrent-local
  security import "$TMP/identity.p12" \
    -k "$HOME/Library/Keychains/login.keychain-db" \
    -P gatorrent-local -T /usr/bin/codesign
  rm -rf "$TMP"
  echo "Identity created. macOS may ask once to trust it for code signing."
fi
security find-identity -p codesigning | grep "$IDENTITY" || true
SIGN_ID="$(identity_hash)"
echo "Signing identity hash: ${SIGN_ID:-$IDENTITY}"

if [ -z "$APP" ]; then
  echo "Identity ready. Pass a Gatorrent.app path to stamp + sign it."
  exit 0
fi

# 2. Stamp stable identity keys into Info.plist.
PLIST="$APP/Contents/Info.plist"
plutil -replace CFBundleIdentifier -string "$BUNDLE_ID" "$PLIST"
plutil -replace NSDownloadsFolderUsageDescription -string \
  "Gatorrent saves the torrents and media you download into your Downloads folder, and reads them back to seed, verify, and play them. It does not read anything else in Downloads." \
  "$PLIST"

# 3. Sign with the stable identity (never ad-hoc).  --identifier
#    pins the bundle ID into the designated requirement. Sign by
#    certificate hash, not name: duplicate same-name identities
#    make the name ambiguous to codesign.
codesign --force --deep --sign "${SIGN_ID:-$IDENTITY}" \
  --identifier "$BUNDLE_ID" "$APP"
codesign --verify --deep --strict "$APP"
echo "Signed: $APP"
codesign -dvv "$APP" 2>&1 | grep -E "Identifier|Authority|TeamIdentifier" || true
echo "Designated requirement (must stay identical across rebuilds):"
codesign -d -r- "$APP" 2>&1 | grep designated || true
