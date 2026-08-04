# Phase 7 — Provider and Job Resilience

Status: implementation and automated verification complete  
Completed: 2026-08-04

## Goal

Make provider failures recoverable and move potentially long work out of interactive request handling without adding a cloud or distributed queue.

## Provider resilience

The Anthropic adapter now has an explicit, privacy-safe error taxonomy for missing/rejected keys, timeouts, unreachable service, rate limiting, provider outages, rejected requests, oversized context, unreadable responses, invalid contracts, and failed repair. Provider exceptions expose stable codes but never response bodies, API keys, or approved context in logs.

Configured defaults are:

| Control | Default |
| --- | ---: |
| Request timeout | 30 seconds |
| Transient retries | 2 after the initial request |
| Retry base | 250 ms exponential backoff |
| Retry-After cap | 5 seconds |
| Anthropic context budget | 60,000 characters |

HTTP 429 and 5xx responses, timeouts, and connection errors use bounded retries. `Retry-After` is honored within the cap. Async waits and HTTP requests remain cancellable. The exact-context preview displays the active character budget and disables transmission when over budget.

Every response is validated against the strict diagnosis schema and then the independent safety validator. If initial JSON/schema validation fails, the adapter makes exactly one bounded repair request; a second failure is rejected. The Settings screen can perform a real provider/model health check, while Offline Demo Mode reports local readiness without network access.

## Persisted local jobs

Migration `0003` adds a local `jobs` table. The application starts a bounded queue with two workers and a capacity of 50. Jobs persist:

- kind and project;
- `queued`, `running`, `completed`, `failed`, or `cancelled` state;
- coarse measurable progress;
- privacy-safe input references and result identifiers;
- stable failure code and safe message;
- attempt/max-attempt counters;
- cancellation and timestamps.

Supported work is diagnosis, evidence extraction, checkpoint archive creation, report export, and database integrity checking. The normal desktop paths use background jobs for the first four; integrity checks are available through the authenticated local API. Older synchronous endpoints remain for local API compatibility but are no longer the desktop's normal long-work path.

Only two workers run concurrently. A per-project/per-kind guard prevents duplicate active work, and queue capacity returns a clear 429 rather than growing without bound. User retries reuse the persisted job and stop after three total attempts. Queued jobs survive restart; jobs interrupted while running are requeued when attempts remain or failed when the bound is exhausted. App shutdown cancels active tasks into a resumable queued state rather than pretending they completed.

The desktop shows job state, progress, attempt count, safe failure reason, Cancel, and Retry. Diagnosis failures also offer “Switch to Offline Demo & retry.” Completed job results contain only entity IDs needed to refresh or download local results.

Evidence uploads used by the desktop stream to private storage and return before extraction. The persisted extraction job performs content inspection and bounded extraction in a worker thread, then updates the evidence record. Failed extraction is visible and retryable. The original synchronous extraction path remains covered for compatibility clients.

## Verification results

Final repository gate:

```text
Pure domain tests: 49 passed
Backend integration tests: 151 passed
Frontend tests: 23 passed
Rust tests: 1 passed
Ruff format/lint: passed
mypy: passed
TypeScript typecheck and ESLint: passed
Frontend production build: passed
Rust fmt/check/clippy: passed
```

Focused tests verify bounded rate-limit retry, timeout classification, one repair attempt, pre-transmission context budgeting, cancellation during backoff, health-key failure, persisted diagnosis completion, duplicate-job rejection, running cancellation, safe failure and retry, integrity jobs, background evidence extraction, and checkpoint/report jobs. Secret material is asserted absent from captured logs.

## Phase 7 checklist

- [x] Live provider health and offline readiness checks exist.
- [x] Provider requests have configurable timeouts.
- [x] Provider work and retry waits are cancellable.
- [x] Transient retries and rate-limit handling are bounded.
- [x] Provider-specific context budget is shown and enforced before transmission.
- [x] Responses receive strict schema validation and one repair attempt.
- [x] Independent deterministic safety validation remains authoritative.
- [x] Provider errors are stable, actionable, and privacy-safe.
- [x] Failed cloud jobs can switch to Offline Demo Mode and retry.
- [x] No raw sensitive context, response body, key, or launch token is logged.
- [x] Local jobs are persisted and bounded by workers, capacity, duplicate guards, and attempts.
- [x] Required job kinds and all five required states exist.
- [x] Desktop long-work paths show state, progress, Cancel, Retry, failure, and completion results.
- [x] Interrupted jobs have deterministic restart behavior.
- [x] Full repository quality gate passes.

Phase 7 is complete. Physical-network behavior against a real paid provider account remains an external integration check and is not inferred from mocked transport tests.
