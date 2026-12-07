# Privacy and data

Project state lives in `~/Library/Application Support/LastKnownGood` with owner-only permissions. It includes SQLite state and per-project evidence, serial logs, checkpoints, reports, and exports. Serial display, pause, subscriber, session, and byte limits are bounded; retention events state what was removed and the configured reason.

Full exports include the database, project artifacts, and non-secret preferences. They exclude API keys, launch tokens, keychain material, logs, automatic backups, caches, and temporary files. Diagnostics are separately redacted and must be reviewed before sharing.

Offline Demo Mode sends nothing to a provider and does not inspect image pixels. Before symptom submission, local image processing checks only resolution, brightness, contrast, and focus; it does not identify people, boards, or components. Anthropic, OpenAI, and Gemini Cloud Modes show the exact bounded/redacted context plus the count and byte size of attached images, and require approval for each request. Image approval is checksum-bound with the rest of the preview; changed files invalidate approval. At most four images totaling 10 MB are attached to one diagnosis. Accepted cloud responses include a structured visual inventory with confidence and uncertainty. Provider API keys are stored separately and remain in the macOS keychain or provider-specific environment variables. Removing the application binary does not remove the data directory; export and then remove that directory manually only when data deletion is intended.

## Capture Inbox update

The optional [Capture Inbox](capture-inbox.md) accepts local JPEG/PNG transfers with metadata normalization and explicit project attachment. It never uploads automatically. No wearable SDK or phone companion is implemented; [future architecture](wearable-roadmap.md) is design only. Packaged apps include the backend and dependencies; ordinary users do not install Python, Node or Rust. Current production gates are tracked in [the sprint report](next-development-sprint.md).
