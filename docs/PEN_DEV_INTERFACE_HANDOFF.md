# LastKnownGood — interface design and interaction handoff for pen.dev

**Prepared:** December 14, 2026  
**Source reviewed:** `338b63283894758c1d57b375b0c4c15c1303d77b`  
**Product:** local-first Apple-silicon macOS desktop application, React/TypeScript inside Tauri, with a bundled FastAPI backend.  
**Purpose:** give pen.dev enough context to redesign and implement the interface without inventing product behavior or bypassing existing backend rules.

## 1. Read this before designing

This is a **source-grounded design specification**, not a screenshot audit or an observed usability study. Routes, controls, handlers, styles and backend workflow rules were inspected. No fresh visual, keyboard, screen-reader, physical hardware or human testing was performed for this document. Scores are provisional expert judgments of the implemented interaction contract. They are not measured satisfaction, accessibility certification or production-readiness scores.

Every interaction table distinguishes **current behavior** from the **required design destination / improvement**. Proposed drawers, onboarding, step indicators, previews and job centers are design requirements for the handoff; they are not claims that those features already exist. Backend changes must be specified separately where a proposed interaction needs new data or an endpoint.

The existing application remains authoritative for capabilities. Consult [the full API audit](api-endpoint-audit.md), [machine-readable operations](api-endpoint-inventory.json), [release progress](endpoint-hardening-sprint.md), and generated contracts under `packages/shared-types/`. A backend endpoint existing does not mean there is a button for it today.

### Product in one sentence

LastKnownGood helps someone debugging an electronics project preserve what they know, gather evidence, evaluate explanations, perform one supported observation at a time, record the outcome, and save a reproducible record when the project works.

### What the product is and is not capable of today

| Implemented capability | Design implication |
| --- | --- |
| Projects, recorded board/power/components/pins and revisions | Show recorded configuration, not an automatically measured circuit. A checked pin is the user's assertion. |
| Serial acquisition, persisted sessions and live display | Separate physical device connection from live transport and display pause. A quiet display does not prove no data was acquired. |
| Evidence upload, photo normalization and experimental Capture Inbox | Import is local. Evidence eligibility and cloud approval are separate steps. |
| Offline deterministic mock diagnosis | Always label it **Offline Demo — simulated**. It does not inspect photo pixels or establish a real fault. |
| Explicitly approved Anthropic/OpenAI/Gemini requests | Show exact provider/model/context/images before each transmission. Selecting a provider is not consent to send project data. |
| Backend-defined observational action contracts | No automatic rewiring, component replacement, firmware flashing, code edits or Git mutation. Do not turn generated prose into arbitrary executable actions. |
| Experiments and immutable historical results | Only one active experiment; a model suggestion is unconfirmed until an outcome is recorded. |
| Checkpoints, comparison, archive extraction and full-data recovery | An intact archive is not proof that a physical board works. Extraction is not full-data import or firmware installation. |
| Manual/phone-transfer/claimed wearable provenance | No direct authenticated glasses connection, phone companion, network gateway or voice command integration exists. Do not draw a functioning “Pair glasses” control. |

No login, account, subscription, team workspace, browser-hosted backend, remote hardware control or automatic repair is part of this handoff. Those are separate product decisions.

## 2. Rating method and current design direction

Rate each interaction against discoverability, clear consequences, visible state, error recovery and honest consent/safety. Each matters equally to the overall judgment; the table provides one holistic score rather than pretending to measure five precise subscores.

| Score | Meaning |
| --- | --- |
| 9–10 | Strong interaction contract; preserve it and validate its presentation with users. |
| 7–8 | Useful and understandable; targeted clarity or recovery improvements needed. |
| 5–6 | Functional, but ambiguity, density or missing feedback can disrupt the task. |
| 3–4 | Significant confusion or misleading consequences; redesign before broader use. |
| 1–2 | Fundamentally unsafe or unusable interaction; block until resolved. |

**Overall provisional interaction assessment: 6/10.** The core workflow, local-first boundaries and exact-context approval are strong. Discoverability, long forms, scattered job feedback, recovery explanations and several misleading pieces of copy need work. This is an editorial assessment, not an average of the rows below.

### Existing visual language

The stylesheet uses a dark bench-instrument theme: chassis `#10161a`, panel `#171f25`, raised surface `#1d272e`, rules `#2a3740`, main text `#e8edef`, secondary text `#93a3ac`, teal action accent `#37b8ae`, green working `#4caf6e`, orange broken `#e0603c`, amber caution `#d9a126`, and red blocked `#c94040`. System sans handles prose; system monospace handles logs, paths, hashes and readouts. Base text is 14px, many supporting labels are 11–12px, and corner radius is 4px.

Current workspace: 46px top navigation; three upper columns for Project state / Diagnosis / Timeline; a fixed 280px lower instrument dock. Default upper columns are 290px / flexible / 280px; below 1100px they become 250px / flexible / 240px. Panels scroll independently. The source does not provide a complete narrow-window reflow.

**Direction for pen.dev:** retain a calm technical workbench, but establish a clear next action. Use larger readable supporting text, fewer competing warning blocks, and progressive disclosure for hashes, raw JSON, detailed acquisition counters and contract internals. Keep status labels in text; never rely on color alone. Prefer the user's task (“Review observation”) over backend jargon (“Action contract v1”).

## 3. Information architecture and navigation

The app uses **HashRouter**. Routes below are client routes; packaged URLs contain `#/…`. Keep deep links and project identity stable.

```mermaid
flowchart TD
    P[Projects /] --> N[New project /projects/new]
    P --> W[Project workspace /projects/:id]
    N --> W
    W --> C[Project configuration /projects/:id/settings]
    W --> H[Checkpoints /projects/:id/checkpoints]
    W --> I[Capture Inbox /capture-inbox]
    W --> D[Context review dialog]
    D --> R[Diagnosis and proposed observation]
    R --> T[Start observation dialog]
    T --> O[Record result dialog]
    O --> W
    W --> K[Save checkpoint dialog]
    K --> H
    S[Settings /settings] --> B[Full backup or native import]
    A[Help /help] --> P
```

The diagram describes navigation and the main loop, not every permitted state transition. Help currently contains guidance rather than a literal return button; global Projects navigation provides the return path.

### Global interactions

