# Changelog

## 0.1.0-alpha.4 — unreleased

- Added OpenAI (ChatGPT) and Google Gemini cloud diagnosis modes.
- Added provider-specific OS keychain/environment key handling and health checks.
- Enforced strict structured diagnosis output for OpenAI and Gemini before the independent safety validator.
- Added guided circuit-photo capture, local photo-quality checks, and structured board/peripheral/connection recognition that is bound to hypothesis evidence.
- Fixed ESP32 serial startup by releasing RTS/DTR and pulsing reset when opening supported development boards.

## 0.1.0-alpha.3 — unreleased

- Prevented invalid diagnosis jobs from being queued while a project is still saved as known good.
- Added an explicit prompt to report a new symptom before re-diagnosing a saved checkpoint.
- Added end-to-end coverage for reopening a checkpoint and successfully completing the next diagnosis.

## 0.1.0-alpha.2 — unreleased

- Fixed packaged backend processes surviving the desktop shell and blocking the next launch.
- Fixed startup recovery controls appearing before startup actually fails.
- Fixed simulated serial connections showing a stale Connect button and reporting the port as busy.
- Replayed authoritative serial status to newly connected WebSocket clients.

## 0.1.0-alpha.1 — unreleased

- Added authenticated packaged startup, migrations, retained backups, recovery actions, and persistent local jobs.
- Added resilient serial state, stable device matching, bounded reconnect, batching, rotation, retention, session export, and recovery UI.
- Added verified checkpoint manifests and non-overwriting restore dry runs.
- Added checksummed full-data export and transactional offline import with pre-import rollback packages.
- Added generated OpenAPI/TypeScript contracts, CI/security/package/release workflows, and closed-alpha documentation.

External signing, notarization, clean-machine, physical-hardware, live-provider, and five-user evidence remain pending before this version can be published.
