# Phase 6 — Evidence Extraction and Diagnosis Transparency

Status: implementation and automated verification complete; provider resilience remains Phase 7  
Completed: 2026-08-04

## Goal

Make uploaded evidence useful to diagnosis without trusting filenames, exposing entire projects, silently transmitting private state, or presenting deterministic demo output as cloud analysis.

## Evidence pipeline

Uploads are streamed in bounded chunks to an owner-only staging file. While streaming, the backend computes SHA-256 and stops at the configured 10 MB limit. It then detects content, validates the extension against the detected type, extracts only a bounded representation, and atomically moves the completed file into the project evidence directory. A database failure removes the moved file; an extraction or validation failure removes the staging file.

Supported extracted formats are plain text, logs/compiler output, Markdown, JSON, CSV, YAML, firmware diffs, and PDFs. PNG, JPEG, and GIF files are stored locally and expose dimensions, but their bytes are not inserted into the text diagnosis context. ZIP archives, unsupported binary data, invalid UTF-8, encrypted/malformed PDFs, symlink collisions, traversal names, and content-extension mismatches are rejected.

Defaults match the alpha specification:

| Limit | Default |
| --- | ---: |
| Evidence file | 10 MB |
| Extracted text per item | 12,000 characters |
| Serial excerpt | 200 lines |
| PDF extraction | 20 pages |

Extraction metadata discloses original bytes, original/extracted characters and lines where applicable, pages read, configured limits, detected and claimed MIME types, validated extension, truncation state, and truncation reason. Duplicate content in one project is rejected by checksum. Stored files are mode `0600`; project evidence directories are mode `0700`.

Evidence is retained locally until the user removes the evidence or its project. Removing evidence removes its in-scope local file. There is no hidden upload, automatic cloud synchronization, or automatic evidence expiry.

## Image handling

The evidence grid fetches local image thumbnails through the authenticated loopback API. A direct unauthenticated URL cannot read them. Images can be included or removed by item in the diagnosis-context chooser. Cloud modes attach up to four selected images totaling at most 10 MB as multimodal input; the preview discloses each attachment, the combined byte size, and binds file checksums into the approval digest. Offline Demo retains images locally but clearly states that it does not inspect their pixels.

## Exact context review

Every diagnosis begins with a server-built preview containing the exact structured context, included and excluded evidence, exclusion reasons, serial inclusion state and line count, redaction count, character/token estimate, provider/model, transmission state, and SHA-256 preview digest. The user can:

- remove or restore individual eligible evidence;
- remove the serial excerpt;
- expand the exact JSON context;
- cancel without creating a diagnosis;
- explicitly approve a cloud request, including the listed image attachments.

Cloud execution requires both approval and a digest matching a newly rebuilt server context. A changed selection or state invalidates the preview instead of sending different content. The persisted diagnosis context is the same canonical object that was previewed. Offline execution requires no key, performs no transmission, and is labeled “Offline Demo Mode — simulated” in both the preview and result.

## Explicit diagnosis modes

Settings now provides two named radio choices:

- **Offline Demo Mode — simulated** uses the deterministic mock provider and never transmits context.
- **Anthropic Cloud Mode** displays provider/model and key readiness, then requires exact preview and per-request approval.

The selected non-secret mode is atomically persisted in `settings/preferences.json` with mode `0600`. `LKG_AI_PROVIDER` remains an explicit deployment override. API keys remain in the OS keychain or environment and never enter this file.

Actual provider connectivity checks, cancellation, timeouts, retries, rate-limit handling, and context budgeting are intentionally Phase 7 work; the current “ready” state is configuration readiness, not a live network claim.

## Verification results

Final repository gate:

```text
Pure domain tests: 49 passed
Backend integration tests: 138 passed
Frontend tests: 23 passed
Rust tests: 1 passed
Ruff format/lint: passed
mypy: passed
TypeScript typecheck and ESLint: passed
Frontend production build: passed
Rust fmt/check/clippy: passed
```

The 25 focused backend tests cover migration, supported formats, MIME sniffing, extension validation, configured truncation, PDF page limiting, image metadata and authenticated retrieval, archive/binary/malformed rejection, streaming size enforcement, symlink/traversal handling, duplicate cleanup, redaction, evidence and serial exclusion, exact-context persistence, cloud approval/digest enforcement, explicit settings modes, private persistence, restart loading, and environment override behavior.

## Phase 6 checklist

- [x] Required text/document formats are extracted locally and bounded.
- [x] File size, character, serial-line, and PDF-page defaults match the specification.
- [x] MIME detection is content based and extensions are validated.
- [x] Traversal, unsafe names, symlink collisions, archives, unsupported binaries, and malformed PDFs are handled safely.
- [x] Partial uploads and database-failed file writes are cleaned up.
- [x] Checksums and practical per-project duplicate detection are implemented.
- [x] Truncation and extraction metadata are visible.
- [x] Images remain local, have authenticated thumbnails, and are never automatically transmitted.
- [x] Exact included/excluded/redacted context is reviewable before diagnosis.
- [x] Evidence and serial excerpts can be removed before execution.
- [x] Cloud execution requires explicit approval and matching preview digest.
- [x] Offline results are unmistakably labeled simulated.
- [x] Offline/cloud mode is explicit and privately persistent.
- [x] Evidence security and full repository quality gates pass.
- [ ] Live provider health, cancellation, retry, rate-limit recovery, and context budgets (Phase 7).
- [ ] Persisted bounded background jobs (Phase 7).

Phase 6 is complete within its defined boundary. The unchecked items are not claimed and are the next phase.