| ID / control | Current behavior | Required destination, feedback and design treatment | Rating / reason |
| --- | --- | --- | --- |
| G01 Wordmark | Navigates to `/`. | Go to Projects; retain current project data. If an unsaved form is being left, offer stay/discard in the redesign. | **8/10** Familiar home action; unsaved-edit protection needs specification. |
| G02 Projects | Navigates to `/`. | Show project cards, current errors/loading and New project. Mark active navigation accurately. | **8/10** Clear destination. |
| G03 Workspace | Appears in project context; goes to `/projects/:id`. | Return to the same project's workbench, not the most recently opened other project. | **8/10** Useful context-sensitive navigation. |
| G04 Checkpoints | Appears in project context; opens `/projects/:id/checkpoints`. | Preserve project name and breadcrumb. Distinguish project history from global backups. | **7/10** “History” elsewhere points here despite a separate Timeline. |
| G05 Capture Inbox | Goes to global `/capture-inbox`. | Show global scope and explicit project selection on attachment. Do not silently associate a photo with the last project. | **7/10** Safe ownership choice; context switch needs explanation. |
| G06 Settings | Opens `/settings`. | Clearly label global settings; keep project configuration as a separate destination. | **7/10** Two kinds of settings can be confused. |
| G07 Help | Opens `/help`. | Show the diagnostic loop, limitations and return paths to the relevant task. | **6/10** Current content includes outdated change/undo wording; see priorities. |
| G08 Quit | Native shell only; invokes `quit_application`. | Finish supervised backend shutdown. Show “Closing…” if delayed; surface failure instead of ignoring a rejected invocation. Not available in browser preview. | **6/10** Real lifecycle action, but minimal visible pending/error handling. |
| G09 Workflow / serial status strip | Read-only project workflow and serial-connected labels. | Keep read-only unless a drill-down is explicitly implemented. Suggested drill-down opens current project status or Serial Monitor. Separate mode, workflow, device and transport. | **7/10** Useful status, but it does not show AI mode and transport independently. |
| G10 Dismiss notification | Removes that toast; at most four are retained in client state. | Dismiss the message only. Critical failures must also remain beside the affected control. Use polite announcements for ordinary success. | **6/10** Dismissible, but assertive live announcements and transient storage can overwhelm or hide context. |
| G11 Reload workspace | Error boundary reloads the WebView. | Explain unsaved edits may be lost; provide retry/relaunch guidance if backend is unavailable. Never portray reload as data restoration. | **6/10** Recovery exists but has little diagnostic context. |

## 4. Primary user journeys

### Journey A — first-time exploration without hardware

1. Launch the packaged app. The native shell starts its private local backend; no account or paid key is required. Show a loading/recovery surface until ready.
2. Land on Projects. If a seeded Frozen E-Ink example is available, label it **Simulated example**. Its presence depends on seeding configuration; do not promise a demo card in every installation.
3. Open the example or create a project. Show a short optional “How this works” guide rather than asking for cloud credentials.
4. Explain the workspace's three questions: **What is recorded? What might explain it? What should I observe next?**
5. If a fake serial port is enabled and present, explicitly choose the simulated port. Never imply that all listed ports are simulated.
6. Record a symptom, optionally add local evidence, then open context review.
7. Run the clearly labeled simulated diagnosis. No image-pixel analysis occurs.
8. Review one supported observation, start it, record an outcome, and learn how history is preserved.
9. Only mark the project working when that accurately describes the user's chosen scenario; explain the difference between demo success and physical verification.

**Journey rating: 6/10.** The pieces exist, but the current Projects callout and Help carry most onboarding. **Proposed:** an optional five-step checklist with context-specific actions and no forced tour.

### Journey B — debug a real project

1. Create/open project → enter owner-confirmed board, power, components and pins.
2. Link firmware/Git folders if useful. This grants read access for tracking; it does not authorize editing or flashing.
3. Describe expected behavior, observed behavior and recent changes. The observed symptom is required.
4. Add evidence or explicitly connect the correct serial device/baud. Serial is optional; do not block manual observation when it is absent.
5. Choose offline or configured cloud mode. Open exact-context preview; select evidence/serial; approve the listed provider/model and images if cloud mode is used.
6. Display job state. On completion, show summary, ranked hypotheses, supporting/contradicting evidence, uncertainty and one supported next observation.
7. Open Start test → inspect steps/prerequisites and any power-off confirmation → explicitly start. The app records state; the user performs the observation.
8. Open Record result → enter what happened, choose supports/contradicts/inconclusive, add optional notes, save.
9. Re-diagnose only when backend state allows it. Reusing completed observations without a meaningful change must not silently create repeated tests.
10. When the user reports working behavior, mark working → name and save checkpoint → inspect the saved record.

**Journey rating: 7/10.** Strong controlled loop; the primary CTA, stale-state recovery and result wording need refinement.

### Journey C — photograph from phone or Ray-Ban Meta

1. Outside LastKnownGood, use the supported phone application to obtain the actual glasses photo and transfer it to the Mac. Exact device pairing depends on owner hardware and has not been validated here.
2. Open Capture Inbox → explicitly enable the experimental feature.
3. Choose a source **claim** → select/drop JPEG/PNG. HEIC/HEIF needs conversion first.
4. Wait for local validation, orientation normalization and metadata stripping. Review the image and its provenance.
5. Explicitly choose a project; optionally associate an existing symptom/experiment.
6. Optionally make it eligible for a future diagnosis; this still does not send it to a cloud provider.
7. Attach → open that project's workspace → Evidence → later approve exact cloud context if desired.
8. Remove the inbox copy only after review if no longer needed; already attached evidence remains.

**Journey rating: 7/10.** Good privacy and association boundaries; no direct device integration. Do not add a working “Connect Ray-Bans” screen to this phase.

### Journey D — save and compare known-good states

1. Finish/cancel any running observation → mark project working.
2. Save checkpoint job → wait for archive verification → see immutable checkpoint.
3. Open Checkpoints → explicitly select two → compare with named older/newer sides.
4. Review configuration/file differences. The comparison describes recorded states, not electrical measurements.
5. Download the archive, or preview extraction to a new/empty folder → explicitly approve extraction.
6. Relink the extracted folder manually in project settings if desired. No active firmware or physical board is changed by extraction.

**Journey rating: 7/10.** Strong separation of preview/extraction; comparison selection and “verified” terminology need work.

### Journey E — move or recover the whole app

1. Settings → Export all data → verify generation/download → retain the ZIP securely.
2. On the packaged app, choose Import full-data export → select archive → review replacement consequences.
3. Type `IMPORT` only after understanding current local projects will be replaced after a safety backup.
4. Native recovery stops the backend, validates/stages/migrates the archive, creates a pre-import backup, activates it and restarts.
5. Show recovery outcome; explain that keys and machine-specific folder links may require setup again.

**Journey rating: 5/10.** Backend protections are substantial; current UI relies on a native file picker, browser prompt and toast rather than a dedicated recovery flow.

## 5. Screen-by-screen interaction specification

In every table: a navigation action changes location; a disclosure expands content locally; a mutation persists data; a job queues work. Do not use the same completion message for all four. Repeated field/edit/save/remove patterns apply to every corresponding item in a list, not just the first card.

### 5.1 Projects and creation

