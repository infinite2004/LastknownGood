# LastKnownGood — December 26 resume checkpoint

## Verified baseline
- GitHub candidate: `agent/alpha-reliability-buildout`, commit `73e1e7905e0c2d311934e5cebd039bdb7fc14cf8`, draft PR #3, alpha.5; not released or merged.
- Fresh Mac run before UI edits: backend 338 tests, frontend 42 tests, typecheck/lint and production web build passed. Native Rust packaging checked by CI, not locally re-built. Disposable fake-serial data only; no hardware or provider requests.
- After the first Benchstate shell revision: 44 frontend tests, full lint, typecheck and production build passed. Visual verification showed readable board/power/evidence values and a project-scoped navigation rail. No backend contracts changed.
- Pencil design: `last-known-good-workbench.pen`, 36 frames. Use `PEN_DEV_INTERFACE_HANDOFF.md` and actual dark instrument tokens/layout; preserve existing app routes and backend contracts.

## Official wearable SDK setup
Separate local checkout: `~/Projects/LastKnownGood-Wearables-SDK` (upstream GitHub main `0b53e63`, release 1.2.0; the `1.2.0` tag exists). The official sample at `samples/CameraAccess/CameraAccess.xcodeproj` pins SPM 1.2.0. Configure a unique local pilot bundle ID, URL scheme `lastknowngood-camera://`, analytics opt-out enabled. Plist and project syntax validated. Xcode 27.3 (27C47), Swift 6.4.4, and iOS 27.3 SDK and simulator runtime are available; first-launch check passed. The exact SPM 1.2.0 dependency resolved and the sample compiled for iOS Simulator. No physical-device signing or provisioning was performed. No actual Meta credentials copied and no developer-center updates applied. Developer Mode avoids release credentials; choose your Apple development team manually in Xcode. Xcode >=26.4, Swift >=6.3, iOS >=17.2 required per sample README. Full Xcode and the iOS platform SDK are required; the command-line tools alone cannot build the sample.

## First real acceptance test
1. Xcode setup, exact SPM resolution, simulator build, and official mock-device tests are complete. Simulator-only ad hoc signing was required for SDK initialization; do not confuse that with provisioning a physical iPhone.
2. Connect and unlock your iPhone, trust Mac, enable iOS Developer Mode if required, choose the Apple signing team and device. Enable Developer Mode in Meta AI, connect/register sample, grant camera access only when testing. Verify actual compatible glasses/firmware.
3. Capture one consented bench photo. Stop preview and session; verify the capture can be shared as JPEG/PNG. Transfer to Mac manually, import in Capture Inbox (enabled explicitly), choose correct project and attach. Verify duplicate handling, persisted evidence, and no provider request before exact-context review/approval. Photograph only your own bench, not bystanders. The current demo provider does not interpret pixels.
4. Reconnect a known USB ESP32 test board only when hardware testing resumes. Confirm serial connection/disconnect/reconnect, logs, observed evidence, controlled diagnostic proposal, manual result, checkpoint and restart. Never infer voltage/continuity from photo alone. Actual physical hardware and wearable tests remain pending.

## Next implementation order
- Benchstate shell and responsive workspace; explicit local/simulated status, readable key-value data, accessible project navigation; stale selection/forms clear when project changes.
- Capture inbox per-file failure/retry, duplicate receipts, safe folder watcher and explicit attach.
- Persistent project-scoped engineering conversations and immutable context versions, exact approval/receipt; no automatic send.
- Job/recovery and local-trust UI, then private phone capture bridge with authenticated pairing, bounded JPEG upload and receipt. Use the existing inbox service rather than a new evidence pipeline. Manual transfer pilot must pass first.
- Native packaged Mac verification with disposable data root, live provider only with user authorization, release signing/notarization and real hardware acceptance. No signed release or new push/merge performed.

Official sample: https://github.com/meta/meta-wearables-dat-ios/tree/main/samples/CameraAccess
Xcode: https://apps.apple.com/us/app/xcode/id497799835

## Follow-up implementation verification

- Capture watcher: live disposable preview imported one valid synthetic JPEG beside a rejected invalid JPEG, retried without duplication, explicitly attached to the sample project with AI-context sharing off, and disabled the test watcher. Project timeline and evidence count updated.
- Jobs & Recovery: project-scoped screen backed by the durable jobs endpoint; existing completed test diagnosis and status filter verified in the running web preview. 50 frontend tests, Node 24 typecheck/lint/build passed; cancellation/retry failure and project-scoping behavior covered in tests. No actual hardware or cloud model used.
- Official Xcode 27.3 installation, Apple signature and first-launch readiness verified. The 1.2.0 CameraAccess sample built on iOS Simulator; the first unsigned test run failed at Wearables.configure() (internal error). Rebuilding with local simulator ad hoc signing (no account/provisioning) passed all 5 ViewModelIntegrationTests and 17 CameraAccessUITests using MockDeviceKit, including registration simulation, streaming, photo capture, recording, preview sharing, device state transitions, and safe stop/end on backgrounding. Physical iPhone pairing, Meta Developer Mode, camera permission, actual capture, and manual transfer remain unverified; no Apple account or wearable permission changes occurred.
- Security: new Pillow advisory remains an explicit release blocker pending published patched dependency. See security review.
