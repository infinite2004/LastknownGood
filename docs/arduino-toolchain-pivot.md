# LastKnownGood — external toolchain verification layer

The workbench is not a second IDE. Arduino IDE / Arduino CLI and later PlatformIO own source editing, dependency resolution, compilation, and operator-initiated upload. LastKnownGood owns evidence, diagnoses, test proposals, observed results, and immutable known-good checkpoints.

## Boundaries and handoffs

1. Link a specific source folder and board identity once. A saved board profile is a recorded claim, not proof of detected hardware.
2. Run an explicit compile in the external tool. The v1 adapter executes only an operator-selected trusted Arduino CLI and sketch, with a fixed compile-only command, bounded compile process group and structured result. It copies the selected sketch bytes into an isolated source snapshot, compiles that snapshot, and checks both the original and snapshot again. Trusted build hooks are not sandboxed, and an escaped descendant is not prevented. It stores a local receipt with source-tree fingerprint, tool/core identifiers, FQBN, exit status and a conservative failure category. Raw logs are private and temporary; paths and raw logs are not in the receipt. The source fingerprint is not a dependency or binary attestation, nor proof of every transient file read; the reported no-upload field means the wrapper did not invoke upload, not that arbitrary build hooks are incapable of accessing hardware. Imported external receipts are untrusted claims.
3. Attach the receipt via Evidence (JSON), or source directly as local .ino/.cpp/.h/.ini text. Eligibility is opt-in and cloud transmission still needs frozen-context review. Toolchain presents reported build outcomes, not actual hardware verification.
4. Upload only in the existing tool after operator review; disconnect LastKnownGood serial first. Reconnect to the explicitly selected physical device with the correct baud. Photo from Ray-Ban/iPhone enters Capture Inbox, reviewed and attached; SDK streaming remains a separate gate.
5. Classify host/toolchain, compiler, transport, and hardware symptoms separately. Record a safe next test and actual physical observation. A passing compile is not a passed flash, nor is a serial ACK proof of visible output.
6. Save a known-good checkpoint only after the operator confirms the expected device behavior. Preserve comparison, evidence, recoverability and report provenance.

## Interface changes

Workspace instrument tabs: Serial monitor, Evidence, Toolchain. Toolchain is a compact handoff checklist, linked source/Git state, and scoped reported build receipts. Select a receipt to inspect original local evidence. No automated flash/camera/provider actions. Evidence accepts source text directly; no renaming required.

## Next phases

- Phase 1: explicit local receipt collection and display, validate failure and success, source changes, malformed/cross-project evidence. Initial interface uses existing evidence importer; not automatic inbox ingestion yet.
- Phase 2: opt-in project-bound structured import inbox, content-digest deduplication and no automatic command execution, receipt/source comparison and provenance in frozen diagnosis. Add board discovery from external CLI as independent evidence, not identity authority.
- Phase 3: PlatformIO adapter with equivalent receipts and editor handoff; user-owned serial lease, upload receipt only from actual external upload following permission; no hidden retries.
- Phase 4: Ray-Ban physical capture, separate live provider approval and end-to-end real hardware test; benchmark across known injected failures and compare accuracy, time-to-safe-next-test, reproducibility. Preserve all existing user data, security and release gates.

## Explicit CLI example

```sh
python3 scripts/arduino-build-receipt.py --arduino-cli /path/to/arduino-cli --sketch /path/to/TrustedSketch --fqbn arduino:avr:uno --output /path/to/new-build-receipt.json
```

Use trusted installed tools and trusted source only. Arduino platform compilation can invoke build hooks. The wrapper itself never invokes upload, changes IDE preferences or transmits evidence; trusted build hooks are not sandboxed; it requires explicit user invocation. The receipt is not signed. A future native app integration must not execute arbitrary project scripts automatically.

## Phase 1 acceptance (local development, not a production release)
- Official Arduino IDE Apple Silicon and native Arduino CLI installed. Actual UNO compile failed because the official AVR compiler executable is Intel-only on the host. The collector identified the failure from the real CLI JSON, not from a pre-written fixture. No upload was invoked.
- Collector fixtures cover reported success, architecture failure, generic failure, malformed JSON, mutated snapshot, deterministic fingerprint/symlink rejection, and timed-out compiler process-group cleanup. Raw compiler errors are not copied into v1 receipts.
- Isolated production web build and local mock backend: two synthetic receipts (success and architecture failure) plus a direct .ino source were attached with AI eligibility off. The Toolchain tab rendered both, opened exact persisted local evidence, and displayed no evidence in a second project. Serial monitoring of a simulated port was connected, deliberately disconnected, reselected and connected again; two distinct sessions survived backend restart, disconnected, with no write failures reported. The distinct new session displayed only its own data. No physical serial device was opened by this test.
- Compact desktop layout verified at 1280 by 800: both receipt panels fit in the instrument viewport with no horizontal document or dock overflow.
- Actual successful UNO compile/upload, OLED hardware acceptance, automatic project-bound receipt ingestion, live cloud diagnosis quality and signing/release remain unverified; do not claim them as complete.