| ID / control | Current behavior | Required destination, states and pen.dev treatment | Rating / reason |
| --- | --- | --- | --- |
| P01 New project | Opens `/projects/new`. | Show a short creation form with a clear Cancel route and required-name indicator. | **8/10** Obvious starting action. |
| P02 Project card | Entire card opens `/projects/:id`. | Show name, recorded status, board and update time. Preserve keyboard activation and visible focus. | **8/10** Useful summary; do not add nested conflicting links. |
| P03 Read debugging guide | Opens `/help`. | Return users to the exact step/project after guidance in the proposed design. | **7/10** Helpful but generic. |
| P04 Name / description entry | Name required, trimmed, max 120; description optional, max 2000 in creation form. | Inline errors beside fields; retain entries after failure. Reconcile edit/create limits with backend schema. | **7/10** Clear validation; settings currently allows a different name length. |
| P05 Board selector | Optional board profile; “Select later” allowed. | Never guess hardware. Show “Not recorded” and a later completion task. | **8/10** Honest optionality. |
| P06 Power source entry | Optional descriptive text. | Provide units/example without interpreting the typed value as a measurement. | **7/10** Useful but unstructured. |
| P07 Firmware/Git path entry | Optional text paths. | Explain read-only tracking, path validity and moved-folder recovery. Keep the two folder purposes distinct. | **7/10** Good boundaries; validation can be clearer. |
| P08 Choose… folder buttons | Native `select_directory` for firmware or Git; browser preview returns no selection. | Native picker fills the matching field only. Cancel leaves it unchanged. In browser show a native-only explanation instead of an apparently inert control. | **5/10** Preview/native mismatch. |
| P09 Create project | Persists project, success toast, navigates to workspace; pending label “Creating…”. | Submit once, retain values on errors, and show the next setup action after success. | **8/10** Good explicit completion and destination. |
| P10 Cancel creation | Navigates back in browser history. | Proposed deterministic return to Projects with unsaved-change confirmation; history may not contain Projects. | **6/10** Ambiguous return destination. |

### 5.2 Project configuration, components and pins

| ID / control | Current behavior | Required destination, states and pen.dev treatment | Rating / reason |
| --- | --- | --- | --- |
| C01 Edit project and hardware | Workspace link to `/projects/:id/settings`. | Preserve project identity; display Configuration, Components and Pin assignments as distinct sections. | **8/10** Strong explicit destination. |
| C02 Configuration fields | Name, description, board, power, paths, preferred port and baud are editable. | Group basic project identity, hardware and local folders. Explain saved serial preferences are not a connection. | **6/10** A long mixed-concern form. |
| C03 Choose firmware/Git folder | Native picker fills path. | Show selected folder and read-only access scope; cancellation preserves text. Browser needs an explanation. | **6/10** Same native-only issue as creation. |
| C04 Save project configuration | Updates project/revision, invalidates queries, shows inline success/error. | Explain changed configuration may invalidate proposed observations. Disconnect serial before changing saved connection settings. Do not auto-connect. | **7/10** Useful inline feedback; consequence could be clearer before saving. |
| C05 Existing component disclosure | Expands its editor in place. | Summary should identify type/model/quantity; collapse without saving must not imply persistence. | **7/10** Scannable but unsaved state is subtle. |
| C06 Component fields | Type required; manufacturer/model/quantity/voltage/notes editable. | Explain voltage is a recorded property, not a sensor reading. Validate required/numeric fields with units. | **7/10** Rich record; technical input guidance needed. |
| C07 Add component / Save component | Creates/updates record; add resets form after success. | Remain in section, show saved item and revision consequence; retain failed input. | **8/10** Appropriate save pattern. |
| C08 Remove component | Opens inline confirmation. | Name the component and explain linked pins remain but lose the association. | **8/10** Consequence is already stated. |
| C09 Confirm removal / Keep component | Deletes component or dismisses confirmation. | Delete only after confirmation; Keep makes no change; restore focus to initiating action. | **8/10** Explicit two-step control. |
| C10 Existing pin disclosure | Expands pin editor in place. | Summary remains signal → board pin, with verification text. | **7/10** Clear technical identity. |
| C11 Pin fields and component/direction selectors | Required signal/pin; optional component, direction, voltage and notes. | Do not auto-fill unconfirmed wiring. Show units and “Unknown” where appropriate. | **7/10** Good uncertainty representation. |
| C12 “I checked this assignment…” | Sets user-recorded verified flag on save. | Call it “Owner checked”; explain no continuity/voltage was measured by the app. | **7/10** Checkbox can otherwise look like automated verification. |
| C13 Add pin / Save pin | Persists pin and project revision. | Keep user input on validation failures; show exactly which signal was saved. | **8/10** Sound edit contract. |
| C14 Remove pin → Confirm pin removal / Keep pin | Inline confirmation then delete, or cancel. | Specify recorded assignment removal only; never instruct physical wire removal. | **8/10** Useful confirmation; physical-vs-record distinction matters. |
| C15 Back to workspace | Opens current project's workspace. | Protect unsaved configuration/component/pin edits in redesign. | **6/10** Return route is clear, unsaved-form policy is incomplete. |

### 5.3 Workspace: symptom, camera and known-good controls

| ID / control | Current behavior | Required destination, states and pen.dev treatment | Rating / reason |
| --- | --- | --- | --- |
| W01 Report a symptom / Report another symptom | Expands inline form in Project state. | Focus Observed behavior; show Expected / Observed / Recent change and optional evidence. New symptom can reopen a saved checkpoint workflow. | **7/10** Strong structure hidden in a narrow panel. |
| W02 Expected / Observed / Recent change entry | Observed required; combines fields into a symptom observation. | Preserve separate visual labels; show observed as required. Future structured backend storage is separate scope. | **8/10** Better than an unstructured chat prompt. |
| W03 Choose circuit photo | File input accepts JPEG/PNG/GIF; local preview/quality analysis. | Explain this path's supported types differ from Capture Inbox (JPEG/PNG). Prefer a consistent documented policy after backend review. | **6/10** Two photo paths have different rules. |
| W04 Use camera | Requests local camera, audio disabled; failure gives upload fallback. | Show permission rationale, native permission/unavailable states, clear active-camera indicator and Stop. It is the Mac camera, not glasses. | **7/10** Explicit request and fallback. |
| W05 Take photo | Captures JPEG, scales longest edge to at most 2048, stops stream, runs local quality checks. | Present preview with Replace/Remove and quality guidance. Do not call quality checks board recognition. | **8/10** Local, bounded and reviewable. |
| W06 Cancel camera | Stops tracks and closes camera preview. | Keep the symptom text and any prior selected file. Return focus to Use camera. | **8/10** Clear resource-release action. |
| W07 Remove photo | Clears unsaved selected photo/confirmation only. | Explain it removes the draft attachment, not existing project evidence. | **8/10** Appropriately scoped. |
| W08 Photo visibility confirmation | Available after quality passes; user confirms board/labels/wire endpoints visible. | Keep explicit human confirmation. Distinguish image readability from electrical safety. | **8/10** Good human review boundary. |
| W09 Record symptom / Record symptom & photo | Saves symptom first, then photo. Disabled for blank symptom, pending upload or failed/unconfirmed quality. | On partial success explicitly state **Symptom saved; photo failed**, preserve a retry path for the photo. Current code clears draft photo after partial failure. | **6/10** Honest warning exists but retry is laborious. |
| W10 Cancel symptom form | Closes form; draft component state is discarded. | Proposed discard confirmation when text/photo exists. Do not delete a saved symptom. | **6/10** Easy to lose unsaved work. |
| W11 Mark as working | Updates recorded status; disabled while a running/result-required experiment exists. | Ask what the user observed or clearly label it an owner assertion. Never infer physical success from AI or archive checks. | **6/10** One click can overstate certainty. |
| W12 Save checkpoint | Opens named-checkpoint dialog only when project is working. | Explain prerequisite inline and suggest a meaningful name; show recorded state scope. | **8/10** Strong explicit gate. |
| W13 Checkpoint name / description | Name required; optional description. | Include what worked and relevant conditions; preserve input on failure. | **8/10** Useful reproducibility context. |
| W14 Save checkpoint in dialog | Queues snapshot job; completion refreshes project and closes dialog. | Show queued/running/completed state; say “Archive verified” separately from “Owner reported working.” | **8/10** Job model is appropriate. |
| W15 Checkpoint Cancel/Close, Cancel job, Retry | Close before/after work; cancel active job or retry eligible failure. | Closing is not cancellation. Confirm cancellation if leaving active work; allow rediscovery through proposed job center. | **6/10** Status is modal-local and easy to lose. |
| W16 History | Opens Checkpoints page, not Timeline. | Rename “Checkpoint history” to make the destination explicit. | **6/10** Current label overlaps activity history. |

