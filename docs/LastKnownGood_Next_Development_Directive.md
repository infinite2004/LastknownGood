# LastKnownGood — Next Development Sprint

You are the senior software engineer responsible for continuing development of LastKnownGood from its current production-alpha state.

Read the following documents in full:

- `LastKnownGood_Next_Development_Directive.md`
- The updated December 6 production status and architecture report
- The updated December 6 production completion audit
- Existing repository instructions and production-readiness checklist

The reported baseline is version `0.1.0-alpha.4`, with working-tree changes based on commit `7080490`.

Verify the actual repository state before assuming the reports remain current.

## Primary objective

Advance LastKnownGood into a dependable, maintainable desktop product that users can eventually download directly from GitHub Releases, install without development tools, and use for real hardware debugging.

Additionally, establish the first useful Ray-Ban Meta integration by allowing imported wearable photographs to enter the existing evidence and visual-diagnosis workflow.

Do not rebuild the application.

## Preserve completed functionality

The latest reports already describe implemented:

- Project, component and pin editors
- Project revision tracking
- Stale proposal invalidation
- Database-enforced active experiment uniqueness
- Modular API routes
- Typed application errors
- Generated OpenAPI contracts
- Serial reconnect protections
- Bounded serial acquisition
- Evidence extraction
- Multiple cloud providers
- Visual diagnosis
- Checkpoint archive verification
- Read-only restore preview
- Full-data import recovery journal
- Local API authentication
- Persisted jobs
- GitHub release workflow definitions

Inspect these implementations and improve them only where necessary.

Do not create redundant services or repeat completed implementation stages.

## Task 1 — Establish the actual baseline

Inspect the repository, existing working-tree changes, current tests, migrations, architecture, release workflows and documentation.

Preserve all existing uncommitted and untracked work.

Run the relevant development quality gates and record actual results.

Do not count overlapping domain and backend tests twice.

Update the existing production completion audit.

## Task 2 — Protect native test isolation

The previous native test accidentally migrated the actual default application database because the desktop shell ignored the requested data-directory override.

Although the issue was corrected, treat test isolation as a production-critical requirement.

Implement or improve a supervised native test harness that:

- Uses a new disposable absolute data directory.
- Rejects the default application data directory.
- Rejects unsafe paths, symlinks and aliases.
- Verifies the actual effective data directory before performing mutations.
- Uses isolated synthetic data and mock providers.
- Supervises the exact application and sidecar processes.
- Does not automatically launch another ordinary application instance.
- Verifies normal UI shutdown separately from forced termination.
- Confirms the real application data remains untouched.

Do not test migrations, import, recovery or reset using my actual project database.

## Task 3 — Implement typed diagnostic actions

Inspect the existing diagnosis schemas, providers, safety validator and experiment workflow.

Introduce a versioned, typed diagnostic-action contract.

The model must select from supported actions with validated parameters rather than supply arbitrary executable instructions.

The backend must independently determine:

- Action eligibility
- Target ownership
- Risk
- Required prerequisites
- Whether power must be disconnected
- Reversibility
- Expected observations
- Project revision freshness

Preserve free-text hypotheses as explanatory information, but do not treat free-text model instructions as authorized actions.

Reject unsupported, ambiguous or unsafe proposals.

When there is insufficient information, request clarification instead of forcing an experiment.

Preserve the existing one-active-experiment rule.

Add migration compatibility, concurrency, stale-proposal, cross-project, malicious-evidence and safety regression tests.

## Task 4 — Complete concurrent export and crash recovery

Inspect the existing full-recovery implementation and activation journal.

Identify every artifact writer, including:

- Evidence uploads
- Serial persistence
- Serial rotation and retention
- Checkpoint creation
- Report generation
- Background jobs
- Project deletion
- Import and recovery

Implement coordinated snapshot behavior so a full-data export contains a consistent database and matching referenced artifacts.

Use a consistent SQLite backup and appropriate filesystem staging.

