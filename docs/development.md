# Development

Requirements are Python 3.12, Node 20, npm, stable Rust, and macOS for native packaging.

```bash
scripts/setup.sh
scripts/dev.sh
scripts/test.sh
.venv/bin/python scripts/generate-openapi.py --check
```

The backend listens only on `127.0.0.1`; the Tauri shell creates the production launch token. Development data is isolated under `.runtime-data`. Domain code must remain framework-independent, routes remain transport adapters, and services own use cases and transactions. Never execute or mutate user firmware or Git repositories.

Run `scripts/generate-openapi.py` after route/schema changes. All committed generated outputs must be reproducible with `--check`.
