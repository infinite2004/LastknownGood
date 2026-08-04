# Security policy

LastKnownGood is a closed alpha. Report suspected vulnerabilities privately through GitHub's security-advisory feature; do not include API keys, firmware, private logs, or other user data in an issue.

Supported security updates currently target the newest `0.1.0-alpha.*` release. Local HTTP and WebSocket access requires a random per-launch token and accepted local origin. User firmware and Git repositories are read-only. Cloud diagnosis requires explicit context approval. Release credentials exist only as protected GitHub Actions secrets.

If local data may be exposed, stop using the affected build, export a diagnostics bundle only after reviewing its manifest, rotate affected provider credentials, and preserve the application data folder for investigation.