Do not independently copy live database and WAL files as the primary backup strategy.

Extend crash-recovery tests to cover every meaningful journal transition.

Test interrupted export, interrupted import, corrupted packages, missing artifacts, low disk space, permission errors, failed activation, failed rollback and repeated restart.

Preserve the previous known-good data until imported data has been verified.

Use disposable test data exclusively.

## Task 5 — Implement Capture Inbox

This is the first wearable-integration milestone.

Allow photographs captured by Ray-Ban Meta glasses and transferred to the Mac through the existing phone/photo-sharing workflow to enter LastKnownGood.

Implement:

- Experimental feature flag
- Native file selection
- Drag-and-drop import
- Optional dedicated folder watcher
- Safe file-transfer completion detection
- Bounded image processing
- Actual MIME validation
- Decoded pixel limits
- SHA-256 verification
- Metadata stripping
- Orientation normalization
- Duplicate detection
- Private staging
- Image review
- Explicit project selection
- Existing symptom or experiment association where applicable
- Existing evidence ingestion
- Revision invalidation
- Timeline events
- Existing cloud-context approval
- Clear failure and retry states

Reuse the current evidence, image-processing, provider, project and diagnostic systems.

Do not create a separate wearable diagnosis engine.

Do not automatically transmit imported images to cloud providers.

Offline Demo must remain explicitly simulated and must not claim to inspect image pixels.

A photograph is not proof of electrical continuity, voltage, current, safe wiring or actual firmware running on a device.

Ensure Capture Inbox participates in the same backup, retention, concurrency and recovery rules as other evidence.

## Task 6 — Prepare future wearable integration

Document the future native wearable architecture.

Do not implement the complete iOS companion, LAN gateway, voice interaction or Hermes integration during this initial execution batch.

The next wearable milestone will require verification of:

- Actual Ray-Ban model and generation
- Glasses firmware
- Phone operating system
- Current Meta Wearables Device Access Toolkit availability
- Supported camera APIs
- Developer registration
- SDK restrictions
- Actual physical capture

Use official SDK documentation when that phase begins.

Do not invent APIs, direct macOS camera capabilities or native Hey Meta command routing.

The existing FastAPI backend must remain bound to loopback. Future wearable connectivity must use a separately scoped, authenticated and encrypted gateway.

## Task 7 — Continue production validation

Maintain the existing physical hardware, live provider, camera, accessibility, clean-install and recovery matrices.

Prepare independently actionable work for the signed macOS release and GitHub distribution.

The eventual installation experience must require:

- No repository clone
- No Python installation
- No Node.js installation
- No Rust installation
- No terminal setup
- No manual backend process
- No wearable device

Do not claim Developer ID signing, notarization, Gatekeeper verification, clean-machine installation, physical hardware testing, paid-provider validation or user-study success unless actually performed.

Do not publish releases, push changes, change credentials or access paid providers without authorization.

## Implementation discipline

For each task:

1. Inspect the existing implementation.
2. Identify the actual failure mode or missing capability.
3. Document the durable architectural solution.
4. Implement complete, typed, maintainable code.
5. Add unit, integration and failure tests.
6. Run relevant quality gates.
7. Fix regressions.
8. Update migrations and generated contracts where necessary.
9. Update documentation.
10. Record exact verification evidence.

Continue through independently actionable work when external credentials, physical hardware or human testing are unavailable.

Explicitly document blockers.

Do not use passing simulated tests as evidence of real-world verification.

## Begin implementation

Start with the repository audit and native test isolation.

Then implement typed diagnostic actions and concurrent export/crash-recovery improvements.

After those foundations are verified, implement Capture Inbox as the first optional Ray-Ban vertical slice.

Keep wearable functionality independent from core production readiness.

At the end, report changed files, tests, migration impact, remaining limitations, external blockers and the next smallest actionable development task.

Do not merely provide recommendations. Inspect, implement, test and document the actual repository.