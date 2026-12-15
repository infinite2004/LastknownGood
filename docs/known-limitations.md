# Known limitations

- No signed or notarized GitHub Release has yet been produced from this repository.
- Clean-machine install, upgrade, Gatekeeper, and uninstall retention are not yet externally verified.
- Physical ESP32, ESP32-S3, Arduino Uno, and Arduino Nano matrix rows are pending.
- Live Anthropic, OpenAI, and Gemini invalid-key, timeout, cancellation, rate-limit, structured-output, and secret-log checks need authorized accounts.
- Board and peripheral names are visual-model estimates, not electrical measurements. The app reports confidence and uncertainty and rejects missing image inventories, but users must verify labels and wiring before changing hardware.
- Five-person closed-alpha results do not exist yet.
- Live WebSocket reconnect uses capped backoff; physical serial reconnect has its own bounded state and explicit recovery controls. Sleep/wake and physical adapter behavior still need validation.
- Checkpoint restore extracts into a new/empty folder and never flashes firmware or changes the active project automatically.
- Full-data import is packaged-macOS-only because it must stop and restart the backend.
- Apple-silicon macOS only; Intel, Windows, and Linux are unsupported.


Current implementation includes backend-defined observational action allowlists, coordinated database/artifact exports, staged migration and crash/rollback injection tests. Actual power-loss durability and observed native accessibility remain pending. Older recognized full exports are migrated in staging; incompatible archives are rejected. Camera entitlement configuration is not proof of permission behavior on another Mac. Developer tooling needs Node 24; packaged users need no development toolchain.

Owner's M4/24 GB/macOS 26.6.2 configuration is a proposed acceptance machine, not a verified platform result. Follow [installation and second-Mac testing](installation.md). No direct wearable connection or automatic board-context measurement is available.

## Capture Inbox update

The optional [Capture Inbox](capture-inbox.md) accepts local JPEG/PNG transfers with metadata normalization and explicit project attachment. It never uploads automatically. No wearable SDK or phone companion is implemented; [future architecture](wearable-roadmap.md) is design only. Packaged apps include the backend and dependencies; ordinary users do not install Python, Node or Rust. Current production gates are tracked in [the sprint report](core-feature-status.md).
