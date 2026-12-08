# Known limitations

- No signed or notarized GitHub Release has yet been produced from this repository.
- Clean-machine install, upgrade, Gatekeeper, and uninstall retention are not yet externally verified.
- Physical ESP32, ESP32-S3, Arduino Uno, and Arduino Nano matrix rows are pending.
- Live Anthropic, OpenAI, and Gemini invalid-key, timeout, cancellation, rate-limit, structured-output, and secret-log checks need authorized accounts.
- Board and peripheral names are visual-model estimates, not electrical measurements. The app reports confidence and uncertainty and rejects missing image inventories, but users must verify labels and wiring before changing hardware.
- Five-person closed-alpha results do not exist yet.
- Serial reconnect is bounded to 1, 2, 5, and 10 seconds and then requires manual action; sleep/wake needs physical validation.
- Checkpoint restore extracts into a new/empty folder and never flashes firmware or changes the active project automatically.
- Full-data import is packaged-macOS-only because it must stop and restart the backend.
- Apple-silicon macOS only; Intel, Windows, and Linux are unsupported.


Production-completion pass (December 6, 2026): project/hardware editors and revision/fingerprint invalidation now exist. Typed diagnostic action allowlists, fully coordinated concurrent data exports, exhaustive power-loss/crash tests and observed native accessibility remain open. Full imports reject incompatible database revisions; older exports may need an application version that can migrate them. Camera preview policy/entitlement is configured, but native permission-state validation is pending. Developer tooling now requires Node 24; downloaded official apps will remain self-contained.

## Capture Inbox update

The optional [Capture Inbox](capture-inbox.md) accepts local JPEG/PNG transfers with metadata normalization and explicit project attachment. It never uploads automatically. No wearable SDK or phone companion is implemented; [future architecture](wearable-roadmap.md) is design only. Packaged apps include the backend and dependencies; ordinary users do not install Python, Node or Rust. Current production gates are tracked in [the sprint report](next-development-sprint.md).
