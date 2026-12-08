# Hardware test matrix

Updated December 6, 2026. Automated fake-adapter tests are separate from these physical tests. No physical hardware was used during this implementation.

| Device | Identify/connect/log | Unplug/replug and changed path | Ambiguous matching devices | Busy/permission/malformed bytes | Sustained output/bounds | Sleep/wake/shutdown/active experiment | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ESP32 | Pending | Pending | Pending | Pending | Pending | Pending | Hardware unavailable |
| ESP32-S3 | Pending | Pending | Pending | Pending | Pending | Pending | Hardware unavailable |
| Arduino Uno | Pending | Pending | Pending | Pending | Pending | Pending | Hardware unavailable |
| Arduino Nano | Pending | Pending | Pending | Pending | Pending | Pending | Hardware unavailable |

Record app version/checksum, macOS version, board/USB adapter identity, cable, port, baud, duration/output rate, measured DB/log growth, disconnect/reconnect times and outcome. Repeat with two indistinguishable devices and require manual selection. Verify opening a monitor does not deliberately pulse reset or clear device input; driver behavior remains platform-specific.

For each board, complete symptom → evidence → diagnosis → one reversible test → result → working → checkpoint → restart. Disconnect during the test and confirm its result obligation remains intact. Export logs to compare persisted acquisition with display losses. The app reports measured WebSocket evictions and persistence failures; device/driver acquisition loss remains unknown without an independent reference counter.

Existing detailed protocol: [serial-hardware-matrix.md](serial-hardware-matrix.md).

## December 7 sprint evidence boundary

Typed actions, coordinated recovery, and synthetic Capture Inbox tests are recorded in [the sprint report](next-development-sprint.md). They do not constitute physical board, real glasses/phone transfer, paid-provider, packaged camera permission, human accessibility, or clean-Mac evidence. Existing pending matrix entries remain pending.

The expanded [physical protocol](validation/hardware/protocol.md), four board-specific records and empty results ledger are ready. ESP32-S3/Monoscribe is the first priority. Actual folder, board, wiring and firmware remain owner-confirmation blockers; demo pins must never be substituted.
