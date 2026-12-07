# Physical hardware validation protocol

Status: owner-run preparation; no physical pass recorded. Use a separate validation data root or a separate macOS user account. Never run automated tests against ordinary app data. Keep independent firmware copies and a full export before ordinary dogfooding.

Record date/operator, exact source commit, app version, DMG SHA-256, macOS/architecture, physical board revision, USB adapter VID/PID/serial, data cable, power arrangement, owner-confirmed wiring, firmware commit/dirty state, libraries/toolchain and port/baud. Do not infer any Monoscribe pin or library from the demo.

## First Monoscribe session

1. Owner provides the actual firmware/project folder and confirms ESP32-S3 model, pin mapping, component models, supply and baud. Read status/diff/dependency manifests without modifying source or flashing.
2. Create a separate LastKnownGood project named Monoscribe validation. Enter confirmed records; leave unknown fields blank. Link the actual folder read-only.
3. Record expected behavior, observed behavior, recent independently performed changes and a short serial excerpt. Attach an owner-reviewed circuit photo if available.
4. Review context in Offline Demo (clearly simulated). For real reasoning use cloud only after separate budget authorization and exact context approval. Keep claims as hypotheses.
5. Perform one supported observational action, record outcome including inconclusive, mark working only if the owner actually confirms it, then checkpoint. Archive integrity is separate from electrical function.

## Repeatable cases

- **discovery:** Discover ports and record USB identity; manually select the confirmed board.
- **identification:** Compare the physical model label/owner records with the selected board profile.
- **connect:** Read a short log at the owner-confirmed baud; do not transmit commands.
- **invalid-baud:** Try an unsupported UI value and a supported but wrong value; reject invalid values and preserve understandable error/recovery.
- **busy-port:** Open the port in another monitor; app reports busy and can retry after the owner closes it.
- **unplug-reconnect:** Disconnect/reconnect the cable; record detection/reconnect times and preserved experiment obligation.
- **changed-path:** Reconnect with a changed device path; confirm stable identity or require manual reselection.
- **ambiguous:** Connect two indistinguishable devices; no automatic choice is allowed.
- **sustained:** Observe ten minutes of known-rate output if safe; record DB/log growth, evictions and persistence failures.
- **malformed:** Use an owner-approved existing test firmware/source producing malformed bytes; app stays usable. No automatic flashing.
- **sleep-wake:** Sleep/wake the Mac with monitoring active; record actual port/driver behavior.
- **shutdown:** Use Quit; verify process exit, released lock and clean shutdown marker.
- **experiment-disconnect:** Disconnect during an observational experiment; result must still be recorded or cancelled.
- **history:** Restart the app; verify session history and exported log content.
- **retention:** Use disposable validation data to cross configured rotation/retention limits; record retained sessions/bytes, never discard owner history.

Record pass/fail/pending/blocked with evidence paths, elapsed time, expected/actual behavior and software issue ID. Stop physical work if the recorded state is unclear. Never deliberately reset a device or clear input buffers while monitoring. Driver/device acquisition loss is **unknown** without an independent sequence counter/reference capture; UI evictions and persistence failures are separate measured quantities.

Run baseline connection/history first, then failure cases. Changes requiring test firmware installation are owner-controlled separate work, never performed by this application. Confirmed software defects require a regression test before closing the issue. A test fixture is not a physical board pass.
