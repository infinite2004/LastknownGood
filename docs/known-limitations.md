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
