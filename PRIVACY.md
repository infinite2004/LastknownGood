# Privacy

LastKnownGood is local-first. Projects, evidence, serial sessions, experiments, checkpoints, and exports are stored in the private macOS application data directory. The offline diagnosis mode does not transmit project data.

Anthropic, OpenAI, and Gemini cloud diagnosis are optional. Before transmission, the app displays the exact bounded context, applies secret redaction, and requires explicit approval. Provider API keys are stored in the macOS keychain or supplied by the process environment and are excluded from logs, checkpoints, diagnostics, and full-data exports.

See [docs/privacy-and-data.md](docs/privacy-and-data.md) for retention and deletion details.

Project configuration revisions and local activity history remain on this Mac. Approved cloud photo analysis can send image pixels as shown in the context preview; photographs may contain sensitive information that text redaction cannot remove. Review photos and outbound context before approval. No telemetry was added by the production completion pass.
