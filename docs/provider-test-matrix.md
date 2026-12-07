# Provider and camera test matrix

Updated December 6, 2026. No paid calls were made and no credentials were inspected. Cloud capabilities are labelled experimental in Settings. A health response is connectivity evidence, not validation of diagnosis accuracy.

| Provider | Mocked transport/contracts | Actual model availability | Valid/invalid credentials | Images/visual references | Rate limit/timeout/cancel | Redaction/approval/settings changes | Live status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Offline Demo | Automated | Local deterministic fixtures | Not applicable | Does not analyze pixels | Local jobs tested | Local only | Synthetic only |
| Anthropic | Automated | Pending | Pending | Pending | Pending | Pending | Needs authorized credentials and spending cap |
| OpenAI | Automated | Pending | Pending | Pending | Pending | Pending | Needs authorized credentials and spending cap |
| Gemini | Automated | Pending | Pending | Pending | Pending | Pending | Needs authorized credentials and spending cap |

Owner must provide an explicit per-provider spending limit before live testing. Record provider/model, date, request count/cost, artifact version, anonymized result codes and contract validation. Use synthetic evidence only. Do not intentionally consume real rate limits; use bounded controlled failures where supported. Never save credentials or raw private responses in this repository.

Packaged camera checks, all pending: first permission prompt; allow; deny; previously denied; unavailable camera; capture; cancel; app quit during capture; repeat capture; file picker fallback; image quality/board confirmation; approved cloud image manifest. Record macOS and app checksum. A browser camera check is not a native WebView permission check. Photos never prove continuity or voltage.

## December 7 sprint evidence boundary

Typed actions, coordinated recovery, and synthetic Capture Inbox tests are recorded in [the sprint report](next-development-sprint.md). They do not constitute physical board, real glasses/phone transfer, paid-provider, packaged camera permission, human accessibility, or clean-Mac evidence. Existing pending matrix entries remain pending.