### 5.4 Diagnosis and exact-context approval

| ID / control | Current behavior | Required destination, states and pen.dev treatment | Rating / reason |
| --- | --- | --- | --- |
| D01 Review context & diagnose / Review & re-run | Requests preview then opens dialog; gated by symptom, workflow and no running test. | Show the disabled reason inline, not only in a hover title. Preview must never transmit project context to a model. | **8/10** Excellent consent boundary; discoverability needs work. |
| D02 Evidence checkboxes | Refresh exact preview with included IDs; excluded-in-evidence-setting items cannot be enabled here. | Refresh totals/digest, reset approval, explain how to re-enable excluded evidence in Evidence. No silent selection changes. | **8/10** Correct approval invalidation. |
| D03 Include recent serial checkbox | Refreshes preview including/excluding bounded serial content. | Show included line count, truncation and any missing-history caveat. Reset approval. | **8/10** Explicit scope choice. |
| D04 Exact structured context disclosure | Expands raw JSON in place. | Keep raw detail available, but add readable section/image summaries above it. Display redactions without claiming perfect secret detection. | **7/10** Transparent but developer-heavy. |
| D05 Cloud approval checkbox | User approves exact context/images for provider/model. | Unchecked by default; invalidate when content, provider/model/settings or revision changes. Require new preview after stale/rejected approval. | **9/10** Core trust mechanism; preserve. |
| D06 Approve and send | Queues approved cloud diagnosis using digest/request ID; disabled without approval or over budget. | Show provider/model, image count and transmission consequence adjacent to CTA. Do not imply a guaranteed price or instant completion. | **8/10** Explicit paid/external boundary. |
| D07 Run simulated diagnosis locally | Queues mock result; no cloud approval checkbox required. | Keep “simulated” in CTA/result and state image pixels are not analyzed. | **9/10** Honest mode distinction. |
| D08 Cancel/Close context dialog | Closes preview/job view; Escape can also close through focus helper. | Proposed leave-running confirmation or persistent job center. Closing a dialog must not imply the job was cancelled. | **5/10** Active-work rediscovery is weak. |
| D09 Cancel job | Sends cancellation request for queued/running job. | Show cancellation requested until confirmed. An already-sent provider request may still incur cost; never promise recall or refund. | **7/10** Action exists; semantics need careful copy. |
| D10 Retry diagnosis job | UI offers Retry for eligible failed/cancelled jobs. Backend can reject cloud retry requiring fresh approval. | For cloud failure, lead to fresh context review instead of a dead-end generic Retry. Never replay paid requests automatically. | **4/10** Visible affordance and backend approval rule can diverge. |
| D11 Switch to Offline Demo & retry | Changes global mode to offline, clears cloud approval in backend retry path, queues mock result. | Explain that this changes the application's mode and produces a simulation, not the failed cloud result. | **6/10** Helpful recovery with a surprisingly global side effect. |
| D12 Supporting/Contradicting evidence buttons | Select Evidence dock tab, focus/scroll matching card. Missing reference shows unavailable message. | Keep source link, historical ID and missing-content explanation. Never replace it with fabricated evidence. | **8/10** Good traceability. |
| D13 Hypotheses / visual inspection / warnings | Read-only results, rank/status, uncertainty, estimates and missing information. | Do not style rankings as calibrated probabilities or estimates as measured facts. Proposed missing-info actions should open the relevant form only after explicit mapping. | **8/10** Well-scoped content; density could hide the next action. |

### 5.5 Proposed observation and result recording

| ID / control | Current behavior | Required destination, states and pen.dev treatment | Rating / reason |
| --- | --- | --- | --- |
| T01 Start test on next-test card | Opens StartTestDialog, without starting yet. | Proposed label “Review observation”; show objective, prerequisites, allowed scope and expected outcomes. | **7/10** Good preview step; “test” can imply physical control. |
| T02 Caution confirmation | Required for caution/confirmation actions; explicitly acknowledges power off. | Show only backend-supported precautions. Never allow UI confirmation to bypass a blocked action. | **8/10** Important explicit gate. |
| T03 Start test in dialog | Calls experiment start; backend validates freshness/safety and records before-state. | Pending state prevents repeat submissions; success shows active observation and Record result CTA. Say “Recorded before-state,” not “Can automatically undo wiring.” | **6/10** Backend strong, current reversibility copy overpromises. |
| T04 Not now | Closes start dialog; no start mutation. | Return focus to initiating card; proposal stays proposed. | **9/10** Clear non-destructive exit. |
| T05 Record result on active card | Opens CompleteTestDialog. | Keep observation title/steps visible or available; ask what actually happened. | **8/10** Clear next step. |
| T06 Outcome / optional notes | Nonblank outcome required. Current example mentions moving a wire. | Replace example with an observational result consistent with allowed action, e.g. “The label reads GPIO 26; recorded map says GPIO 25; no connections changed.” | **4/10** Existing example conflicts with observational-only scope. |
| T07 Supports / Contradicts / Inconclusive | User selects hypothesis effect; defaults inconclusive. | Use “Supports this explanation,” not “confirms the cause” as an absolute claim. Explain uncertainty and preserve neutral default. | **6/10** Good choice set; labels overstate certainty. |
| T08 Record result in dialog | Completes experiment, updates history/hypothesis effect, refreshes project. | Show saved outcome then “Review updated diagnosis” or allowed next step; do not auto-start another observation. | **8/10** Explicit completion and single-test rule. |
| T09 Cancel test | Immediately calls experiment cancellation from result dialog. | Proposed confirmation: “Cancel this recorded observation? No result will be recorded.” Do not claim automatic physical rollback. | **5/10** Significant state change lacks confirmation. |
| T10 Close result dialog | Closes dialog without completing/cancelling experiment. | Keep active observation clearly visible when returning. Explain “Observation remains in progress.” | **7/10** Correct separation; copy should clarify. |

