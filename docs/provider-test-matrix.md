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

## Isolated owner-run live validation

No paid request was made in this round. Prepare a synthetic preview first:

```sh
.venv/bin/python scripts/live-provider-validation.py --provider openai --model OWNER_VERIFIED_MODEL --output /tmp/lkg-provider-preview.json
```

Use `anthropic` or `gemini` for the other adapters. Review the saved outbound preview, verify current model/image support and pricing in that provider's official account, and set provider-side spending controls. Credentials stay in the existing keychain/environment; never paste them into reports, command arguments or source.

Only after explicitly authorizing a finite budget and worst-case estimate, repeat with `--execute --approve-context-sha REVIEWED_DIGEST --budget-usd AUTHORIZED_USD --estimated-max-cost-usd VERIFIED_WORST_CASE_USD`. The runner independently checks a new disposable root and binds approval to provider/model/context. It caps **all provider HTTP calls at one**, including attempted repair; SDK retries are disabled. The dollar estimate is owner supplied, not an enforced billing ledger. Stop if pricing cannot be bounded within the budget. It does not use ordinary project data or send photos.

Run each valid/invalid credential, unavailable model, rate limit, timeout, cancellation, structured-output and safety case separately with its own approved limit. Mocked transport tests remain the only automated evidence for forced provider failures. Image IDs/approved real photos require a separately consented app run after the genuine-capture protocol. Record model/date/source/context digest/status and scrubbed error code; never record keys or raw account responses. No capability is certified from the preparation runner; experimental labels remain in Settings.
