# LastKnownGood — architecture notes

Current verification and implementation gaps: [core feature status](core-feature-status.md). Persistent conversations and first-class immutable context versions from the Benchstate directive are not yet implemented; existing exact-context approval and experiment records remain authoritative.

## Big picture

```
┌────────────────────────────── Tauri shell (Rust) ─────────────────────────────┐
│  picks free port → spawns sidecar → health-poll → injects window.__LKG_BACKEND__ │
│                                                                                │
│  ┌── React/TS frontend (Vite) ──┐        ┌── Python backend (FastAPI) ──────┐ │
│  │ TanStack Query (server state)│  HTTP  │ api/routes ── REST /api/v1       │ │
│  │ Zustand (UI-only state)      │◄──────►│ services/  ── orchestration      │ │
│  │ RHF + Zod (forms)            │   WS   │ domain/    ── pure logic (stdlib)│ │
│  │ shared-types (API mirror)    │◄──────►│ db/        ── SQLAlchemy+SQLite  │ │
│  └──────────────────────────────┘        └──────────────────────────────────┘ │
└────────────────────────────────────────────────────────────────────────────────┘
```

Layering rule: `domain/` imports nothing outside the standard library;
`services/` orchestrates domain + DB + adapters; `api/` is thin HTTP glue.
The frontend holds no business rules — every gate the UI shows (checkpoint
needs "working", caution needs confirmation, one active test) is enforced
again server-side with 409/422/428 responses.

## Key decisions

**Structured state over chat.** The AI never free-writes into project state.
`DiagnosisProvider` (a Protocol with mock, Anthropic, OpenAI and Gemini implementations)
returns a strict JSON contract — summary, ≤5 hypotheses, a supported next observation or clarification — which is parsed by Pydantic and then passed through the
*deterministic* safety validator in `domain/safety.py`. If validation fails,
the whole diagnosis is rejected with 422; there is no "AI overrides safety"
path by construction.

**Safety as data, not vibes.** Blocked categories (mains voltage, fuse or
interlock bypass, battery short/puncture, high current) are keyword+category
classifiers in pure code with unit tests. Caution tests must both carry the
flag and begin with a power-off step; the API additionally demands
`confirm_caution=true` (HTTP 428 otherwise).

**Workflow as a state machine.** `domain/workflow.py` defines
NO_PROJECT → PROJECT_READY → OBSERVING → DIAGNOSING → TEST_PROPOSED →
TEST_RUNNING → RESULT_REQUIRED → (DIAGNOSING | WORKING) → CHECKPOINT_SAVED
with an explicit transition table. Services apply events; illegal events are
409s. This is what makes "one test at a time, result required" a guarantee
rather than a convention.

**Serial behind an adapter.** `SerialAdapter` Protocol with a PySerial
implementation and a `FAKE-ESP32` fake (scripted boot log + repeating
`BUSY = HIGH`, Espressif VID/PID). The fake makes the entire loop — including
WebSocket streaming and session persistence — testable and demoable with no
hardware. The manager broadcasts lines over a WebSocket hub and persists them
as `SerialEntry` rows.

**Read-only firmware tracking.** `git_tracker.py` shells out to git for
*read* operations only (status/log/diff); `watcher.py` (watchdog) hashes
tracked extensions (.ino .cpp .c .h .hpp .py .json .yaml .yml .toml .ini)
and records timeline events. Nothing in the codebase writes to the user's
firmware or repository.

**Immutability & append-only history.** Completed/cancelled experiments and
checkpoints reject mutation (409 "immutable"). The timeline is insert-only.
Checkpoints store a full snapshot (pins, components, firmware hashes, git
state + dirty diff, serial config, evidence ids) plus a zipped copy of
tracked firmware; `domain/comparison.py` produces categorized diffs between
any two snapshots, and reports render "Restoration Instructions" from them.

**Secrets.** API keys live in the OS keychain (via `keyring`), with the
`ANTHROPIC_API_KEY` env var as fallback. If neither mechanism exists the API
returns 501 rather than writing a key to disk. Keys never appear in any API
response, and a logging filter plus `domain/redaction.py` scrub key-shaped
strings from logs and from all text sent to the AI (`redactions_applied` is
surfaced in the diagnosis context for transparency).

**Ports & processes.** Dev: backend on 127.0.0.1:8724, Vite on 1420.
Packaged: the Rust shell binds port 0 to find a free port, passes it via
`LKG_PORT`, health-polls with a raw-TCP HTTP GET (no extra crate), and kills
the child on `RunEvent::Exit`. CSP restricts `connect-src` to localhost.

## Current implementation and verification

See [current feature status](core-feature-status.md) for current observed tests and artifact identity. Three cloud adapters (Anthropic/OpenAI/Gemini) share bounded context, exact provider/model/image-bound approval and structured contracts; live-account capability remains experimental.

Typed action v1 is the authorization boundary: models select a supported observational kind and owned parameters; the backend compiles and revalidates instructions, risk and prerequisites. Hypothesis text and supporting/contradicting evidence IDs are explanatory only. Included-context checks validate provenance; links open the existing Evidence tab. Scores are uncalibrated ranking inputs. Completed unchanged actions yield clarification, while fresh diagnostic inputs can support a new observation.

ORM transactions and standalone artifact writers participate in one per-root snapshot barrier. Export uses SQLite backup and staged matching artifacts. Offline import verifies, migrates old recognized schemas in staging and activates through a durable repeatable rollback journal. Capture Inbox normalizes bounded local images and explicitly attaches them through existing Evidence; no auto cloud upload or direct wearable SDK exists. Migration 0007 adds nullable hypothesis grounding history; current head 0008 adds evidence tombstones, report checksums, capture provenance and durable diagnosis request receipts.

Frozen builds expose an authenticated source/dependency stamp, independently checked by supervised disposable native/smoke runners before mutation. Local ad-hoc packaging and Developer ID/notarized distribution are separate evidence classes.

## Design language (frontend)

Dark "bench instrument" theme: near-black panels (`#10161a`/`#171f25`), teal
accent `#37b8ae`, semantic status colors (working green, broken orange,
caution amber, blocked red), monospace readouts for anything a multimeter
would show. The signature element is the top status strip: a physical-looking
serial LED plus an uppercase workflow-mode readout, echoing lab equipment.
All interactive elements have visible focus states; motion respects
`prefers-reduced-motion`.
