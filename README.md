# LastKnownGood

A desktop, local-first debugging workspace for ESP32/Arduino hardware projects.
It turns "I changed five things and now nothing works" into a disciplined loop:

**collect evidence → get ranked hypotheses → run ONE reversible test → record
the result → repeat → save a known-good checkpoint.**

> **Closed alpha:** LastKnownGood is prerelease software. Keep a separate copy of firmware and export application data before upgrades. Physical-device compatibility and the first signed release are still being validated.

## Download LastKnownGood

[Check GitHub Releases for macOS alpha downloads](https://github.com/infinite2004/LastknownGood/releases). A trusted release is not yet verified in this checkout; do not assume a signed downloadable build exists until its release assets and manifest are published and checked.

For the latest development candidate, temporary CI download and the M4 Mac mini test procedure, see [installation and second-Mac acceptance](docs/installation.md). The current code is on [`agent/alpha-reliability-buildout`](https://github.com/infinite2004/LastknownGood/tree/agent/alpha-reliability-buildout); it is not yet a published installer release.

**Supported**

- Apple-silicon Macs
- Supported macOS versions listed in each release
- Simulated devices; ESP32, ESP32-S3, Arduino Uno, and Arduino Nano are the target hardware matrix

No Python, Node.js, Rust, Tauri, terminal commands, or repository clone is required for an official release build.

Open the downloaded DMG, drag LastKnownGood to Applications, and launch it from Applications. On first run, open the included simulated project or create a project, describe the hardware state, record a symptom, review evidence, run one safe test, record its result, and save a verified checkpoint. See [installation](docs/installation.md) and [known limitations](docs/known-limitations.md).

LastKnownGood stores project data locally. Cloud diagnosis is off by default, shows the exact outbound context, and requires approval each time. API keys stay in the macOS keychain. See [privacy and data](docs/privacy-and-data.md).

- **Structured state is the source of truth.** Boards, pins, components,
  symptoms, serial logs, and firmware hashes live in SQLite — the AI reads
  them, it doesn't own them.
- **AI proposes, you dispose.** Diagnosis returns at most 5 ranked hypotheses
  and one supported observational action or a clarification request. A deterministic safety validator (separate from
  the AI) rejects anything dangerous — mains voltage work is always blocked.
- **One test at a time.** Starting a test snapshots the current state; a
  result must be recorded before the next test can begin. Completed tests and
  checkpoints are immutable.
- **Reads, never writes, your hardware.** No auto-flashing, no code edits,
  no git commits. Serial is read/logged; firmware folders are watched and
  hashed.

## Repository layout

```
apps/backend/       FastAPI + SQLAlchemy backend (Python 3.12)
  app/domain/       Pure stdlib core: safety, workflow, comparison, reporting…
  app/services/     Serial, diagnosis, experiments, checkpoints, seeding
  app/api/          REST + WebSocket routes (/api/v1)
  tests/            pytest suite (API, e2e happy path, safety, serial)
apps/desktop/       React + TypeScript + Vite frontend, Tauri 2 shell
  src-tauri/        Rust shell: spawns the backend sidecar on a free port
packages/shared-types/  TS mirror of the backend API contracts
sample-data/        "Frozen E-Ink Display" demo firmware + serial log
scripts/            setup.sh, dev.sh, test.sh, build_sidecar.sh, domain runner
docs/               architecture notes and decisions
```

## Quick start (development)

Requirements: Python 3.12+, Node 24, and (for the packaged app only) Rust.

```bash
scripts/setup.sh   # backend venv + pip install -e "apps/backend[dev]", npm install
scripts/dev.sh     # backend on http://127.0.0.1:8724, UI on http://localhost:1420
```

First launch seeds four board profiles and the **Frozen E-Ink Display** demo
project. No hardware? Open the demo project's serial monitor and connect to
the simulated `FAKE-ESP32` port, or just hit **Run diagnosis** — the offline
mock provider demonstrates the workflow with a ranked BUSY-pin explanation and a backend-compiled observational test. Its scores are not calibrated probabilities and it does not inspect photo pixels.

To use real AI diagnosis, choose Anthropic, OpenAI (ChatGPT), or Google Gemini
in **Settings**, then add that provider's API key. Keys are stored separately
in the OS keychain and are only used by the local backend. Every cloud request
shows the exact redacted context and requires explicit approval. A ChatGPT
subscription does not provide OpenAI API access; an OpenAI API key and API
billing are separate.

## Tests

```bash
scripts/test.sh
```

runs three suites:

1. **Domain tests** — `scripts/run_domain_tests.py`, a stdlib-only runner over
   the pure `app/domain` core (safety validator, workflow state machine,
   secret redaction, checkpoint comparison, mock diagnosis, reporting,
   firmware hashing). These checks overlap the backend suite and must not be counted twice.
2. **Backend tests** — `pytest apps/backend`: API contracts, the full
   spec happy path end-to-end, unsafe-test rejection (422), one-active-test
   and result-required enforcement (409), immutability, serial via the fake
   adapter, WebSocket streaming, checkpoints/compare/reports.
3. **Frontend tests** — `npm test` in `apps/desktop`: diagnosis panel
   rendering, caution-confirmation gating, checkpoint gating.

The current measured results and remaining external validation are recorded in
[current core feature status](docs/core-feature-status.md).

## Packaging the desktop app

```bash
scripts/build-sidecar.sh          # PyInstaller → src-tauri/binaries/lkg-backend-<triple>
cd apps/desktop && npm run tauri build
```

The Tauri shell picks a free localhost port, launches the sidecar with
`LKG_PORT`, waits for `/api/v1/health`, injects the URL as
`window.__LKG_BACKEND__`, and kills the sidecar on exit. The backend binds
only `127.0.0.1`.

## Safety model (short version)

| Risk | Meaning | Behavior |
|------|---------|----------|
| low | read recorded serial output or inspect the firmware/Git summary | runs after you click Start |
| caution | power-off visual inspection of a recorded pin, component or supply | explicit confirmation required; disconnect power before observing; no rewiring, replacement or flashing is authorized |
| blocked | mains/high voltage, fuse or interlock bypass, battery abuse | never proposed, never runnable — validator rejects the whole diagnosis |

The validator also rejects tests that change more than one category at once,
lack expected outcomes, conflict with the board's voltage levels, are
irreversible, or ask the app to perform hardware actions itself.

## Configuration

See `.env.example`. Data lives in `~/LastKnownGood/` (database, per-project
evidence/serial/checkpoints/exports, logs).

## License

MIT — see `LICENSE`.

## Optional Capture Inbox

The experimental, disabled-by-default [Capture Inbox](docs/capture-inbox.md) imports locally transferred JPEG/PNG photos, strips image metadata, and requires explicit project attachment. Cloud diagnosis retains its separate context approval. No wearable, direct glasses SDK, phone companion, or remote gateway is required or implemented. See the [current feature status](docs/core-feature-status.md) for current evidence and remaining production gates.

Current engineering results, exact local artifact identity and production blockers: [current core status](docs/core-feature-status.md). The owner approved preparation of alpha.5 locally. No release or tag has been published.

Interface development handoff for pen.dev: [design, user journeys and interaction specification](docs/PEN_DEV_INTERFACE_HANDOFF.md). Includes source-grounded interaction ratings, current versus proposed behavior, state/error handling and implementation acceptance criteria.

Current technical reference: [system architecture and complete operation](docs/architecture.md), updated for alpha.5 before the Benchstate redesign.
