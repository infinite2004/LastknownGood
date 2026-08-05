# Signing and notarization

The release workflow expects protected secrets `APPLE_CERTIFICATE_BASE64`, `APPLE_CERTIFICATE_PASSWORD`, `APPLE_SIGNING_IDENTITY`, `APPLE_ID`, `APPLE_PASSWORD`, and `APPLE_TEAM_ID`. Use a Developer ID Application certificate and an app-specific password or approved notarization credential. Restrict secrets to the release environment and authorized maintainers.

The workflow signs the frozen sidecar first with hardened runtime, builds/signs the Tauri app and DMG, submits for notarization, staples the ticket, and requires:

```bash
codesign --verify --deep --strict --verbose=2 LastKnownGood.app
spctl --assess --type execute --verbose=4 LastKnownGood.app
xcrun stapler validate LastKnownGood.app
xcrun stapler validate LastKnownGood-v0.1.0-alpha.4-macos-arm64.dmg
```

Never print certificates, passwords, signing identities containing secrets, or notarization responses containing credentials. No build is described as signed/notarized until these checks pass on the produced asset.