## Overlay-first refinement
Arduino IDE remains the primary workspace. Bench Companion is an explicit compact same-window mode (normally pinned over Arduino on macOS) with the linked project, latest *reported* build, selected serial state, and operator-pasted output. Full Workspace restores the original window geometry and unpins. There is no duplicate code editor, direct IDE injection, clipboard polling, screen recording, automatic upload, or new hardware access. Browser builds show a compact preview rather than pinning an external window. The pasted output is a local untrusted JSON evidence item, excluded from AI context until reviewed. The display is not claiming awareness of the IDE's current active sketch.

Arduino's official CLI integration options (https://docs.arduino.cc/arduino-cli/integration-options/) support command-line and gRPC procedure calls. Those are not a documented passive stream of another IDE window's Verify/Upload results. Start with explicit user capture and the compile-only adapter from Phase 1; investigate a supported event mechanism before promising automatic capture. Do not hook or replace the signed Arduino executable, connect to its private daemon without a verified supported contract, or enable broad accessibility/clipboard permissions silently.

Local verification: installed project-local official ARM64 Rust toolchain (no global PATH modifications), Rust check/Clippy/three native unit tests passed. 112 frontend tests and production build passed. Isolated 420×560 browser companion preview displayed linked project and latest reported receipt; an explicitly pasted synthetic output was persisted as local project evidence with AI eligibility false. Actual native human pin/unpin acceptance remains separate.

Overlay persistence: an explicit native launch preference stores only the numeric linked project ID, not a token, source, serial stream or draft. On next native launch, the chosen project opens in the compact companion; no hardware connection or AI request is initiated. Output larger than 12,000 characters is refused without silently truncating a paste. Window transitions are serialized; a failed restore unpins first and exposes a full-workspace recovery path.

## Saved source verification and v2 receipts

The collector and the desktop share one bounded, source-only sketch fingerprint
implementation: sorted relative paths and SHA-256 of saved bytes. It rejects
links, unsupported content, unstable reads, excessive traversal or source size,
and folders missing their matching .ino. The v2 receipt adds a complete bounded
file manifest (path, size and hash), not source contents. Its aggregate remains
compatible with historical v1 sketch-tree fingerprints. Receipts remain
reported evidence; the wrapper does not attest libraries, build hooks,
unsaved IDE buffers, or physical hardware.

In Toolchain, explicitly select **Check saved sketch**. It hashes the exact
linked folder twice and reports the capture time. Compare the result to each
attached receipt. "Saved bytes match" is never "fresh Verify passed";
"Saved bytes differ" makes a historical source result stale. The last saved
Arduino board remains historical metadata, not detection of a connected board.

## Compile benchmark

Attach a reported successful compile receipt and a distinct candidate receipt
for the exact linked Arduino sketch. Toolchain → Compile benchmark requires
explicit selections. The backend reads both project-owned artifacts with
no-follow path opens, verifies their stored checksums and strict schemas, and
verifies the full v2 manifests against their reported aggregate fingerprints.
It compares recorded FQBN, CLI and core versions; mismatched or unknown
environments are not treated as controlled comparisons. Exact file changes are
shown only when both manifests are complete. The candidate's saved-source match
is checked against disk at comparison time; the user can review a safe next
test without running an upload, serial connection or AI request.

**Save benchmark to project** recomputes the comparison and checks its digest
before storing a local JSON evidence receipt, excluded from AI context by
default. A changed source/receipt requires a new comparison. Repeated saves of
identical context return the existing evidence; removed evidence is not
restored. A successful compile is not a physical known-good checkpoint.

Acceptance: isolated official Espressif Arduino core 4.0.0 with Arduino CLI 1.6.0,
XIAO ESP32-C3 target. A harmless serial/delay baseline compiled successfully;
changing only Config.h to an intentionally invalid initializer produced a
real compile failure on the same reported versions. The two v2 receipts
identify Config.h as the sole changed file. No MCU flashed, no device power
or physical test claimed. The Intel-only UNO compiler failure remains a
separate host-toolchain diagnostic rather than evidence of a wiring fault.