### 5.6 Serial Monitor

| ID / control | Current behavior | Required destination, states and pen.dev treatment | Rating / reason |
| --- | --- | --- | --- |
| S01 Serial monitor / Evidence / Firmware tabs | Switch client dock content; selected tab shared through UI store. | Proper keyboard tab behavior, tab-panel linkage and visible focus. Do not let a global selected evidence ID leak confusingly across projects. | **6/10** Switching works; complete tab semantics/persistence need validation. |
| S02 Serial port selector | Explicit port choice, no automatic first-port assignment; disabled while connected. | Add explicit “Select a port…” option. Current empty value with populated options can visually resemble a selected first option despite Connect remaining disabled. Clearly tag simulated ports. | **5/10** Safety-oriented selection with confusing empty presentation. |
| S03 Baud selector | Selects supported baud, disabled while connected. | Explain match firmware's configured baud; never guess success based on a default. | **8/10** Standard and predictable. |
| S04 Connect | Opens physical/fake adapter, starts persisted project session. | Show connecting then connected or actionable busy/permission/removed states. Warn that opening some adapters may reset hardware; do not promise every ESP32 always resets. | **7/10** Good backend compensation; current empty-state reset copy is too absolute. |
| S05 Disconnect | Stops acquisition; saved session retained. | Say “Stop reading; keep saved session.” Distinguish from Pause display. | **8/10** Clear durable outcome. |
| S06 Reconnect now | Requests reconnect for relevant error states. | Show attempt/max and next recovery action; never silently choose an ambiguous replacement device. | **8/10** Useful explicit recovery. |
| S07 Pause / Resume | Pauses presentation, buffering up to 5000 lines; logging continues. | Rename “Pause display” / “Resume display”. Explain evictions and persisted history; do not imply device pause. | **6/10** Current label is ambiguous. |
| S08 Auto-scroll checkbox | Controls following output. | Do not yank scroll while user is reading older output; proposed unseen-lines indicator returns to live end. | **7/10** Useful control; more readable follow state needed. |
| S09 Timestamps checkbox | Changes displayed time labels. | Presentation only; exports/persistence retain timestamps. | **8/10** Predictable. |
| S10 Filter field | Filters displayed lines and highlights matching text. | Explain filter does not delete logs. Show match count and clear-filter affordance. | **7/10** Functional but sparse feedback. |
| S11 Clear | Clears current displayed line array, not stored session. | Rename **Clear display**. Persisted history can reappear on reconciliation; never imply delete. | **5/10** Current wording suggests erasure. |
| S12 Copy | Copies visible filtered lines with timestamps. | Confirm count; handle clipboard denial inline. Do not copy undisplayed history unexpectedly. | **6/10** Useful scope; promise rejection recovery is weak. |
| S13 Export session | Downloads active/latest persisted session as text. | Name the session/time and indicate it is the full available stored session, not just current filter. Show download errors. | **6/10** Session choice/scope and failure feedback need work. |
| S14 Transport/device/drop readouts | Separate live transport, physical state, acquisition/write/drop counters and reconciliation notes. | Show a compact human summary first; diagnostics disclosure holds detailed counters. Authentication expiry needs relaunch guidance. Never equate display loss with device acquisition loss. | **7/10** Honest and detailed but overloaded. |

### 5.7 Evidence, firmware and timeline

| ID / control | Current behavior | Required destination, states and pen.dev treatment | Rating / reason |
| --- | --- | --- | --- |
| E01 Review transferred photos link | Opens global Capture Inbox. | Show how to return to current project and explicitly attach there. | **7/10** Good reuse; extra navigation friction. |
| E02 Evidence file / type / optional title | Select file; classify wiring photo, component photo, log, diff, screenshot or notes/document. | Explain supported formats/limits before selection using backend values. Display selected filename and allow replacement. | **7/10** Good classification; limits are less visible. |
| E03 Add evidence | Uploads with background processing enabled; resets file/title on accepted response. | Distinguish **Uploaded / Processing / Ready / Failed**. A queued processing job is not yet usable evidence. | **6/10** Success toast can precede processing completion. |
| E04 Evidence preview | Loads authenticated local thumbnail; unavailable content reports a status. | Proposed open-details/full-size viewer is a new interaction, not current behavior. Include extraction state, provenance and historical removal explanation. | **6/10** Thumbnail exists; inspection/detail is limited. |
| E05 Share with diagnosis checkbox | Persists context eligibility. It does not send data. | Rename “Available for diagnosis”; remind user cloud review is still required. Pending/error state must visibly resolve or revert. | **6/10** “Share” sounds like immediate transmission. |
| E06 Job Cancel / Retry in Evidence | Shows up to five non-completed project jobs, not exclusively evidence jobs. | Label job kind and target. Apply cloud reapproval rule instead of generic retry. Proposed global job center should preserve all recoverable jobs. | **5/10** Unrelated/old jobs can crowd this panel. |
| E07 Evidence deletion | Backend tombstone/removal exists; **no delete button is rendered in EvidenceTab**. | If pen.dev adds it, specify separate confirmation, removed-content consequences and retained historical IDs/checksums. Do not implement a fake local-only deletion. | **N/A** No current interaction to rate. |
| F01 Change or relink folders | Opens project settings. | Focus Local folders section, preserve read-only explanation. | **8/10** Correct destination, could be more precise. |
| F02 Firmware/Git readouts | Read-only path, branch, commit, dirty state, changed-file list and diff summary. | Do not style file rows as working links unless a safe viewer is implemented. No Commit/Flash/Revert actions in this scope. | **8/10** Clear boundaries. |
| L01 Timeline activity filter | Filters all / tests-results / configuration-firmware / symptoms-evidence locally. | Show filter empty state separately from no history; keep chronological direction explicit (newest first today). | **7/10** Useful grouping; no-match feedback is sparse. |
| L02 Timeline event | Read-only title/time/type/description; no detail navigation. | Proposed “View result/evidence/checkpoint” needs stable resource references. Do not fabricate a destination for every legacy event. | **6/10** Useful record, weak navigation back to evidence. |

### 5.8 Capture Inbox

