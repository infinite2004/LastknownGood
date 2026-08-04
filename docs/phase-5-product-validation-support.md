# Phase 5 — Initial Product-Validation Support

Status: research kit and repeatable tooling complete; participant sessions not yet run  
Completed: 2026-08-04

## Goal

Make the existing controlled debugging workflow testable with five intended alpha users without collecting private projects, invasive behavioral telemetry, or unsupported findings.

## Deliverables

`docs/alpha-research` now contains:

- `protocol.md`: research question, participant mix, fixed scenario, tasks, thresholds, and stop conditions;
- `facilitator-guide.md`: neutral script, permitted prompts, help recording, probes, and closeout;
- `participant-consent.md`: voluntary participation and explicit data/recording boundaries;
- `session-notes-template.md`: task-level observations and comprehension checks;
- `metrics.csv`: de-identified aggregate-measurement template;
- `findings-template.md`: evidence, impact, priority, response, and verification structure;
- `prioritized-findings.md`: intentionally empty until human evidence exists.

## Repeatable scenario reset

`scripts/reset-demo.sh` uses `.research-data` by default and replaces only the named Frozen E-Ink Display demo. It:

1. acquires the normal single-instance lock;
2. verifies/migrates the research database;
3. removes existing demo rows and its generated project directory;
4. preserves every non-demo project;
5. reseeds board profiles and the documented project, component, pins, symptom, evidence, timeline, firmware, and serial sequence;
6. releases all database and lock resources.

The backend acceptance test modifies the scenario, creates a separate participant project, resets again, compares the normalized scenario snapshots, confirms exactly one demo remains, and confirms the participant project remains.

The reset command was also executed three consecutive times against `.research-data`; each returned the same project identity and documented initial state without error.

## Privacy-safe measurement

`scripts/research-session.py` is an optional facilitator-controlled event recorder. It accepts only a pseudonymous participant code, one predefined workflow event, UTC timestamp, and an 80-character categorical value. It does not instrument the product, record clicks, capture content, call a network service, or accept free-form source/log data. The ignored `.research-data/sessions` area is the recommended output location.

Predefined events cover task stages, help requests, experiment/checkpoint completion, checkpoint comparison, offline/cloud mode selection, major safe error categories, skipped tasks, and session completion. Stage timestamps support elapsed-time calculation without screen recording.

## Verification results

```text
Demo reset unit/integration acceptance: 1 passed
Reset CLI: three consecutive successful runs
Research event CLI: session_started and offline_demo records written successfully
Privacy check: output contained only code, predefined event, UTC timestamp, and categorical value
```

## Phase 5 checklist

- [x] Complete required research folder exists.
- [x] Five-participant profile and fixed scenario are documented.
- [x] All thirteen participant tasks are documented.
- [x] Primary and secondary success thresholds are documented.
- [x] Consent and data-handling boundaries are explicit.
- [x] Facilitator prompts avoid coaching.
- [x] Notes, metrics, and findings templates are ready.
- [x] Demo reset is safe, targeted, repeatable, and tested.
- [x] Non-demo projects survive reset.
- [x] Measurement is local, facilitator-controlled, categorical, and de-identified.
- [x] Product-level invasive behavioral tracking was not added.
- [ ] Five participant sessions recruited and completed.
- [ ] Metrics aggregated and findings prioritized from human evidence.

The unchecked human-research work cannot be completed or claimed by automated repository execution.

