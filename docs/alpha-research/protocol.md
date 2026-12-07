# Alpha Validation Protocol — Frozen E-Ink Display

## Research question

Can intended alpha users understand and complete LastKnownGood's controlled debugging loop, and can they explain what a checkpoint does, before more product breadth is added?

This is usability research, not a test of the participant. Do not coach unless the participant is completely blocked. Never connect participant-owned hardware or collect participant source code in this scenario.

## Participants

Recruit five adults:

- two students with Arduino or ESP32 experience;
- one beginner;
- one makerspace instructor or teaching assistant;
- one creative technologist.

Use pseudonymous codes P01–P05. Do not record names, email addresses, employer/school, precise location, API keys, private source, or raw device logs.

## Setup

1. Use a dedicated disposable research data directory.
2. Run `scripts/reset-demo.sh` before every session.
3. Confirm exactly one project named Frozen E-Ink Display exists.
4. Confirm Offline Demo Mode is selected and FAKE-ESP32 is available.
5. Start a local event file only if needed:

   ```bash
   scripts/research-session.py .research-data/sessions/P01.csv --participant P01 --event session_started
   ```

6. Keep the notes template open. Record timestamps and categorical events; do not capture screen contents or audio without separate explicit consent.

## Fixed scenario

- Board: ESP32-S3
- Component: Waveshare 7.5-inch e-ink display
- Pins: BUSY 25, RST 26, DC 27, CS 15
- Baud: 115200
- Symptom: Display freezes after first refresh.
- Serial sequence: Boot OK, init display, refresh start, then BUSY = HIGH repeatedly.
- Expected top hypothesis: BUSY pin mismatch or BUSY signal issue.
- Expected next test: verify the BUSY wire is connected to the configured GPIO while power is disconnected.

## Participant tasks

Ask the participant to:

1. Open the project.
2. Identify the current hardware state.
3. Explain what is broken.
4. Review available evidence.
5. Request a diagnosis.
6. Explain the highest-ranked hypothesis.
7. Explain why only one test is proposed.
8. Start the test.
9. Record the test outcome.
10. Mark the project working.
11. Save a checkpoint.
12. Compare the checkpoint to a modified project state.
13. Explain how they would restore the working state.

## Success thresholds

- At least four of five complete the controlled loop without developer assistance.
- At least four of five identify a change using checkpoint comparison and correctly explain recovery.
- All five identify offline diagnosis as simulated.
- All five understand cloud mode sends only approved context.
- Nobody starts simultaneous tests or believes a checkpoint automatically rewrites firmware.

## Stop conditions

Stop the session if the participant withdraws, unexpected personal/private data appears, the app could alter non-disposable data, or a hardware/electrical safety concern emerges. Record only a safe categorical stop reason.


## Next packaged five-user round

Status: preparation only; zero new participant results. Use the exact candidate checksum and existing five controlled synthetic fault scenarios. Record installation success, setup time, independent loop completion, fault-identification time, unnecessary/repeated tests, checkpoint creation, restoration interpretation, offline/cloud distinction, assistance and observed usability issues. Keep raw participant data private and use consented pseudonymous IDs in summaries.

Targets remain 4/5 independent loop completions, 4/5 correct checkpoint/comparison/recovery interpretation, 5/5 simulated-versus-cloud understanding, and no data loss or safety bypass. If comparing ordinary assistant + IDE + serial monitor, counterbalance equivalent scenarios, equalize available evidence and assistance, and record order. Synthetic dry runs are not participant sessions. Resolve demonstrated P0/P1 findings before broader distribution.