| ID / control | Current behavior | Required destination, states and pen.dev treatment | Rating / reason |
| --- | --- | --- | --- |
| I01 Enable experimental Capture Inbox | Saves enabled settings; import remains local. | Explain optional feature, storage/privacy scope and how to disable. No glasses account required. | **8/10** Explicit opt-in. |
| I02 Photo source claim selector | Manual / Phone transfer / Desktop camera / Claimed wearable photo. Captured per transfer/retry. | Keep “claim” and unverified provenance; never upgrade to authenticated device origin from a selection. | **9/10** Honest provenance boundary. |
| I03 Choose files / drop area | JPEG/PNG, up to five pending/selected transfers; sequential import with local bounds. | Keyboard-accessible file picker is essential; drag/drop optional. Show file-level progress, accepted limits, HEIC conversion and duplicate outcome. | **7/10** Useful multi-file entry, limited progress/duplicate feedback. |
| I04 Retry transfer | Retries failed file with original source claim. | Retain filename, reason and user context. No duplicate evidence creation on retries. | **8/10** Good local failure recovery. |
| I05 Remove failed transfer | Removes failed queue entry in UI. | Say “Dismiss failed upload”; do not imply deleting source file. | **7/10** Scope needs clearer language. |
| I06 Optional dedicated folder disclosure | Reveals watcher configuration. | Keep advanced behavior collapsed; explain stable files, polling and local storage. | **8/10** Appropriate progressive disclosure. |
| I07 Transfer folder input / Choose transfer folder | Text or native directory picker. | Show exact watched folder and native-only picker state in preview. Source originals remain untouched. | **7/10** Clear scope; native affordance issue remains. |
| I08 Save watcher settings | Enables/saves folder, or null folder when blank. | Show active/inactive watcher and validation errors beside path. Saving a typed path must not be confused with importing existing evidence into a project. | **7/10** Good explicit save. |
| I09 Retry failed watched files | Requests watcher retry. | Show accepted/completed/failure feedback; current success is largely silent. | **5/10** Weak confirmation. |
| I10 Disable Capture Inbox and watcher | Saves disabled/null watch path. | Explain imports/watching stop; existing copies and project evidence remain. | **8/10** Explicit opt-out. |
| I11 Choose project on reviewed card | Required explicit destination; switching resets symptom/experiment selections. | Display project name and allow verification before attach. Never auto-associate the last active workspace. | **9/10** Strong ownership safeguard. |
| I12 Existing symptom / experiment selectors | Optional associations filtered to chosen project. | Label what each association means; unavailable lists need helpful empty text. | **7/10** Useful context with extra cognitive load. |
| I13 Make available for future diagnosis | Default false; stored on attachment. | Explicitly distinguish eligibility from transmission; keep later cloud preview. | **9/10** Clear privacy default. |
| I14 Attach reviewed photo as evidence | Persists evidence and associations; invalidates inbox/project data. | Show attached state and project name, then offer Open workspace / Open evidence. No cloud call. | **8/10** Correct explicit transition. |
| I15 Open workspace | Attached card navigates to associated project. | Proposed direct evidence focus should use stable evidence ID; current link opens workspace generally. | **7/10** Correct project, incomplete location. |
| I16 Remove inbox copy | Opens inline confirmation. | Show attached evidence is retained and source original is untouched. | **8/10** Good destructive-scope explanation. |
| I17 Confirm inbox removal / Keep photo | Deletes inbox item or dismisses confirmation. | Maintain focus and report errors; never delete attached evidence as a side effect. | **9/10** Well-scoped explicit confirmation. |

### 5.9 Checkpoints, comparison and reports

| ID / control | Current behavior | Required destination, states and pen.dev treatment | Rating / reason |
| --- | --- | --- | --- |
| K01 Checkpoint selection checkbox | Keeps at most two IDs; selecting a third silently replaces the oldest selected one. | Proposed explicit Left/Right slots with names/times; explain or prevent replacement. | **5/10** Silent replacement can compare the wrong pair. |
| K02 Compare selected | Requires two; sorts IDs before sending comparison; displays differences on same page. | Show named direction and timestamps, not just implied selection order. Include unchanged/empty/failure states. | **7/10** Useful comparison; ordering is opaque. |
| K03 Download firmware archive | Authenticated checkpoint ZIP download. | Explain partial/full manifest completeness and exactly what is included. Not a flashable guarantee or automatic restore. | **7/10** Name may imply more firmware content than a partial snapshot contains. |
| K04 Preview and extract checkpoint disclosure | Expands destination/preview controls. | Use a stepper: Destination → Read-only preview → Approve extraction → Relink. | **8/10** Sound separation. |
| K05 New/empty destination field | Typed path; changing it clears prior preview. | Prefer native folder selection when safely supported; show chosen destination in confirmation. | **7/10** Correct preview invalidation, manual path friction. |
| K06 Preview without writing files | Calls canonical restore-preview; validates archive/destination, returns integrity/completeness/file count. | Show included/excluded files and destination. No files are created by preview. | **9/10** Excellent consequence clarity. |
| K07 Approve extraction into this folder | Calls restore-extract with approved flag and preview archive SHA. | Bind approval to exact archive/destination; show pending and completion. Explain active project/board remain unchanged and offer manual relink. | **9/10** Strong explicit boundary. |
| K08 Export report | Queues project report in Markdown and JSON. | Show report job scope; this is a project narrative, not a restorable full backup. | **8/10** Useful export with asynchronous state. |
| K09 Download markdown / json | Appears from completed report job IDs; downloads matching artifact. | Give descriptive filenames/project/date; expose errors and removed-evidence labels. | **7/10** Functional but technical labels. |
| K10 Report Cancel / Retry | Cancels active job or retries eligible failed job. | Retain accessible job history when navigating away; no accidental duplicate report job. | **7/10** Standard job recovery. |
| K11 Back to workspace | Opens same project workspace. | Preserve project context and comparison selections where useful. | **8/10** Clear return. |

### 5.10 Global Settings, backup, Help and common fields

| ID / control | Current behavior | Required destination, states and pen.dev treatment | Rating / reason |
| --- | --- | --- | --- |
| A01 Offline Demo mode radio | Immediately persists global offline mode. | Show selected/pending/saved mode; explicitly simulated and no cloud transmission. | **9/10** Clear safe default. |
| A02 Anthropic / OpenAI / Gemini mode radios | Immediately persist corresponding global cloud mode. | Selecting provider never sends project context; show configuration-required state and explain per-request approval. Active approvals become stale. | **8/10** Clear options; global effects need visibility. |
| A03 API key entry | Password input; key typed into UI then sent to local backend for keychain storage. | Do not repeat current copy claiming it “never reaches the interface.” Say it is entered here, not displayed again, and stored via OS keychain. Avoid exposing it in logs, mockups or screenshots. | **5/10** Current privacy copy is inaccurate. |
| A04 Save key | Requires at least eight characters in UI; stores for selected provider, clears input on success. | Show provider, validation errors and configured state without returning the secret. Do not change mode or transmit diagnosis implicitly. | **8/10** Explicit storage action. |
| A05 Remove key | Deletes selected provider keychain key; hidden for environment-sourced key. | Confirm provider; explain environment keys must be managed externally and mode may require configuration afterward. | **7/10** Good source awareness; deletion confirmation recommended. |
| A06 Check provider connection | Explicit provider health request; displays readiness/failure. | Label external connectivity check, not diagnosis or accuracy certification. Explain possible account/network access; do not invoke automatically in a prototype. | **7/10** Useful check with appropriately limited meaning. |
| A07 Export all data | Creates full-data archive then checksum-bound download. | Show preparing/verifying/downloading/completed separately; explain exclusions, including API keys. Sensitive archive remains local unless user shares it. | **8/10** Strong backup scope, limited progress detail. |
| A08 Import full-data export… | Native-only picker → exact `IMPORT` prompt → offline native recovery/restart. | Proposed dedicated review/confirmation flow shows archive, replacement scope, safety backup and restart. Keep native-only restriction. | **5/10** Consequential operation hidden behind a generic prompt. |
| A09 Cancel import picker / confirmation | No import if no archive or confirmation mismatches. | Explicitly show cancellation when useful; leave app/data unchanged. | **8/10** Safe cancellation contract. |
| A10 Export diagnostics bundle | Generates redacted diagnostics and checksum-bound download. | Show what is excluded and ask user to review manifest before sharing. Export does not send anything to support automatically. | **8/10** Good local-only support flow. |
| A11 Help guidance | Read-only loop/risk/demo instructions. | Update observation-only scope, mock image limitations and archive-vs-physical verification. Add task links as a proposed enhancement. | **5/10** Existing text still describes changes, absolute reversibility and confidence ambiguously. |
| X01 Standard text/number/select inputs | Local editing until associated save, except immediate setting controls. | Distinguish draft vs saved, validate beside field, retain rejected values, supply units and accessible names. | **7/10** Mostly labeled, but save patterns vary. |
| X02 Details/summary disclosures | Native local expansion for advanced/editor sections. | Keep keyboard behavior, disclosure labels and expanded state; expansion itself must never save or transmit. | **8/10** Predictable low-risk disclosure. |
| X03 Cancel / Close in a modal | Depending on dialog, closes local UI; not generally job cancellation. | Consistent labels: **Close** leaves work running; **Cancel job** requests cancellation; **Discard draft** abandons edits. | **5/10** Current naming can conceal important differences. |

