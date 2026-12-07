# Installation

No official signed release was present in the December 6, 2026 repository audit. The steps below apply when a verified release is published; an empty Releases page is not an installation failure. Local ad-hoc builds are not official releases.

1. Open the repository's [Releases page](https://github.com/infinite2004/LastknownGood/releases).
2. Download `LastKnownGood-v0.1.0-alpha.4-macos-arm64.dmg` and its `.sha256` file.
3. Optionally verify it:

   ```bash
   shasum -a 256 LastKnownGood-v0.1.0-alpha.4-macos-arm64.dmg
   ```

4. Open the DMG and drag LastKnownGood to Applications.
5. Launch LastKnownGood from Applications. Official releases must pass Gatekeeper; do not bypass it.
6. Start with the simulated project, or create a project and select a readable firmware folder.

The official DMG includes the local backend and needs no Python, Node.js, Rust, Tauri, terminal, or repository clone. Intel Macs, Windows, and Linux are not supported.

After creating a project, use **Edit project and hardware** to configure components, pins, power, serial preferences, or relink moved firmware/Git folders. Review expected versus observed behavior before diagnosis.
