# Contributing to LastKnownGood

Use Python 3.12, Node 20, and the stable Rust toolchain. Run `scripts/setup.sh`, make focused changes that preserve the layered architecture and safety rules, then run `scripts/test.sh` and `python scripts/generate-openapi.py --check` before opening a pull request.

Never add API keys, launch tokens, user firmware, personal serial logs, generated application data, signing certificates, or notarization credentials. Tests must use synthetic fixtures. Changes affecting safety, restoration, schema migrations, authentication, or packaging need failure-path tests and documentation.

Generated files under `packages/shared-types/src/generated` and `packages/shared-types/openapi.json` are updated with `python scripts/generate-openapi.py`; do not edit them by hand.