## 6. Required states and interaction rules for implementation

### State must come from the backend

Maintain separate concepts: project status (`setup`, `broken`, `testing`, `working`, etc. from contracts), workflow state, AI mode, physical serial state, WebSocket transport and job status. Do not combine them into a single green dot. The backend's `allowed_workflow_events` and service responses decide availability; pen.dev must not invent a parallel state machine with different permissions.

| Workflow context | Primary design action | Secondary action / restriction |
| --- | --- | --- |
| Ready, no symptom | Record symptom | Configure hardware / add evidence. |
| Observing | Review context | Add evidence / inspect serial. |
| Diagnosis pending | View job | Request cancellation; no duplicate automatic send. |
| Test proposed | Review observation | Gather missing information / request fresh review if allowed. |
| Test running or result required | Record result | Cancel observation explicitly; no competing next test. |
| Working | Save checkpoint | Record a new symptom if behavior regresses. |
| Checkpoint saved | View checkpoint | New symptom reopens the diagnostic loop. |

### Universal operation state contract

Every action needs idle, pending, success, validation failure, transport/backend failure and cancellation states where relevant. Background jobs also need queued/running/failed/completed/cancelled, attempt count and durable recovery access. Do not simulate smooth percentage progress if the backend only reports coarse stages. Disable repeat submission while pending, but keep an understandable escape route. Show errors beside the task and optionally in a toast; never use a toast as the sole explanation for failed backup/import/cloud consent.

On stale project revision or context digest: explain what changed, discard approval, fetch a new preview and require a new decision. On expired launch authentication: offer native relaunch guidance; do not repeatedly retry unauthorized requests. On removed evidence: show retained historical identity and unavailable content, not a broken image with no explanation. On missing folder: offer relink, not recreation of arbitrary files. On archived/missing project: show Projects navigation and an honest unavailable state.

### Dialog and navigation contract

Provide accessible name, entry focus, focus containment, Escape behavior and return focus. Existing context/start/result dialogs use a shared focus helper; other dialogs require consistent implementation and testing. Do not imply all dialogs currently meet this contract. For active jobs, Escape/Close must clarify whether the job continues. A drawer is fine if it preserves the same semantics. Protect dirty forms on route changes. Restore useful scroll positions and selected project while keeping buffers and references isolated by project.

### Downloads and recovery terminology

| Term | Meaning | Never imply |
| --- | --- | --- |
| Project report | Human/machine-readable project narrative | Restorable full backup. |
| Checkpoint archive | Immutable recorded configuration plus included files, with manifest completeness | Physical board operation or firmware already installed. |
| Restore preview | Checks archive and planned destination without extraction | Files were created. |
| Extract checkpoint | Writes approved contents to a new/empty destination | Active firmware was changed, Git reverted or board flashed. |
| Full-data import | Native offline replacement/recovery of local application data with safety backup | Same operation as extracting a checkpoint. |
| Diagnostics export | Local redacted support bundle | Automatically sent to support or guaranteed perfectly anonymous. |

## 7. Backend wiring that the interface must preserve

```mermaid
flowchart LR
    U[User] --> UI[React screens]
    UI --> Q[React Query hooks and authenticated transport]
    UI --> N[Tauri native bridge]
    N --> FP[Native folder/file picker]
    N --> RC[Offline recovery and supervised Quit]
    Q --> API[Loopback FastAPI /api/v1]
    API --> DB[(SQLite)]
    API --> FS[Private evidence logs snapshots exports]
    API --> J[Background jobs]
    API --> SE[Serial manager]
    SE --> WS[Project WebSocket]
    WS --> UI
    J --> PV[Mock or explicitly approved cloud provider]
```

Tauri supplies the backend address and per-launch token in WebView memory. HTTP uses bearer authentication; serial WebSocket uses the existing authenticated protocol. Keep all requests behind `api/client.ts` and `api/hooks.ts` or deliberately extend the generated client. Do not hardcode a token, embed provider keys in the frontend, put them in browser storage, expose the full backend to the LAN, or make pen.dev prototype actions contact paid services.

| UI intent | Existing integration |
| --- | --- |
| Project lists / detail / configuration | `GET /projects`, `GET /projects/:id/state`, project create/update and component/pin mutations. |
| Record symptom | `POST /projects/:id/observations`; optional separate evidence upload. |
| Evidence eligibility | `PATCH /evidence/:id`; file content fetched authenticated. |
| Review context | `POST /projects/:id/diagnosis-context-preview`. |
| Queue diagnosis | `POST /projects/:id/diagnosis-jobs`; include exact digest, selected scope, approval flag and stable request ID. |
| Follow/cancel/retry work | Existing `/jobs/:id` and cancel/retry operations; cloud retry requires new consent rules. |
| Start/complete/cancel observation | `/experiments/:id/start`, `/complete`, `/cancel`. |
| Serial connection and logs | Project serial connect/disconnect/reconnect/status/sessions plus `/ws/projects/:id/serial`; see inventory for exact paths. |
| Save/compare checkpoint | Project checkpoint jobs; `POST /checkpoints/compare`. |
| Preview/extract checkpoint | `/checkpoints/:id/restore-preview` and `/restore-extract`; avoid deprecated legacy dry-run route, which actually extracts. |
| Capture Inbox | `/capture-inbox/status`, settings, items, authenticated content, attach and removal. |
| Global AI / key / connectivity | `/settings/ai`, mode, key and health routes; provider secret handled by backend/keychain. |
| Full export / diagnostics | `/data-exports`, `/diagnostics`; bind download to returned SHA. |
| Full import / folder selection / Quit | Tauri bridge; unavailable capabilities need a clear browser-preview state. |

