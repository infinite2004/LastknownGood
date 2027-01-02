# Packaged camera validation

Status: pending native permission/device tests. Browser mocks and file-based Capture Inbox tests do not establish macOS camera behavior.

Record app/source/checksum, macOS version, camera model, prior TCC permission state and operator. Use a separate macOS user for clean permission states; do not silently reset the owner's permissions.

| Native state | Expected behavior | Observed |
| --- | --- | --- |
| Not requested | User explicitly selects Use camera before prompting | Pending |
| Granted | Preview appears; capture creates a reviewable local photo | Pending |
| Denied | Understandable error and file chooser fallback | Pending |
| Revoked | Reopen/request reports access error, preserves entered symptom | Pending |
| Unavailable/busy | Recoverable error; file upload remains usable | Pending |
| Cancelled | Tracks stop; no photo attached or uploaded | Pending |
| Late permission response | Closing form stops any late-resolving stream | Automated component test only; native pending |

Check keyboard/focus, camera indicator after cancel, orientation, quality guidance, photo removal and exact cloud context approval. Do not perform a paid request without a separately authorized budget. Never claim electrical safety from a camera view.
