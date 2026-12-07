#!/usr/bin/env bash
set -euo pipefail
: "${CERTIFICATE_BASE64:?CERTIFICATE_BASE64 is required}"
: "${CERTIFICATE_PASSWORD:?CERTIFICATE_PASSWORD is required}"
keychain="$RUNNER_TEMP/lkg-signing.keychain-db"
certificate="$RUNNER_TEMP/lkg-signing.p12"
keychain_password="$(openssl rand -hex 24)"
trap 'rm -f "$certificate"' EXIT
printf '%s' "$CERTIFICATE_BASE64" | base64 --decode > "$certificate"
security create-keychain -p "$keychain_password" "$keychain"
security set-keychain-settings -lut 21600 "$keychain"
security unlock-keychain -p "$keychain_password" "$keychain"
security import "$certificate" -P "$CERTIFICATE_PASSWORD" -T /usr/bin/codesign -T /usr/bin/security -t cert -f pkcs12 -k "$keychain"
security list-keychains -d user -s "$keychain"
security set-key-partition-list -S apple-tool:,apple: -k "$keychain_password" "$keychain"