React Query refetches project state/timeline/serial/jobs/inbox at different intervals and invalidates project data after mutations. Avoid rendering a stale response over a newly selected project. Keep provenance and immutable history on the backend; do not create replacement client-only records that disappear on reload. Exact request/response schemas and errors are in the generated contracts and API audit rather than duplicated here.

## 8. Design priorities before implementation

| Priority | Required change | Why / acceptance condition |
| --- | --- | --- |
| P0 | Remove copy suggesting rewiring, physical undo, flashing or automatic repair. Replace wire-moving result example. | Every observation screen matches backend-supported read-only/owner-observation scope; no claim that a snapshot undoes hardware. |
| P0 | Preserve exact cloud-context approval and no automatic paid retry. | No transmission from import, mode selection, opening preview or viewing an image. Stale approval always requires review again. |
| P0 | Keep import/extraction/destruction consequences explicit. | A user can tell whether data is being copied, extracted, replaced or merely hidden; confirmations name target/scope. |
| P1 | One visible primary next action in the workspace. | Users can identify their next step without reading all three columns and the dock. |
| P1 | Persistent job access and clear Close vs Cancel. | Leaving a dialog does not lose access to active/failed work; reopening never silently duplicates a request. |
| P1 | Better serial selection and terminology. | Explicit unselected port, separate device/transport/display pause, Clear display, full-session export scope and loss explanations. |
| P1 | Cloud retry returns to review; offline fallback explains global mode change. | No dead-end generic Retry button or unexpected simulated result. |
| P1 | Recover from symptom/photo partial success. | Saved symptom remains visible; user can retry only failed photo without re-recording symptom. |
| P1 | Full-data import review screen. | Native-only status, replacement summary, safety backup and restart are understandable before confirmation. |
| P1 | Accessible dialogs, tabs, errors, status and window resizing. | Verify with real keyboard/screen reader and zoom; do not claim compliance from source or mockup alone. |
| P2 | Explicit comparison slots and evidence details. | Left/right checkpoints cannot silently change; references lead to correct retained evidence. |
| P2 | Progressive disclosure and consistent field limits/copy. | Main path stays readable; API contract determines accepted bounds. |

## 9. pen.dev deliverables and visual acceptance checklist

Design a desktop-first interface at approximately 1440×900 and 1280×800, with a deliberate reflow for smaller windows and 200% text/zoom. These are **proposed design targets**, not currently verified supported minimum dimensions. Suggested reflow: dominant diagnosis/task column, collapsible project summary, optional activity drawer, and resizable instrument dock. Do not reduce essential safety/consent content to tiny text to make columns fit. A phone app is out of scope.

Deliver the following screen and state set:

1. Projects: loading, empty, demo available, populated, load failure.
2. New project: minimal form, optional folders expanded, validation failure, submitting, success.
3. Workspace: no symptom, observing, diagnosis pending, proposal, active observation, result required, working, checkpoint saved, stale context and unavailable project.
4. Configuration: basic settings, component/pin editors, save error and explicit removal confirmations.
5. Symptom/photo: no photo, permission request/denial, live camera, local quality failure/pass, human confirmation and partial upload failure.
6. Context review: offline, each cloud provider configured/unconfigured, evidence/serial selection, over-budget, approval invalidation, queue/running/failure/cancelled and fresh-review retry.
7. Hypothesis/evidence: supporting/contradicting link, missing historical content and visual-analysis uncertainty.
8. Observation dialogs: low/caution/blocked prerequisites, start failure, outcome entry, inconclusive result and cancellation.
9. Serial: unselected, simulated, connecting, connected, quiet, paused display, filtered, removed/busy/permission failure, reconnecting, transport auth expired and drop/reconciliation warning.
10. Evidence: upload, processing, ready, failed, eligibility toggle and proposed details viewer.
11. Capture Inbox: disabled, enabled empty, import/duplicate/rejection, retry, review, explicit project association, attached and removal confirmation; watcher advanced states.
12. Checkpoints: none, saved, select pair, differences/identical, report job/download, read-only restore preview, extraction approval/result.
13. Settings/recovery: offline/cloud configuration, key configured via keychain/environment, connectivity status, backup progress, native-only import review/restart and diagnostics export.
14. Common components: shell/navigation, status labels, toast/error patterns, accessible modal/drawer/tab primitives, loading and unavailable states.

For each interactive design, provide an annotation with **control label → preconditions → immediate feedback → persisted effect → destination → error recovery → cancellation effect**. Use the IDs in this document as traceability references. Every visible control must either perform its specified operation or be explicitly marked prototype-only; no decorative dead buttons.

Acceptance walkthroughs must prove: no paid request without current exact consent; no fake authenticated wearable badge; switching projects does not mix evidence/serial state; only one experiment is active; missing evidence remains understandable; closing UI differs from cancelling work; copying/filtering/clearing display does not delete logs; archive verification does not imply a working circuit; full import cannot run from a browser-only preview.

## 10. Source map for the implementer

| Source | What it defines |
| --- | --- |
| `apps/desktop/src/App.tsx`, `main.tsx`, `components/TopNav.tsx` | Routes, HashRouter, shell and navigation. |
| `screens/ProjectList.tsx`, `NewProject.tsx`, `ProjectSettings.tsx` | Project entry, configuration, components and pins. |
| `screens/Workspace.tsx`, `components/workspace/ProjectStatePanel.tsx` | Workbench composition, symptom/camera/checkpoint forms. |
| `components/workspace/DiagnosisPanel.tsx`, `TestDialogs.tsx` | Context consent, results, observation start/result dialogs. |
| `components/workspace/BottomDock.tsx`, `SerialMonitor.tsx`, `EvidenceTab.tsx`, `FirmwareTab.tsx`, `TimelinePanel.tsx` | Instruments and activity. |
| `screens/CaptureInbox.tsx`, `Checkpoints.tsx`, `Settings.tsx`, `Help.tsx` | Remaining top-level screens. |
| `api/client.ts`, `hooks.ts`, `native.ts`, `serialStream.ts` | Authenticated requests, mutations/cache, native boundary and live stream lifecycle. |
| `stores/ui.ts`, `components/useDialogFocus.ts`, `Toasts.tsx`, `ErrorBoundary.tsx` | Client-only display state, dialog focus, notifications and crash recovery. |
| `styles/global.css` | Existing tokens, grid, typography and components. |
| `packages/shared-types/src/generated/`, `apps/backend/app/domain/workflow.py` | Typed API and authoritative workflow rules. |

**Handoff instruction:** implement the interface around the existing local-first workflow and contracts. Start with the task hierarchy, consent, recovery and misleading-copy fixes. Preserve historical data and service rules. Treat direct wearable integration and authenticated phone delivery as future gated work, not features to imply through a new design.
