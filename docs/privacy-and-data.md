# Privacy and data

Project state lives in `~/Library/Application Support/LastKnownGood` with owner-only permissions. It includes SQLite state and per-project evidence, serial logs, checkpoints, reports, and exports. Serial display, pause, subscriber, session, and byte limits are bounded; retention events state what was removed and the configured reason.

Full exports include the database, project artifacts, and non-secret preferences. They exclude API keys, launch tokens, keychain material, logs, automatic backups, caches, and temporary files. Diagnostics are separately redacted and must be reviewed before sharing.

Offline Demo Mode sends nothing to a provider. Anthropic Cloud Mode shows the exact bounded/redacted context and requires approval for each request. The API key remains in the macOS keychain or environment. Removing the application binary does not remove the data directory; export and then remove that directory manually only when data deletion is intended.
