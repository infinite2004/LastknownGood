# Native usability and accessibility validation

Automated focus/component tests verify modal entry focus, Tab/Shift-Tab containment, Escape and trigger-focus restoration. Evidence links select the existing Evidence tab; missing local previews produce a recoverable message. These checks do not replace human VoiceOver, native camera or visual review.

Use only an independently verified disposable native test root. Never launch an ordinary app through inspection tools. Record exact app/source/checksum, OS, viewport, keyboard/VoiceOver settings and operator. The supervised harness verifies source provenance before mutations; normal UI-command quit and forced termination remain separate results.

| Flow | Check | Current evidence |
| --- | --- | --- |
| First run/project creation | Understand simulated mode, create and configure project | Human native pending |
| Configuration | Pins/components, validation and native folder picker | API/component tests; human native pending |
| Main workspace | State, symptom, evidence, ranked explanations, one action, active experiment, checkpoint obvious | Native screenshot review pending |
| Evidence/inbox | Choose/drop, review, attach, errors and keyboard focus | Synthetic tests; genuine transfers pending |
| Cloud approval | Exact provider/model/context/images; cancel and stale approval | Mock/API checks; live/native pending |
| Experiment | Risk text, caution confirmation, completion and prior inconclusive result | API/component tests; human native pending |
| Checkpoint/recovery | Integrity versus physical working state; preview/extraction/full import | Synthetic native harness; cross-Mac pending |
| Settings/support | Offline/cloud labels, key management, diagnostics export | Human native pending |
| Small window/accessibility | No inaccessible clipped actions; tab order, labels, VoiceOver dialogs | Full audit pending |
| Camera | All permission/device states | [Camera matrix](camera-validation.md) pending |

Record screenshots by numbered step only after seeing the correct isolated window. Record failures with reproduction/severity and regressions. No screenshots or human outcomes are fabricated. Product Design audit capture limitations and any actual observed findings are appended to the release audit.

## Capture-tool limitation observed in this round

Native inventory succeeded, but selecting an already-running Arduino IDE through computer use failed with `unknown or expired node_repl continuation` after a tool timeout. No accepted screenshot was captured, no UI audit findings are inferred from it, and no ordinary LastKnownGood instance was launched through that tool. The screenshot audit is blocked by the capture tool. Automated component/focus and supervised native lifecycle results remain separate evidence; owner visual/keyboard/VoiceOver/camera work is pending.
