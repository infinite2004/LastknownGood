# Serial hardware matrix

No physical-device row has been executed yet. Record evidence; do not replace `pending` with `pass` without the named hardware and test Mac.

| Board | macOS | CPU | Cable/adapter | Port metadata | Baud | Connect | Disconnect | Changed-path reconnect | Sleep/wake | High volume | Shutdown | Notes |
|---|---|---|---|---|---:|---|---|---|---|---|---|---|
| ESP32 | pending | pending | pending | pending | 115200 | pending | pending | pending | pending | pending | pending | — |
| ESP32-S3 | pending | pending | pending | pending | 115200 | pending | pending | pending | pending | pending | pending | — |
| Arduino Uno | pending | pending | pending | pending | 9600 | pending | pending | pending | pending | pending | pending | — |
| Arduino Nano | pending | pending | pending | pending | 9600 | pending | pending | pending | pending | pending | pending | — |

## Simulated acceptance — Dec 26, 2026 (Mac mini; no physical device opened)

- Launch with isolated data and mock AI; explicitly choose the labeled simulated FAKE-ESP32 port and 115200 baud. The saved/default physical port is never preselected. The controls show the backend's current device, transport, and baud; only the pump owns bounded automatic recovery while it is active.
- Automated adapter fixtures distinguish busy, absent, and ambiguous device identities. Recovery may reopen only the one matching saved serial number and available VID/PID; a matching path/product alone is insufficient. If identity is missing or ambiguous, the operator must choose a port explicitly. A manual reconnect cannot race the active loop or reopen a deliberately disconnected session.
- Production UI: live boot lines, pause display (acquisition count still increased), resume with buffered lines, filter, disconnect and retained session history. Clear display changes only the display; the history returned after reload. Explicit reconnect via selecting the simulated port creates a new session; only the current/latest session is displayed. File export from a view filtered to one line produced the full 15-line retained closed session. After backend restart, both previous sessions remained closed, and another project had no lines or sessions. Three simulated sessions ended closed.
- The simulated result does not establish physical USB adapter behavior, reset-line behavior, sleep/wake, hot-unplug, or actual serial-number reliability. The physical rows above remain pending.
