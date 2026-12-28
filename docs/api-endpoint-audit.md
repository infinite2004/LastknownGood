# API endpoint and native interface audit

Generated from actual mounted application + OpenAPI, version `0.1.0-alpha.5`. Run `.venv/bin/python scripts/audit-endpoints.py --check` for drift.

## Boundaries and coverage method

All private operations use the single-owner per-launch middleware; there is no multi-tenant account model. OpenAPI now advertises Bearer security; health is minimal/public. WebSockets are separately inventoried. CORS OPTIONS is middleware-only, origin-restricted preflight, not a private data operation. Framework docs/OpenAPI endpoints are authenticated too.

Direct test references and frontend literals are conservative static evidence, not execution/branch coverage. Generated TS clients expose all OpenAPI operations but are not counted as active UI callers. Paths assembled dynamically can be missed; missing matches are review items, not proof an endpoint is unused. Expected errors list handler literals plus shared validation/service errors; service-level errors are not exhaustively inferred.

Deprecated restore-dry-run retains legacy extraction behavior; only generated-client/tests reference it directly. Use canonical read-only restore-preview and separately approved restore-extract. Full application import remains a native/offline operation under the instance lock, not an HTTP endpoint.

Diagnosis sync/regenerate/jobs share orchestration. The UI prefers jobs. Cloud request receipts consume request IDs before I/O; interrupted cloud work cannot auto-retry. Explicit evidence deletion retains tombstones/IDs/checksums; content is gone (410) and current context excludes it. Import source labels remain unverified claims.

Inventory: **108 HTTP-method/WebSocket operations**, **9 native commands**. No duplicate mounted method/path pairs found.

## GET `/api/v1/boards`

- Handler: `app.api.routes.health.list_boards` (`apps/backend/app/api/routes/health.py`).
- Request schema / limits: `{"body":{},"parameters":[]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"items":{"$ref":"#/components/schemas/BoardProfileOut"},"title":"Response List Boards Api V1 Boards Get","type":"array"}}},"description":"Successful Response"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Supported board catalogue/global readiness; no project mutation. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: No filesystem mutation; no network.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_api_projects.py`, `apps/backend/tests/test_assistant_conversations.py`, `apps/backend/tests/test_assistant_diagnosis_review.py`, `apps/backend/tests/test_assistant_outbound_candidate.py`, `apps/backend/tests/test_auth_boundary.py`, `apps/backend/tests/test_e2e_happy_path.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Keep health minimal/public; catalogue is authenticated.

## GET `/api/v1/capture-inbox/items`

- Handler: `app.api.routes.capture.list_captures` (`apps/backend/app/api/routes/capture.py`).
- Request schema / limits: `{"body":{},"parameters":[]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"items":{"$ref":"#/components/schemas/CaptureItemOut"},"title":"Response List Captures Api V1 Capture Inbox Items Get","type":"array"}}},"description":"Successful Response"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Inbox record ownership and explicit project/symptom/experiment checks; claimed source is never authenticated identity. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Local JPEG/PNG normalization/private artifacts/preferences/folder watcher; no cloud upload from import.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/screens/CaptureInbox.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_capture_inbox.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Authenticated wearable provenance is reserved/unavailable until physical SDK capture and scoped bridge are independently demonstrated.

## POST `/api/v1/capture-inbox/items`

- Handler: `app.api.routes.capture.import_capture` (`apps/backend/app/api/routes/capture.py`).
- Request schema / limits: `{"body":{"content":{"multipart/form-data":{"schema":{"$ref":"#/components/schemas/Body_import_capture_api_v1_capture_inbox_items_post"}}},"required":true},"parameters":[]}`.
- Response schema: `{"201":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/CaptureItemOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Inbox record ownership and explicit project/symptom/experiment checks; claimed source is never authenticated identity. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Private bounded normalization/dedup/quota; explicit attachment reuses Evidence; watcher opt-in.
- Filesystem/network: Local JPEG/PNG normalization/private artifacts/preferences/folder watcher; no cloud upload from import.
- Expected errors: 201, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/screens/CaptureInbox.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_capture_inbox.py`, `apps/backend/tests/test_downloads_and_provenance.py`, `apps/backend/tests/test_snapshot_producers.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Authenticated wearable provenance is reserved/unavailable until physical SDK capture and scoped bridge are independently demonstrated.

## DELETE `/api/v1/capture-inbox/items/{item_id}`

- Handler: `app.api.routes.capture.remove_capture` (`apps/backend/app/api/routes/capture.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"item_id","required":true,"schema":{"title":"Item Id","type":"integer"}}]}`.
- Response schema: `{"204":{"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Inbox record ownership and explicit project/symptom/experiment checks; claimed source is never authenticated identity. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Private bounded normalization/dedup/quota; explicit attachment reuses Evidence; watcher opt-in.
- Filesystem/network: Local JPEG/PNG normalization/private artifacts/preferences/folder watcher; no cloud upload from import.
- Expected errors: 204, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/screens/CaptureInbox.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_capture_inbox.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Authenticated wearable provenance is reserved/unavailable until physical SDK capture and scoped bridge are independently demonstrated.

## POST `/api/v1/capture-inbox/items/{item_id}/attach`

- Handler: `app.api.routes.capture.attach` (`apps/backend/app/api/routes/capture.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/CaptureAttachRequest"}}},"required":true},"parameters":[{"in":"path","name":"item_id","required":true,"schema":{"title":"Item Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/EvidenceOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Inbox record ownership and explicit project/symptom/experiment checks; claimed source is never authenticated identity. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Private bounded normalization/dedup/quota; explicit attachment reuses Evidence; watcher opt-in.
- Filesystem/network: Local JPEG/PNG normalization/private artifacts/preferences/folder watcher; no cloud upload from import.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/screens/CaptureInbox.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_capture_inbox.py`, `apps/backend/tests/test_downloads_and_provenance.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Authenticated wearable provenance is reserved/unavailable until physical SDK capture and scoped bridge are independently demonstrated.

## GET `/api/v1/capture-inbox/items/{item_id}/content`

- Handler: `app.api.routes.capture.capture_content` (`apps/backend/app/api/routes/capture.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"item_id","required":true,"schema":{"title":"Item Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Inbox record ownership and explicit project/symptom/experiment checks; claimed source is never authenticated identity. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Local JPEG/PNG normalization/private artifacts/preferences/folder watcher; no cloud upload from import.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/screens/CaptureInbox.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_capture_inbox.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Authenticated wearable provenance is reserved/unavailable until physical SDK capture and scoped bridge are independently demonstrated.

## POST `/api/v1/capture-inbox/retry-watch`

- Handler: `app.api.routes.capture.retry_watcher` (`apps/backend/app/api/routes/capture.py`).
- Request schema / limits: `{"body":{},"parameters":[]}`.
- Response schema: `{"204":{"description":"Successful Response"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Inbox record ownership and explicit project/symptom/experiment checks; claimed source is never authenticated identity. Observed handler checks: `delegated/global`.
- Transaction: No injected ORM transaction; service-managed boundaries as noted.
- Side effects: Private bounded normalization/dedup/quota; explicit attachment reuses Evidence; watcher opt-in.
- Filesystem/network: Local JPEG/PNG normalization/private artifacts/preferences/folder watcher; no cloud upload from import.
- Expected errors: 204, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/screens/CaptureInbox.tsx`.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Authenticated wearable provenance is reserved/unavailable until physical SDK capture and scoped bridge are independently demonstrated.

## PUT `/api/v1/capture-inbox/settings`

- Handler: `app.api.routes.capture.capture_settings` (`apps/backend/app/api/routes/capture.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/CaptureSettingsUpdate"}}},"required":true},"parameters":[]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"additionalProperties":true,"title":"Response Capture Settings Api V1 Capture Inbox Settings Put","type":"object"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Inbox record ownership and explicit project/symptom/experiment checks; claimed source is never authenticated identity. Observed handler checks: `validate_watch_path(payload.watch_path`.
- Transaction: No injected ORM transaction; service-managed boundaries as noted.
- Side effects: Private bounded normalization/dedup/quota; explicit attachment reuses Evidence; watcher opt-in.
- Filesystem/network: Local JPEG/PNG normalization/private artifacts/preferences/folder watcher; no cloud upload from import.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/screens/CaptureInbox.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_capture_inbox.py`, `apps/backend/tests/test_downloads_and_provenance.py`, `apps/backend/tests/test_snapshot_producers.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Authenticated wearable provenance is reserved/unavailable until physical SDK capture and scoped bridge are independently demonstrated.

## GET `/api/v1/capture-inbox/status`

- Handler: `app.api.routes.capture.capture_status` (`apps/backend/app/api/routes/capture.py`).
- Request schema / limits: `{"body":{},"parameters":[]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"additionalProperties":true,"title":"Response Capture Status Api V1 Capture Inbox Status Get","type":"object"}}},"description":"Successful Response"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Inbox record ownership and explicit project/symptom/experiment checks; claimed source is never authenticated identity. Observed handler checks: `delegated/global`.
- Transaction: No injected ORM transaction; service-managed boundaries as noted.
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Local JPEG/PNG normalization/private artifacts/preferences/folder watcher; no cloud upload from import.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/screens/CaptureInbox.tsx`.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Authenticated wearable provenance is reserved/unavailable until physical SDK capture and scoped bridge are independently demonstrated.

## POST `/api/v1/checkpoints/compare`

- Handler: `app.api.routes.checkpoints.compare_checkpoints` (`apps/backend/app/api/routes/checkpoints.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/CheckpointCompareRequest"}}},"required":true},"parameters":[]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"additionalProperties":true,"title":"Response Compare Checkpoints Api V1 Checkpoints Compare Post","type":"object"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated owner's checkpoint/report/project IDs; comparisons may intentionally span own projects. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Checkpoint/report/jobs or coordinated full-data snapshots; some download/export routes have no ORM dependency.
- Filesystem/network: Private staged artifacts/download copies; extraction only into approved empty destination; full import is native/offline, not HTTP.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_checkpoints_and_reports.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Prefer restore-preview/restore-extract. Deprecated restore-dry-run is legacy extraction, retained for generated-client/tests; downloads pin verified bytes.

## GET `/api/v1/checkpoints/{checkpoint_id}`

- Handler: `app.api.routes.checkpoints.get_checkpoint` (`apps/backend/app/api/routes/checkpoints.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"checkpoint_id","required":true,"schema":{"title":"Checkpoint Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/CheckpointOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated owner's checkpoint/report/project IDs; comparisons may intentionally span own projects. Observed handler checks: `db.get(Checkpoint`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Private staged artifacts/download copies; extraction only into approved empty destination; full import is native/offline, not HTTP.
- Expected errors: 404, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: No exact active literal found; compatibility/native/dynamic review required.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Prefer restore-preview/restore-extract. Deprecated restore-dry-run is legacy extraction, retained for generated-client/tests; downloads pin verified bytes.

## GET `/api/v1/checkpoints/{checkpoint_id}/download`

- Handler: `app.api.routes.checkpoints.download_checkpoint` (`apps/backend/app/api/routes/checkpoints.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"checkpoint_id","required":true,"schema":{"title":"Checkpoint Id","type":"integer"}},{"in":"query","name":"expected_sha256","required":false,"schema":{"anyOf":[{"pattern":"^[a-f0-9]{64}$","type":"string"},{"type":"null"}],"title":"Expected Sha256"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated owner's checkpoint/report/project IDs; comparisons may intentionally span own projects. Observed handler checks: `db.get(Checkpoint`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Private staged artifacts/download copies; extraction only into approved empty destination; full import is native/offline, not HTTP.
- Expected errors: 404, 409, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/screens/Checkpoints.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_checkpoints_and_reports.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Prefer restore-preview/restore-extract. Deprecated restore-dry-run is legacy extraction, retained for generated-client/tests; downloads pin verified bytes.

## POST `/api/v1/checkpoints/{checkpoint_id}/restore-dry-run`

- Handler: `app.api.routes.checkpoints.restore_checkpoint_dry_run` (`apps/backend/app/api/routes/checkpoints.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/CheckpointRestoreDryRunRequest"}}},"required":true},"parameters":[{"in":"path","name":"checkpoint_id","required":true,"schema":{"title":"Checkpoint Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"additionalProperties":true,"title":"Response Restore Checkpoint Dry Run Api V1 Checkpoints  Checkpoint Id  Restore Dry Run Post","type":"object"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated owner's checkpoint/report/project IDs; comparisons may intentionally span own projects. Observed handler checks: `db.get(Checkpoint`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Checkpoint/report/jobs or coordinated full-data snapshots; some download/export routes have no ORM dependency.
- Filesystem/network: Private staged artifacts/download copies; extraction only into approved empty destination; full import is native/offline, not HTTP.
- Expected errors: 404, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: No exact active literal found; compatibility/native/dynamic review required.
- Existing direct test call sites: `apps/backend/tests/test_checkpoints_and_reports.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Prefer restore-preview/restore-extract. Deprecated restore-dry-run is legacy extraction, retained for generated-client/tests; downloads pin verified bytes. **Deprecated compatibility operation.**

## POST `/api/v1/checkpoints/{checkpoint_id}/restore-extract`

- Handler: `app.api.routes.checkpoints.checkpoint_restore_extract` (`apps/backend/app/api/routes/checkpoints.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/CheckpointExtractRequest"}}},"required":true},"parameters":[{"in":"path","name":"checkpoint_id","required":true,"schema":{"title":"Checkpoint Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"additionalProperties":true,"title":"Response Checkpoint Restore Extract Api V1 Checkpoints  Checkpoint Id  Restore Extract Post","type":"object"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated owner's checkpoint/report/project IDs; comparisons may intentionally span own projects. Observed handler checks: `db.get(Checkpoint`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Checkpoint/report/jobs or coordinated full-data snapshots; some download/export routes have no ORM dependency.
- Filesystem/network: Private staged artifacts/download copies; extraction only into approved empty destination; full import is native/offline, not HTTP.
- Expected errors: 404, 409, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/screens/Checkpoints.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_checkpoints_and_reports.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Prefer restore-preview/restore-extract. Deprecated restore-dry-run is legacy extraction, retained for generated-client/tests; downloads pin verified bytes.

## POST `/api/v1/checkpoints/{checkpoint_id}/restore-preview`

- Handler: `app.api.routes.checkpoints.checkpoint_restore_preview` (`apps/backend/app/api/routes/checkpoints.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/CheckpointRestoreDryRunRequest"}}},"required":true},"parameters":[{"in":"path","name":"checkpoint_id","required":true,"schema":{"title":"Checkpoint Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"additionalProperties":true,"title":"Response Checkpoint Restore Preview Api V1 Checkpoints  Checkpoint Id  Restore Preview Post","type":"object"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated owner's checkpoint/report/project IDs; comparisons may intentionally span own projects. Observed handler checks: `db.get(Checkpoint`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Checkpoint/report/jobs or coordinated full-data snapshots; some download/export routes have no ORM dependency.
- Filesystem/network: Private staged artifacts/download copies; extraction only into approved empty destination; full import is native/offline, not HTTP.
- Expected errors: 404, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/screens/Checkpoints.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_checkpoints_and_reports.py`, `apps/backend/tests/test_recovery_boundaries.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Prefer restore-preview/restore-extract. Deprecated restore-dry-run is legacy extraction, retained for generated-client/tests; downloads pin verified bytes.

## DELETE `/api/v1/components/{component_id}`

- Handler: `app.api.routes.hardware.delete_component` (`apps/backend/app/api/routes/hardware.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"component_id","required":true,"schema":{"title":"Component Id","type":"integer"}}]}`.
- Response schema: `{"204":{"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Owned project/component/pin lookups; pin-component links must belong to the same project. Observed handler checks: `db.get(Component`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Configuration/revision/timeline writes on mutations.
- Filesystem/network: No external network or device control.
- Expected errors: 204, 404, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_project_revision_integrity.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Preserve cross-project relationship checks and stale-proposal invalidation.

## PATCH `/api/v1/components/{component_id}`

- Handler: `app.api.routes.hardware.update_component` (`apps/backend/app/api/routes/hardware.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ComponentUpdate"}}},"required":true},"parameters":[{"in":"path","name":"component_id","required":true,"schema":{"title":"Component Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ComponentOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Owned project/component/pin lookups; pin-component links must belong to the same project. Observed handler checks: `db.get(Component`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Configuration/revision/timeline writes on mutations.
- Filesystem/network: No external network or device control.
- Expected errors: 404, 422, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_project_revision_integrity.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Preserve cross-project relationship checks and stale-proposal invalidation.

## POST `/api/v1/data-exports`

- Handler: `app.api.routes.checkpoints.create_full_data_export` (`apps/backend/app/api/routes/checkpoints.py`).
- Request schema / limits: `{"body":{},"parameters":[]}`.
- Response schema: `{"201":{"content":{"application/json":{"schema":{"additionalProperties":true,"title":"Response Create Full Data Export Api V1 Data Exports Post","type":"object"}}},"description":"Successful Response"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated owner's checkpoint/report/project IDs; comparisons may intentionally span own projects. Observed handler checks: `delegated/global`.
- Transaction: No injected ORM transaction; service-managed boundaries as noted.
- Side effects: Checkpoint/report/jobs or coordinated full-data snapshots; some download/export routes have no ORM dependency.
- Filesystem/network: Private staged artifacts/download copies; extraction only into approved empty destination; full import is native/offline, not HTTP.
- Expected errors: 201, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: No exact active literal found; compatibility/native/dynamic review required.
- Existing direct test call sites: `apps/backend/tests/test_snapshot_producers.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Prefer restore-preview/restore-extract. Deprecated restore-dry-run is legacy extraction, retained for generated-client/tests; downloads pin verified bytes.

## GET `/api/v1/data-exports/{filename}/download`

- Handler: `app.api.routes.checkpoints.download_full_data_export` (`apps/backend/app/api/routes/checkpoints.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"filename","required":true,"schema":{"title":"Filename","type":"string"}},{"in":"query","name":"expected_sha256","required":false,"schema":{"anyOf":[{"pattern":"^[a-f0-9]{64}$","type":"string"},{"type":"null"}],"title":"Expected Sha256"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated owner's checkpoint/report/project IDs; comparisons may intentionally span own projects. Observed handler checks: `delegated/global`.
- Transaction: No injected ORM transaction; service-managed boundaries as noted.
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Private staged artifacts/download copies; extraction only into approved empty destination; full import is native/offline, not HTTP.
- Expected errors: 400, 404, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: No exact active literal found; compatibility/native/dynamic review required.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Prefer restore-preview/restore-extract. Deprecated restore-dry-run is legacy extraction, retained for generated-client/tests; downloads pin verified bytes.

## GET `/api/v1/devices/serial-ports`

- Handler: `app.api.routes.serial.list_serial_ports` (`apps/backend/app/api/routes/serial.py`).
- Request schema / limits: `{"body":{},"parameters":[]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"items":{"$ref":"#/components/schemas/SerialPortInfo"},"title":"Response List Serial Ports Api V1 Devices Serial Ports Get","type":"array"}}},"description":"Successful Response"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Active project required for project routes/WS; session-ID routes read authenticated owner's retained session. Observed handler checks: `delegated/global`.
- Transaction: No injected ORM transaction; service-managed boundaries as noted.
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Explicit device selection opens read-only serial; private rotating logs/export; no remote network (local WS only).
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_serial.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Physical adapter reset/unplug/sleep behavior remains owner validation; no deliberate reset/buffer clear.

## GET `/api/v1/diagnoses/{diagnosis_id}`

- Handler: `app.api.routes.diagnosis.get_diagnosis` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"diagnosis_id","required":true,"schema":{"title":"Diagnosis Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/DiagnosisOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `db.get(Diagnosis`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 404, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: No exact active literal found; compatibility/native/dynamic review required.
- Existing direct test call sites: `apps/backend/tests/test_assistant_frozen_submission.py`, `apps/backend/tests/test_evidence_extraction_and_preview.py`, `apps/backend/tests/test_hypothesis_grounding.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## POST `/api/v1/diagnoses/{diagnosis_id}/regenerate`

- Handler: `app.api.routes.diagnosis.regenerate_diagnosis` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"anyOf":[{"$ref":"#/components/schemas/DiagnosisRequest"},{"type":"null"}],"title":"Payload"}}}},"parameters":[{"in":"path","name":"diagnosis_id","required":true,"schema":{"title":"Diagnosis Id","type":"integer"}}]}`.
- Response schema: `{"201":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/DiagnosisOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `db.get(Diagnosis`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Shared diagnosis orchestration; exact cloud consent, revision/image/fingerprint checks, single-flight and durable request receipts; tombstones retain historical IDs.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 201, 404, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: No exact active literal found; compatibility/native/dynamic review required.
- Existing direct test call sites: `apps/backend/tests/test_diagnosis_request_receipts.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## POST `/api/v1/diagnostics`

- Handler: `app.api.routes.checkpoints.create_diagnostics` (`apps/backend/app/api/routes/checkpoints.py`).
- Request schema / limits: `{"body":{},"parameters":[]}`.
- Response schema: `{"201":{"content":{"application/json":{"schema":{"additionalProperties":true,"title":"Response Create Diagnostics Api V1 Diagnostics Post","type":"object"}}},"description":"Successful Response"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated owner's checkpoint/report/project IDs; comparisons may intentionally span own projects. Observed handler checks: `delegated/global`.
- Transaction: No injected ORM transaction; service-managed boundaries as noted.
- Side effects: Checkpoint/report/jobs or coordinated full-data snapshots; some download/export routes have no ORM dependency.
- Filesystem/network: Private staged artifacts/download copies; extraction only into approved empty destination; full import is native/offline, not HTTP.
- Expected errors: 201, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: No exact active literal found; compatibility/native/dynamic review required.
- Existing direct test call sites: `apps/backend/tests/test_diagnostics.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Prefer restore-preview/restore-extract. Deprecated restore-dry-run is legacy extraction, retained for generated-client/tests; downloads pin verified bytes.

## GET `/api/v1/diagnostics/{filename}/download`

- Handler: `app.api.routes.checkpoints.download_diagnostics` (`apps/backend/app/api/routes/checkpoints.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"filename","required":true,"schema":{"title":"Filename","type":"string"}},{"in":"query","name":"expected_sha256","required":false,"schema":{"anyOf":[{"pattern":"^[a-f0-9]{64}$","type":"string"},{"type":"null"}],"title":"Expected Sha256"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated owner's checkpoint/report/project IDs; comparisons may intentionally span own projects. Observed handler checks: `delegated/global`.
- Transaction: No injected ORM transaction; service-managed boundaries as noted.
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Private staged artifacts/download copies; extraction only into approved empty destination; full import is native/offline, not HTTP.
- Expected errors: 400, 404, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: No exact active literal found; compatibility/native/dynamic review required.
- Existing direct test call sites: `apps/backend/tests/test_diagnostics.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Prefer restore-preview/restore-extract. Deprecated restore-dry-run is legacy extraction, retained for generated-client/tests; downloads pin verified bytes.

## DELETE `/api/v1/evidence/{evidence_id}`

- Handler: `app.api.routes.diagnosis.delete_evidence` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"evidence_id","required":true,"schema":{"title":"Evidence Id","type":"integer"}}]}`.
- Response schema: `{"204":{"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `db.get(Evidence`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Shared diagnosis orchestration; exact cloud consent, revision/image/fingerprint checks, single-flight and durable request receipts; tombstones retain historical IDs.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 204, 404, 409, 410, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`, `apps/desktop/src/components/workspace/EvidenceTab.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_arduino_benchmark.py`, `apps/backend/tests/test_arduino_inbox.py`, `apps/backend/tests/test_assistant_conversations.py`, `apps/backend/tests/test_assistant_diagnosis_review.py`, `apps/backend/tests/test_assistant_frozen_submission.py`, `apps/backend/tests/test_assistant_outbound_candidate.py`, `apps/backend/tests/test_downloads_and_provenance.py`, `apps/backend/tests/test_evidence_extraction_and_preview.py`, `apps/backend/tests/test_jobs.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## GET `/api/v1/evidence/{evidence_id}`

- Handler: `app.api.routes.diagnosis.evidence_metadata` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"evidence_id","required":true,"schema":{"title":"Evidence Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/EvidenceOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `db.get(Evidence`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 404, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`, `apps/desktop/src/components/workspace/EvidenceTab.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_downloads_and_provenance.py`, `apps/backend/tests/test_evidence_extraction_and_preview.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## PATCH `/api/v1/evidence/{evidence_id}`

- Handler: `app.api.routes.diagnosis.update_evidence` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/EvidenceUpdate"}}},"required":true},"parameters":[{"in":"path","name":"evidence_id","required":true,"schema":{"title":"Evidence Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/EvidenceOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `db.get(Evidence`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Shared diagnosis orchestration; exact cloud consent, revision/image/fingerprint checks, single-flight and durable request receipts; tombstones retain historical IDs.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 404, 410, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`, `apps/desktop/src/components/workspace/EvidenceTab.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_assistant_diagnosis_review.py`, `apps/backend/tests/test_assistant_frozen_submission.py`, `apps/backend/tests/test_assistant_outbound_candidate.py`, `apps/backend/tests/test_downloads_and_provenance.py`, `apps/backend/tests/test_evidence_extraction_and_preview.py`, `apps/backend/tests/test_hypothesis_grounding.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## GET `/api/v1/evidence/{evidence_id}/content`

- Handler: `app.api.routes.diagnosis.evidence_content` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"evidence_id","required":true,"schema":{"title":"Evidence Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `db.get(Evidence`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 404, 410, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/components/workspace/EvidenceTab.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_arduino_inbox.py`, `apps/backend/tests/test_assistant_conversations.py`, `apps/backend/tests/test_assistant_frozen_submission.py`, `apps/backend/tests/test_capture_inbox.py`, `apps/backend/tests/test_downloads_and_provenance.py`, `apps/backend/tests/test_evidence_extraction_and_preview.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## GET `/api/v1/experiments/{experiment_id}`

- Handler: `app.api.routes.experiments.get_experiment` (`apps/backend/app/api/routes/experiments.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"experiment_id","required":true,"schema":{"title":"Experiment Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ExperimentOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Experiment/project state, revision, owned evidence and supported typed action validated server-side. Observed handler checks: `db.get(Experiment`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Read-only firmware snapshot/Git inspection; no compilation, flashing or hardware writes.
- Expected errors: 404, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: No exact active literal found; compatibility/native/dynamic review required.
- Existing direct test call sites: `apps/backend/tests/test_capture_inbox.py`, `apps/backend/tests/test_diagnostic_benchmark.py`, `apps/backend/tests/test_project_revision_integrity.py`, `apps/backend/tests/test_serial_resilience.py`, `apps/backend/tests/test_typed_actions.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Never convert model prose into authorization; preserve result obligation.

## POST `/api/v1/experiments/{experiment_id}/cancel`

- Handler: `app.api.routes.experiments.cancel_experiment` (`apps/backend/app/api/routes/experiments.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"experiment_id","required":true,"schema":{"title":"Experiment Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ExperimentOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Experiment/project state, revision, owned evidence and supported typed action validated server-side. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Atomic start, one-active-test constraint, immutable completed results; user-recorded outcomes.
- Filesystem/network: Read-only firmware snapshot/Git inspection; no compilation, flashing or hardware writes.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Never convert model prose into authorization; preserve result obligation.

## POST `/api/v1/experiments/{experiment_id}/complete`

- Handler: `app.api.routes.experiments.complete_experiment` (`apps/backend/app/api/routes/experiments.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ExperimentCompleteRequest"}}},"required":true},"parameters":[{"in":"path","name":"experiment_id","required":true,"schema":{"title":"Experiment Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ExperimentOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Experiment/project state, revision, owned evidence and supported typed action validated server-side. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Atomic start, one-active-test constraint, immutable completed results; user-recorded outcomes.
- Filesystem/network: Read-only firmware snapshot/Git inspection; no compilation, flashing or hardware writes.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_diagnosis_and_experiments.py`, `apps/backend/tests/test_diagnostic_benchmark.py`, `apps/backend/tests/test_e2e_happy_path.py`, `apps/backend/tests/test_hypothesis_grounding.py`, `apps/backend/tests/test_project_revision_integrity.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Never convert model prose into authorization; preserve result obligation.

## POST `/api/v1/experiments/{experiment_id}/start`

- Handler: `app.api.routes.experiments.start_experiment` (`apps/backend/app/api/routes/experiments.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"anyOf":[{"$ref":"#/components/schemas/ExperimentStartRequest"},{"type":"null"}],"title":"Payload"}}}},"parameters":[{"in":"path","name":"experiment_id","required":true,"schema":{"title":"Experiment Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ExperimentOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Experiment/project state, revision, owned evidence and supported typed action validated server-side. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Atomic start, one-active-test constraint, immutable completed results; user-recorded outcomes.
- Filesystem/network: Read-only firmware snapshot/Git inspection; no compilation, flashing or hardware writes.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_diagnosis_and_experiments.py`, `apps/backend/tests/test_diagnostic_benchmark.py`, `apps/backend/tests/test_e2e_happy_path.py`, `apps/backend/tests/test_hypothesis_grounding.py`, `apps/backend/tests/test_project_revision_integrity.py`, `apps/backend/tests/test_serial_resilience.py`, `apps/backend/tests/test_typed_actions.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Never convert model prose into authorization; preserve result obligation.

## GET `/api/v1/health`

- Handler: `app.api.routes.health.health` (`apps/backend/app/api/routes/health.py`).
- Request schema / limits: `{"body":{},"parameters":[]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"additionalProperties":true,"title":"Response Health Api V1 Health Get","type":"object"}}},"description":"Successful Response"}}`.
- Authentication: Public minimal readiness (origin still checked).
- Ownership: Supported board catalogue/global readiness; no project mutation. Observed handler checks: `delegated/global`.
- Transaction: No injected ORM transaction; service-managed boundaries as noted.
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: No filesystem mutation; no network.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: No exact active literal found; compatibility/native/dynamic review required.
- Existing direct test call sites: `apps/backend/tests/test_api_projects.py`, `apps/backend/tests/test_auth_boundary.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Keep health minimal/public; catalogue is authenticated.

## GET `/api/v1/integrity-check-jobs`

- Handler: `app.api.routes.checkpoints.list_integrity_check_jobs` (`apps/backend/app/api/routes/checkpoints.py`).
- Request schema / limits: `{"body":{},"parameters":[]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"items":{"$ref":"#/components/schemas/JobOut"},"title":"Response List Integrity Check Jobs Api V1 Integrity Check Jobs Get","type":"array"}}},"description":"Successful Response"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated owner's checkpoint/report/project IDs; comparisons may intentionally span own projects. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Private staged artifacts/download copies; extraction only into approved empty destination; full import is native/offline, not HTTP.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/screens/SystemRecovery.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_jobs.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Prefer restore-preview/restore-extract. Deprecated restore-dry-run is legacy extraction, retained for generated-client/tests; downloads pin verified bytes.

## POST `/api/v1/integrity-check-jobs`

- Handler: `app.api.routes.checkpoints.create_integrity_check_job` (`apps/backend/app/api/routes/checkpoints.py`).
- Request schema / limits: `{"body":{},"parameters":[]}`.
- Response schema: `{"202":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/JobOut"}}},"description":"Successful Response"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated owner's checkpoint/report/project IDs; comparisons may intentionally span own projects. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Checkpoint/report/jobs or coordinated full-data snapshots; some download/export routes have no ORM dependency.
- Filesystem/network: Private staged artifacts/download copies; extraction only into approved empty destination; full import is native/offline, not HTTP.
- Expected errors: 202, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/screens/SystemRecovery.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_jobs.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Prefer restore-preview/restore-extract. Deprecated restore-dry-run is legacy extraction, retained for generated-client/tests; downloads pin verified bytes.

## GET `/api/v1/jobs/{job_id}`

- Handler: `app.api.routes.diagnosis.get_job` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"job_id","required":true,"schema":{"title":"Job Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/JobOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `db.get(Job`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 404, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_jobs.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## POST `/api/v1/jobs/{job_id}/cancel`

- Handler: `app.api.routes.diagnosis.cancel_job` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"job_id","required":true,"schema":{"title":"Job Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/JobOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `db.get(Job`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Shared diagnosis orchestration; exact cloud consent, revision/image/fingerprint checks, single-flight and durable request receipts; tombstones retain historical IDs.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 404, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_assistant_frozen_submission.py`, `apps/backend/tests/test_jobs.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## POST `/api/v1/jobs/{job_id}/retry`

- Handler: `app.api.routes.diagnosis.retry_job` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"job_id","required":true,"schema":{"title":"Job Id","type":"integer"}}]}`.
- Response schema: `{"202":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/JobOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `db.get(Job`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Shared diagnosis orchestration; exact cloud consent, revision/image/fingerprint checks, single-flight and durable request receipts; tombstones retain historical IDs.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 202, 404, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_assistant_frozen_submission.py`, `apps/backend/tests/test_jobs.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## DELETE `/api/v1/pins/{pin_id}`

- Handler: `app.api.routes.hardware.delete_pin` (`apps/backend/app/api/routes/hardware.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"pin_id","required":true,"schema":{"title":"Pin Id","type":"integer"}}]}`.
- Response schema: `{"204":{"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Owned project/component/pin lookups; pin-component links must belong to the same project. Observed handler checks: `db.get(PinAssignment`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Configuration/revision/timeline writes on mutations.
- Filesystem/network: No external network or device control.
- Expected errors: 204, 404, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Preserve cross-project relationship checks and stale-proposal invalidation.

## PATCH `/api/v1/pins/{pin_id}`

- Handler: `app.api.routes.hardware.update_pin` (`apps/backend/app/api/routes/hardware.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/PinUpdate"}}},"required":true},"parameters":[{"in":"path","name":"pin_id","required":true,"schema":{"title":"Pin Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/PinOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Owned project/component/pin lookups; pin-component links must belong to the same project. Observed handler checks: `_validate_pin_component(db; db.get(PinAssignment`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Configuration/revision/timeline writes on mutations.
- Filesystem/network: No external network or device control.
- Expected errors: 404, 409, 422, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_api_projects.py`, `apps/backend/tests/test_checkpoints_and_reports.py`, `apps/backend/tests/test_project_revision_integrity.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Preserve cross-project relationship checks and stale-proposal invalidation.

## GET `/api/v1/projects`

- Handler: `app.api.routes.projects.list_projects` (`apps/backend/app/api/routes/projects.py`).
- Request schema / limits: `{"body":{},"parameters":[]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"items":{"$ref":"#/components/schemas/ProjectOut"},"title":"Response List Projects Api V1 Projects Get","type":"array"}}},"description":"Successful Response"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project lookup rejects missing/archived records; app is single-owner, not multi-tenant. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Owned project directories/watchers/checkpoints; local Git status/diff only, no remote push.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_api_projects.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Preserve archival/revision boundaries; real firmware/device validation pending.

## POST `/api/v1/projects`

- Handler: `app.api.routes.projects.create_project` (`apps/backend/app/api/routes/projects.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ProjectCreate"}}},"required":true},"parameters":[]}`.
- Response schema: `{"201":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ProjectOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project lookup rejects missing/archived records; app is single-owner, not multi-tenant. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Project/workflow/revision/timeline changes on mutations; firmware/Git tracking is read-only.
- Filesystem/network: Owned project directories/watchers/checkpoints; local Git status/diff only, no remote push.
- Expected errors: 201, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_api_projects.py`, `apps/backend/tests/test_arduino_benchmark.py`, `apps/backend/tests/test_arduino_inbox.py`, `apps/backend/tests/test_arduino_source_check.py`, `apps/backend/tests/test_assistant_conversations.py`, `apps/backend/tests/test_assistant_diagnosis_review.py`, `apps/backend/tests/test_assistant_outbound_candidate.py`, `apps/backend/tests/test_capture_inbox.py`, `apps/backend/tests/test_checkpoints_and_reports.py`, `apps/backend/tests/test_diagnosis_and_experiments.py`, `apps/backend/tests/test_e2e_happy_path.py`, `apps/backend/tests/test_hypothesis_grounding.py`, `apps/backend/tests/test_project_revision_integrity.py`, `apps/backend/tests/test_typed_actions.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Preserve archival/revision boundaries; real firmware/device validation pending.

## DELETE `/api/v1/projects/{project_id}`

- Handler: `app.api.routes.projects.archive_project` (`apps/backend/app/api/routes/projects.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"204":{"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project lookup rejects missing/archived records; app is single-owner, not multi-tenant. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Project/workflow/revision/timeline changes on mutations; firmware/Git tracking is read-only.
- Filesystem/network: Owned project directories/watchers/checkpoints; local Git status/diff only, no remote push.
- Expected errors: 204, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`, `apps/desktop/src/components/TopNav.tsx`, `apps/desktop/src/components/workspace/FrozenDiagnosisApproval.tsx`, `apps/desktop/src/screens/BenchCompanion.tsx`, `apps/desktop/src/screens/BoardContextSetup.tsx`, `apps/desktop/src/screens/CaptureInbox.tsx`, `apps/desktop/src/screens/Checkpoints.tsx`, `apps/desktop/src/screens/EngineeringAssistant.tsx`, `apps/desktop/src/screens/FrozenSnapshot.tsx`, `apps/desktop/src/screens/JobsRecovery.tsx`, `apps/desktop/src/screens/ProjectList.tsx`, `apps/desktop/src/screens/ProjectSettings.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_api_projects.py`, `apps/backend/tests/test_assistant_conversations.py`, `apps/backend/tests/test_assistant_diagnosis_review.py`, `apps/backend/tests/test_assistant_outbound_candidate.py`, `apps/backend/tests/test_serial_endpoint_hardening.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Preserve archival/revision boundaries; real firmware/device validation pending.

## GET `/api/v1/projects/{project_id}`

- Handler: `app.api.routes.projects.get_project` (`apps/backend/app/api/routes/projects.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ProjectOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project lookup rejects missing/archived records; app is single-owner, not multi-tenant. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Owned project directories/watchers/checkpoints; local Git status/diff only, no remote push.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`, `apps/desktop/src/components/TopNav.tsx`, `apps/desktop/src/components/workspace/FrozenDiagnosisApproval.tsx`, `apps/desktop/src/screens/BenchCompanion.tsx`, `apps/desktop/src/screens/BoardContextSetup.tsx`, `apps/desktop/src/screens/CaptureInbox.tsx`, `apps/desktop/src/screens/Checkpoints.tsx`, `apps/desktop/src/screens/EngineeringAssistant.tsx`, `apps/desktop/src/screens/FrozenSnapshot.tsx`, `apps/desktop/src/screens/JobsRecovery.tsx`, `apps/desktop/src/screens/ProjectList.tsx`, `apps/desktop/src/screens/ProjectSettings.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_api_projects.py`, `apps/backend/tests/test_assistant_diagnosis_review.py`, `apps/backend/tests/test_assistant_outbound_candidate.py`, `apps/backend/tests/test_capture_inbox.py`, `apps/backend/tests/test_project_revision_integrity.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Preserve archival/revision boundaries; real firmware/device validation pending.

## PATCH `/api/v1/projects/{project_id}`

- Handler: `app.api.routes.projects.update_project` (`apps/backend/app/api/routes/projects.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ProjectUpdate"}}},"required":true},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ProjectOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project lookup rejects missing/archived records; app is single-owner, not multi-tenant. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Project/workflow/revision/timeline changes on mutations; firmware/Git tracking is read-only.
- Filesystem/network: Owned project directories/watchers/checkpoints; local Git status/diff only, no remote push.
- Expected errors: 409, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`, `apps/desktop/src/components/TopNav.tsx`, `apps/desktop/src/components/workspace/FrozenDiagnosisApproval.tsx`, `apps/desktop/src/screens/BenchCompanion.tsx`, `apps/desktop/src/screens/BoardContextSetup.tsx`, `apps/desktop/src/screens/CaptureInbox.tsx`, `apps/desktop/src/screens/Checkpoints.tsx`, `apps/desktop/src/screens/EngineeringAssistant.tsx`, `apps/desktop/src/screens/FrozenSnapshot.tsx`, `apps/desktop/src/screens/JobsRecovery.tsx`, `apps/desktop/src/screens/ProjectList.tsx`, `apps/desktop/src/screens/ProjectSettings.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_api_projects.py`, `apps/backend/tests/test_arduino_benchmark.py`, `apps/backend/tests/test_arduino_inbox.py`, `apps/backend/tests/test_arduino_source_check.py`, `apps/backend/tests/test_assistant_diagnosis_review.py`, `apps/backend/tests/test_assistant_outbound_candidate.py`, `apps/backend/tests/test_checkpoints_and_reports.py`, `apps/backend/tests/test_diagnostic_benchmark.py`, `apps/backend/tests/test_e2e_happy_path.py`, `apps/backend/tests/test_hypothesis_grounding.py`, `apps/backend/tests/test_jobs.py`, `apps/backend/tests/test_project_revision_integrity.py`, `apps/backend/tests/test_recovery_boundaries.py`, `apps/backend/tests/test_snapshot_producers.py`, `apps/backend/tests/test_typed_actions.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Preserve archival/revision boundaries; real firmware/device validation pending.

## POST `/api/v1/projects/{project_id}/arduino-benchmark/compare`

- Handler: `app.api.routes.diagnosis.compare_arduino_builds` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ArduinoBenchmarkRequest"}}},"required":true},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ArduinoBenchmarkOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Shared diagnosis orchestration; exact cloud consent, revision/image/fingerprint checks, single-flight and durable request receipts; tombstones retain historical IDs.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## POST `/api/v1/projects/{project_id}/arduino-benchmark/save`

- Handler: `app.api.routes.diagnosis.save_arduino_benchmark` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/SaveArduinoBenchmarkRequest"}}},"required":true},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/EvidenceOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Shared diagnosis orchestration; exact cloud consent, revision/image/fingerprint checks, single-flight and durable request receipts; tombstones retain historical IDs.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 409, 413, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## GET `/api/v1/projects/{project_id}/arduino-inbox`

- Handler: `app.api.routes.diagnosis.arduino_inbox` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"items":{"$ref":"#/components/schemas/ArduinoInboxEntryOut"},"title":"Response Arduino Inbox Api V1 Projects  Project Id  Arduino Inbox Get","type":"array"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## POST `/api/v1/projects/{project_id}/arduino-inbox/import-latest`

- Handler: `app.api.routes.diagnosis.import_arduino_error` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/EvidenceOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Shared diagnosis orchestration; exact cloud consent, revision/image/fingerprint checks, single-flight and durable request receipts; tombstones retain historical IDs.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## POST `/api/v1/projects/{project_id}/arduino-inbox/{digest}/archive`

- Handler: `app.api.routes.diagnosis.archive_arduino_error` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}},{"in":"path","name":"digest","required":true,"schema":{"title":"Digest","type":"string"}}]}`.
- Response schema: `{"204":{"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Shared diagnosis orchestration; exact cloud consent, revision/image/fingerprint checks, single-flight and durable request receipts; tombstones retain historical IDs.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 204, 409, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## POST `/api/v1/projects/{project_id}/arduino-inbox/{digest}/import`

- Handler: `app.api.routes.diagnosis.import_selected_arduino_error` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}},{"in":"path","name":"digest","required":true,"schema":{"title":"Digest","type":"string"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/EvidenceOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Shared diagnosis orchestration; exact cloud consent, revision/image/fingerprint checks, single-flight and durable request receipts; tombstones retain historical IDs.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## POST `/api/v1/projects/{project_id}/arduino-source/check`

- Handler: `app.api.routes.diagnosis.check_arduino_source` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ArduinoSourceCheckOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Shared diagnosis orchestration; exact cloud consent, revision/image/fingerprint checks, single-flight and durable request receipts; tombstones retain historical IDs.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 409, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## POST `/api/v1/projects/{project_id}/checkpoint-jobs`

- Handler: `app.api.routes.checkpoints.create_checkpoint_job` (`apps/backend/app/api/routes/checkpoints.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/CheckpointCreate"}}},"required":true},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"202":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/JobOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated owner's checkpoint/report/project IDs; comparisons may intentionally span own projects. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Checkpoint/report/jobs or coordinated full-data snapshots; some download/export routes have no ORM dependency.
- Filesystem/network: Private staged artifacts/download copies; extraction only into approved empty destination; full import is native/offline, not HTTP.
- Expected errors: 202, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_jobs.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Prefer restore-preview/restore-extract. Deprecated restore-dry-run is legacy extraction, retained for generated-client/tests; downloads pin verified bytes.

## GET `/api/v1/projects/{project_id}/checkpoints`

- Handler: `app.api.routes.checkpoints.list_checkpoints` (`apps/backend/app/api/routes/checkpoints.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"items":{"$ref":"#/components/schemas/CheckpointOut"},"title":"Response List Checkpoints Api V1 Projects  Project Id  Checkpoints Get","type":"array"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated owner's checkpoint/report/project IDs; comparisons may intentionally span own projects. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Private staged artifacts/download copies; extraction only into approved empty destination; full import is native/offline, not HTTP.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`, `apps/desktop/src/components/TopNav.tsx`, `apps/desktop/src/components/workspace/ProjectStatePanel.tsx`.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Prefer restore-preview/restore-extract. Deprecated restore-dry-run is legacy extraction, retained for generated-client/tests; downloads pin verified bytes.

## POST `/api/v1/projects/{project_id}/checkpoints`

- Handler: `app.api.routes.checkpoints.create_checkpoint` (`apps/backend/app/api/routes/checkpoints.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/CheckpointCreate"}}},"required":true},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"201":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/CheckpointOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated owner's checkpoint/report/project IDs; comparisons may intentionally span own projects. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Checkpoint/report/jobs or coordinated full-data snapshots; some download/export routes have no ORM dependency.
- Filesystem/network: Private staged artifacts/download copies; extraction only into approved empty destination; full import is native/offline, not HTTP.
- Expected errors: 201, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`, `apps/desktop/src/components/TopNav.tsx`, `apps/desktop/src/components/workspace/ProjectStatePanel.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_checkpoints_and_reports.py`, `apps/backend/tests/test_e2e_happy_path.py`, `apps/backend/tests/test_jobs.py`, `apps/backend/tests/test_recovery_boundaries.py`, `apps/backend/tests/test_snapshot_producers.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Prefer restore-preview/restore-extract. Deprecated restore-dry-run is legacy extraction, retained for generated-client/tests; downloads pin verified bytes.

## GET `/api/v1/projects/{project_id}/components`

- Handler: `app.api.routes.hardware.list_components` (`apps/backend/app/api/routes/hardware.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"items":{"$ref":"#/components/schemas/ComponentOut"},"title":"Response List Components Api V1 Projects  Project Id  Components Get","type":"array"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Owned project/component/pin lookups; pin-component links must belong to the same project. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: No external network or device control.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Preserve cross-project relationship checks and stale-proposal invalidation.

## POST `/api/v1/projects/{project_id}/components`

- Handler: `app.api.routes.hardware.create_component` (`apps/backend/app/api/routes/hardware.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ComponentCreate"}}},"required":true},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"201":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ComponentOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Owned project/component/pin lookups; pin-component links must belong to the same project. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Configuration/revision/timeline writes on mutations.
- Filesystem/network: No external network or device control.
- Expected errors: 201, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_api_projects.py`, `apps/backend/tests/test_hypothesis_grounding.py`, `apps/backend/tests/test_project_revision_integrity.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Preserve cross-project relationship checks and stale-proposal invalidation.

## GET `/api/v1/projects/{project_id}/conversations`

- Handler: `app.api.routes.assistant.list_conversations` (`apps/backend/app/api/routes/assistant.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}},{"in":"query","name":"limit","required":false,"schema":{"default":100,"maximum":200,"minimum":1,"title":"Limit","type":"integer"}},{"in":"query","name":"before_id","required":false,"schema":{"anyOf":[{"minimum":1,"type":"integer"},{"type":"null"}],"title":"Before Id"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"items":{"$ref":"#/components/schemas/ConversationOut"},"title":"Response List Conversations Api V1 Projects  Project Id  Conversations Get","type":"array"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/conversation/context-version ownership; archived projects rejected; cross-project and cross-conversation references rejected; local review and outbound-candidate bridges verify snapshot digest, current message/evidence identity, eligibility and selected file-backed evidence bytes (including images). Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Local SQLite storage plus bounded read-only selected project evidence files for integrity checks and image metadata/preview; snapshots and candidate bindings hold references/checksums/manifests without file bytes or paths; no provider/network calls.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_assistant_conversations.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Local storage, review and candidate previews only; candidate digest binds provider/model/settings, exact redacted serialization and image manifest but grants no consent; ordinary diagnosis approval remains authoritative and any send needs the separate explicit submission/consent gate.

## POST `/api/v1/projects/{project_id}/conversations`

- Handler: `app.api.routes.assistant.create_conversation` (`apps/backend/app/api/routes/assistant.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ConversationCreate"}}},"required":true},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"201":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ConversationOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/conversation/context-version ownership; archived projects rejected; cross-project and cross-conversation references rejected; local review and outbound-candidate bridges verify snapshot digest, current message/evidence identity, eligibility and selected file-backed evidence bytes (including images). Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Append-only local user notes/drafts, immutable canonical-JSON context snapshots, read-only local diagnosis-review previews and preview-only exact outbound-candidate previews; no project workflow, job, receipt, consent, provider or dispatch mutation.
- Filesystem/network: Local SQLite storage plus bounded read-only selected project evidence files for integrity checks and image metadata/preview; snapshots and candidate bindings hold references/checksums/manifests without file bytes or paths; no provider/network calls.
- Expected errors: 201, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_assistant_conversations.py`, `apps/backend/tests/test_assistant_diagnosis_review.py`, `apps/backend/tests/test_assistant_outbound_candidate.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Local storage, review and candidate previews only; candidate digest binds provider/model/settings, exact redacted serialization and image manifest but grants no consent; ordinary diagnosis approval remains authoritative and any send needs the separate explicit submission/consent gate.

## GET `/api/v1/projects/{project_id}/conversations/{conversation_id}/context-versions`

- Handler: `app.api.routes.assistant.list_context_versions` (`apps/backend/app/api/routes/assistant.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}},{"in":"path","name":"conversation_id","required":true,"schema":{"title":"Conversation Id","type":"integer"}},{"in":"query","name":"limit","required":false,"schema":{"default":50,"maximum":200,"minimum":1,"title":"Limit","type":"integer"}},{"in":"query","name":"before_id","required":false,"schema":{"anyOf":[{"minimum":1,"type":"integer"},{"type":"null"}],"title":"Before Id"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"items":{"$ref":"#/components/schemas/ContextVersionSummary"},"title":"Response List Context Versions Api V1 Projects  Project Id  Conversations  Conversation Id  Context Versions Get","type":"array"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/conversation/context-version ownership; archived projects rejected; cross-project and cross-conversation references rejected; local review and outbound-candidate bridges verify snapshot digest, current message/evidence identity, eligibility and selected file-backed evidence bytes (including images). Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Local SQLite storage plus bounded read-only selected project evidence files for integrity checks and image metadata/preview; snapshots and candidate bindings hold references/checksums/manifests without file bytes or paths; no provider/network calls.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_assistant_conversations.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Local storage, review and candidate previews only; candidate digest binds provider/model/settings, exact redacted serialization and image manifest but grants no consent; ordinary diagnosis approval remains authoritative and any send needs the separate explicit submission/consent gate.

## POST `/api/v1/projects/{project_id}/conversations/{conversation_id}/context-versions`

- Handler: `app.api.routes.assistant.create_context_version` (`apps/backend/app/api/routes/assistant.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ContextVersionCreate"}}},"required":true},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}},{"in":"path","name":"conversation_id","required":true,"schema":{"title":"Conversation Id","type":"integer"}}]}`.
- Response schema: `{"201":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ContextVersionOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/conversation/context-version ownership; archived projects rejected; cross-project and cross-conversation references rejected; local review and outbound-candidate bridges verify snapshot digest, current message/evidence identity, eligibility and selected file-backed evidence bytes (including images). Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Append-only local user notes/drafts, immutable canonical-JSON context snapshots, read-only local diagnosis-review previews and preview-only exact outbound-candidate previews; no project workflow, job, receipt, consent, provider or dispatch mutation.
- Filesystem/network: Local SQLite storage plus bounded read-only selected project evidence files for integrity checks and image metadata/preview; snapshots and candidate bindings hold references/checksums/manifests without file bytes or paths; no provider/network calls.
- Expected errors: 201, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_assistant_conversations.py`, `apps/backend/tests/test_assistant_diagnosis_review.py`, `apps/backend/tests/test_assistant_outbound_candidate.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Local storage, review and candidate previews only; candidate digest binds provider/model/settings, exact redacted serialization and image manifest but grants no consent; ordinary diagnosis approval remains authoritative and any send needs the separate explicit submission/consent gate.

## GET `/api/v1/projects/{project_id}/conversations/{conversation_id}/context-versions/{context_version_id}`

- Handler: `app.api.routes.assistant.get_context_version` (`apps/backend/app/api/routes/assistant.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}},{"in":"path","name":"conversation_id","required":true,"schema":{"title":"Conversation Id","type":"integer"}},{"in":"path","name":"context_version_id","required":true,"schema":{"title":"Context Version Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ContextVersionOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/conversation/context-version ownership; archived projects rejected; cross-project and cross-conversation references rejected; local review and outbound-candidate bridges verify snapshot digest, current message/evidence identity, eligibility and selected file-backed evidence bytes (including images). Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Local SQLite storage plus bounded read-only selected project evidence files for integrity checks and image metadata/preview; snapshots and candidate bindings hold references/checksums/manifests without file bytes or paths; no provider/network calls.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_assistant_conversations.py`, `apps/backend/tests/test_assistant_diagnosis_review.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Local storage, review and candidate previews only; candidate digest binds provider/model/settings, exact redacted serialization and image manifest but grants no consent; ordinary diagnosis approval remains authoritative and any send needs the separate explicit submission/consent gate.

## POST `/api/v1/projects/{project_id}/conversations/{conversation_id}/context-versions/{context_version_id}/diagnosis-jobs`

- Handler: `app.api.routes.assistant.submit_frozen_context_diagnosis_job` (`apps/backend/app/api/routes/assistant.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/FrozenDiagnosisSubmissionRequest"}}},"required":true},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}},{"in":"path","name":"conversation_id","required":true,"schema":{"title":"Conversation Id","type":"integer"}},{"in":"path","name":"context_version_id","required":true,"schema":{"title":"Context Version Id","type":"integer"}}]}`.
- Response schema: `{"202":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/JobOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Explicit candidate digest, symptom and serial, project/conversation/version ownership, current eligibility and exact payload revalidation; request ID reserved once. Observed handler checks: `db.get(DiagnosisRequestReceipt`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Atomic durable queued diagnosis job and one-use receipt; worker claims the receipt before inference and links result, no auto-replay after cancellation/restart.
- Filesystem/network: Revalidates selected local files; the worker may call the explicitly approved provider using the bound candidate, otherwise rejects. Mock mode is simulated.
- Expected errors: 202, 409, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Require separate explicit confirmation per request. Never reuse a local review digest, bypass a stale or blocked candidate, or retry frozen approval.

## POST `/api/v1/projects/{project_id}/conversations/{conversation_id}/context-versions/{context_version_id}/diagnosis-outbound-preview`

- Handler: `app.api.routes.assistant.preview_context_version_diagnosis_outbound_candidate` (`apps/backend/app/api/routes/assistant.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/DiagnosisOutboundCandidateRequest"}}},"required":true},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}},{"in":"path","name":"conversation_id","required":true,"schema":{"title":"Conversation Id","type":"integer"}},{"in":"path","name":"context_version_id","required":true,"schema":{"title":"Context Version Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/DiagnosisOutboundCandidatePreview"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/conversation/context-version ownership; archived projects rejected; cross-project and cross-conversation references rejected; local review and outbound-candidate bridges verify snapshot digest, current message/evidence identity, eligibility and selected file-backed evidence bytes (including images). Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Append-only local user notes/drafts, immutable canonical-JSON context snapshots, read-only local diagnosis-review previews and preview-only exact outbound-candidate previews; no project workflow, job, receipt, consent, provider or dispatch mutation.
- Filesystem/network: Local SQLite storage plus bounded read-only selected project evidence files for integrity checks and image metadata/preview; snapshots and candidate bindings hold references/checksums/manifests without file bytes or paths; no provider/network calls.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Local storage, review and candidate previews only; candidate digest binds provider/model/settings, exact redacted serialization and image manifest but grants no consent; ordinary diagnosis approval remains authoritative and any send needs the separate explicit submission/consent gate.

## POST `/api/v1/projects/{project_id}/conversations/{conversation_id}/context-versions/{context_version_id}/diagnosis-review`

- Handler: `app.api.routes.assistant.preview_context_version_diagnosis_review` (`apps/backend/app/api/routes/assistant.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/DiagnosisReviewRequest"}}},"required":true},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}},{"in":"path","name":"conversation_id","required":true,"schema":{"title":"Conversation Id","type":"integer"}},{"in":"path","name":"context_version_id","required":true,"schema":{"title":"Context Version Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/DiagnosisReviewPreview"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/conversation/context-version ownership; archived projects rejected; cross-project and cross-conversation references rejected; local review and outbound-candidate bridges verify snapshot digest, current message/evidence identity, eligibility and selected file-backed evidence bytes (including images). Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Append-only local user notes/drafts, immutable canonical-JSON context snapshots, read-only local diagnosis-review previews and preview-only exact outbound-candidate previews; no project workflow, job, receipt, consent, provider or dispatch mutation.
- Filesystem/network: Local SQLite storage plus bounded read-only selected project evidence files for integrity checks and image metadata/preview; snapshots and candidate bindings hold references/checksums/manifests without file bytes or paths; no provider/network calls.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_assistant_diagnosis_review.py`, `apps/backend/tests/test_assistant_outbound_candidate.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Local storage, review and candidate previews only; candidate digest binds provider/model/settings, exact redacted serialization and image manifest but grants no consent; ordinary diagnosis approval remains authoritative and any send needs the separate explicit submission/consent gate.

## GET `/api/v1/projects/{project_id}/conversations/{conversation_id}/messages`

- Handler: `app.api.routes.assistant.list_messages` (`apps/backend/app/api/routes/assistant.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}},{"in":"path","name":"conversation_id","required":true,"schema":{"title":"Conversation Id","type":"integer"}},{"in":"query","name":"limit","required":false,"schema":{"default":200,"maximum":500,"minimum":1,"title":"Limit","type":"integer"}},{"in":"query","name":"after_id","required":false,"schema":{"anyOf":[{"minimum":1,"type":"integer"},{"type":"null"}],"title":"After Id"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"items":{"$ref":"#/components/schemas/MessageOut"},"title":"Response List Messages Api V1 Projects  Project Id  Conversations  Conversation Id  Messages Get","type":"array"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/conversation/context-version ownership; archived projects rejected; cross-project and cross-conversation references rejected; local review and outbound-candidate bridges verify snapshot digest, current message/evidence identity, eligibility and selected file-backed evidence bytes (including images). Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Local SQLite storage plus bounded read-only selected project evidence files for integrity checks and image metadata/preview; snapshots and candidate bindings hold references/checksums/manifests without file bytes or paths; no provider/network calls.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_assistant_conversations.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Local storage, review and candidate previews only; candidate digest binds provider/model/settings, exact redacted serialization and image manifest but grants no consent; ordinary diagnosis approval remains authoritative and any send needs the separate explicit submission/consent gate.

## POST `/api/v1/projects/{project_id}/conversations/{conversation_id}/messages`

- Handler: `app.api.routes.assistant.append_message` (`apps/backend/app/api/routes/assistant.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/MessageCreate"}}},"required":true},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}},{"in":"path","name":"conversation_id","required":true,"schema":{"title":"Conversation Id","type":"integer"}}]}`.
- Response schema: `{"201":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/MessageOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/conversation/context-version ownership; archived projects rejected; cross-project and cross-conversation references rejected; local review and outbound-candidate bridges verify snapshot digest, current message/evidence identity, eligibility and selected file-backed evidence bytes (including images). Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Append-only local user notes/drafts, immutable canonical-JSON context snapshots, read-only local diagnosis-review previews and preview-only exact outbound-candidate previews; no project workflow, job, receipt, consent, provider or dispatch mutation.
- Filesystem/network: Local SQLite storage plus bounded read-only selected project evidence files for integrity checks and image metadata/preview; snapshots and candidate bindings hold references/checksums/manifests without file bytes or paths; no provider/network calls.
- Expected errors: 201, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_assistant_conversations.py`, `apps/backend/tests/test_assistant_diagnosis_review.py`, `apps/backend/tests/test_assistant_outbound_candidate.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Local storage, review and candidate previews only; candidate digest binds provider/model/settings, exact redacted serialization and image manifest but grants no consent; ordinary diagnosis approval remains authoritative and any send needs the separate explicit submission/consent gate.

## GET `/api/v1/projects/{project_id}/diagnoses`

- Handler: `app.api.routes.diagnosis.list_diagnoses` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"items":{"$ref":"#/components/schemas/DiagnosisOut"},"title":"Response List Diagnoses Api V1 Projects  Project Id  Diagnoses Get","type":"array"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_assistant_diagnosis_review.py`, `apps/backend/tests/test_assistant_frozen_submission.py`, `apps/backend/tests/test_assistant_outbound_candidate.py`, `apps/backend/tests/test_diagnosis_and_experiments.py`, `apps/backend/tests/test_jobs.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## POST `/api/v1/projects/{project_id}/diagnoses`

- Handler: `app.api.routes.diagnosis.create_diagnosis` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"anyOf":[{"$ref":"#/components/schemas/DiagnosisRequest"},{"type":"null"}],"title":"Payload"}}}},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"201":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/DiagnosisOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Shared diagnosis orchestration; exact cloud consent, revision/image/fingerprint checks, single-flight and durable request receipts; tombstones retain historical IDs.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 201, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_assistant_diagnosis_review.py`, `apps/backend/tests/test_assistant_outbound_candidate.py`, `apps/backend/tests/test_capture_inbox.py`, `apps/backend/tests/test_diagnosis_and_experiments.py`, `apps/backend/tests/test_diagnosis_request_receipts.py`, `apps/backend/tests/test_diagnostic_benchmark.py`, `apps/backend/tests/test_e2e_happy_path.py`, `apps/backend/tests/test_evidence_extraction_and_preview.py`, `apps/backend/tests/test_hypothesis_grounding.py`, `apps/backend/tests/test_project_revision_integrity.py`, `apps/backend/tests/test_serial_resilience.py`, `apps/backend/tests/test_typed_actions.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## POST `/api/v1/projects/{project_id}/diagnosis-context-preview`

- Handler: `app.api.routes.diagnosis.diagnosis_context_preview` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"anyOf":[{"$ref":"#/components/schemas/DiagnosisContextPreviewRequest"},{"type":"null"}],"title":"Payload"}}}},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/DiagnosisContextPreview"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Shared diagnosis orchestration; exact cloud consent, revision/image/fingerprint checks, single-flight and durable request receipts; tombstones retain historical IDs.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_assistant_diagnosis_review.py`, `apps/backend/tests/test_assistant_outbound_candidate.py`, `apps/backend/tests/test_diagnosis_request_receipts.py`, `apps/backend/tests/test_downloads_and_provenance.py`, `apps/backend/tests/test_evidence_extraction_and_preview.py`, `apps/backend/tests/test_hypothesis_grounding.py`, `apps/backend/tests/test_project_revision_integrity.py`, `apps/backend/tests/test_serial_resilience.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## POST `/api/v1/projects/{project_id}/diagnosis-jobs`

- Handler: `app.api.routes.diagnosis.create_diagnosis_job` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"anyOf":[{"$ref":"#/components/schemas/DiagnosisRequest"},{"type":"null"}],"title":"Payload"}}}},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"202":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/JobOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Shared diagnosis orchestration; exact cloud consent, revision/image/fingerprint checks, single-flight and durable request receipts; tombstones retain historical IDs.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 202, 409, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_assistant_diagnosis_review.py`, `apps/backend/tests/test_assistant_outbound_candidate.py`, `apps/backend/tests/test_diagnosis_request_receipts.py`, `apps/backend/tests/test_jobs.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## GET `/api/v1/projects/{project_id}/evidence`

- Handler: `app.api.routes.diagnosis.list_evidence` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"items":{"$ref":"#/components/schemas/EvidenceOut"},"title":"Response List Evidence Api V1 Projects  Project Id  Evidence Get","type":"array"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_arduino_inbox.py`, `apps/backend/tests/test_capture_inbox.py`, `apps/backend/tests/test_downloads_and_provenance.py`, `apps/backend/tests/test_jobs.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## POST `/api/v1/projects/{project_id}/evidence`

- Handler: `app.api.routes.diagnosis.upload_evidence` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{"content":{"multipart/form-data":{"schema":{"$ref":"#/components/schemas/Body_upload_evidence_api_v1_projects__project_id__evidence_post"}}},"required":true},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"201":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/EvidenceOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Shared diagnosis orchestration; exact cloud consent, revision/image/fingerprint checks, single-flight and durable request receipts; tombstones retain historical IDs.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 201, 409, 422, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_arduino_benchmark.py`, `apps/backend/tests/test_assistant_conversations.py`, `apps/backend/tests/test_assistant_diagnosis_review.py`, `apps/backend/tests/test_assistant_outbound_candidate.py`, `apps/backend/tests/test_diagnosis_and_experiments.py`, `apps/backend/tests/test_diagnostic_benchmark.py`, `apps/backend/tests/test_downloads_and_provenance.py`, `apps/backend/tests/test_evidence_extraction_and_preview.py`, `apps/backend/tests/test_hypothesis_grounding.py`, `apps/backend/tests/test_jobs.py`, `apps/backend/tests/test_snapshot_producers.py`, `apps/backend/tests/test_typed_actions.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## GET `/api/v1/projects/{project_id}/experiments`

- Handler: `app.api.routes.experiments.list_experiments` (`apps/backend/app/api/routes/experiments.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"items":{"$ref":"#/components/schemas/ExperimentOut"},"title":"Response List Experiments Api V1 Projects  Project Id  Experiments Get","type":"array"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Experiment/project state, revision, owned evidence and supported typed action validated server-side. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Read-only firmware snapshot/Git inspection; no compilation, flashing or hardware writes.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_diagnosis_and_experiments.py`, `apps/backend/tests/test_diagnostic_benchmark.py`, `apps/backend/tests/test_e2e_happy_path.py`, `apps/backend/tests/test_hypothesis_grounding.py`, `apps/backend/tests/test_typed_actions.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Never convert model prose into authorization; preserve result obligation.

## GET `/api/v1/projects/{project_id}/jobs`

- Handler: `app.api.routes.diagnosis.list_project_jobs` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"items":{"$ref":"#/components/schemas/JobOut"},"title":"Response List Project Jobs Api V1 Projects  Project Id  Jobs Get","type":"array"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`, `apps/desktop/src/components/TopNav.tsx`, `apps/desktop/src/components/workspace/DiagnosisPanel.tsx`, `apps/desktop/src/components/workspace/EvidenceTab.tsx`, `apps/desktop/src/components/workspace/FrozenDiagnosisApproval.tsx`, `apps/desktop/src/screens/Checkpoints.tsx`, `apps/desktop/src/screens/FrozenSnapshot.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_assistant_conversations.py`, `apps/backend/tests/test_assistant_diagnosis_review.py`, `apps/backend/tests/test_assistant_outbound_candidate.py`, `apps/backend/tests/test_diagnosis_request_receipts.py`, `apps/backend/tests/test_jobs.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## GET `/api/v1/projects/{project_id}/observations`

- Handler: `app.api.routes.diagnosis.list_observations` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"items":{"$ref":"#/components/schemas/ObservationOut"},"title":"Response List Observations Api V1 Projects  Project Id  Observations Get","type":"array"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## POST `/api/v1/projects/{project_id}/observations`

- Handler: `app.api.routes.diagnosis.create_observation` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ObservationCreate"}}},"required":true},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"201":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ObservationOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Shared diagnosis orchestration; exact cloud consent, revision/image/fingerprint checks, single-flight and durable request receipts; tombstones retain historical IDs.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 201, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_assistant_diagnosis_review.py`, `apps/backend/tests/test_assistant_outbound_candidate.py`, `apps/backend/tests/test_capture_inbox.py`, `apps/backend/tests/test_checkpoints_and_reports.py`, `apps/backend/tests/test_diagnosis_and_experiments.py`, `apps/backend/tests/test_diagnosis_request_receipts.py`, `apps/backend/tests/test_diagnostic_benchmark.py`, `apps/backend/tests/test_downloads_and_provenance.py`, `apps/backend/tests/test_e2e_happy_path.py`, `apps/backend/tests/test_evidence_extraction_and_preview.py`, `apps/backend/tests/test_hypothesis_grounding.py`, `apps/backend/tests/test_jobs.py`, `apps/backend/tests/test_project_revision_integrity.py`, `apps/backend/tests/test_serial_resilience.py`, `apps/backend/tests/test_typed_actions.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## GET `/api/v1/projects/{project_id}/pins`

- Handler: `app.api.routes.hardware.list_pins` (`apps/backend/app/api/routes/hardware.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"items":{"$ref":"#/components/schemas/PinOut"},"title":"Response List Pins Api V1 Projects  Project Id  Pins Get","type":"array"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Owned project/component/pin lookups; pin-component links must belong to the same project. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: No external network or device control.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_checkpoints_and_reports.py`, `apps/backend/tests/test_project_revision_integrity.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Preserve cross-project relationship checks and stale-proposal invalidation.

## POST `/api/v1/projects/{project_id}/pins`

- Handler: `app.api.routes.hardware.create_pin` (`apps/backend/app/api/routes/hardware.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/PinCreate"}}},"required":true},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"201":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/PinOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Owned project/component/pin lookups; pin-component links must belong to the same project. Observed handler checks: `_validate_pin_component(db`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Configuration/revision/timeline writes on mutations.
- Filesystem/network: No external network or device control.
- Expected errors: 201, 409, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_api_projects.py`, `apps/backend/tests/test_checkpoints_and_reports.py`, `apps/backend/tests/test_diagnostic_benchmark.py`, `apps/backend/tests/test_e2e_happy_path.py`, `apps/backend/tests/test_hypothesis_grounding.py`, `apps/backend/tests/test_project_revision_integrity.py`, `apps/backend/tests/test_typed_actions.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Preserve cross-project relationship checks and stale-proposal invalidation.

## POST `/api/v1/projects/{project_id}/report-jobs`

- Handler: `app.api.routes.checkpoints.create_report_job` (`apps/backend/app/api/routes/checkpoints.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ReportCreateRequest"}}},"required":true},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"202":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/JobOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated owner's checkpoint/report/project IDs; comparisons may intentionally span own projects. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Checkpoint/report/jobs or coordinated full-data snapshots; some download/export routes have no ORM dependency.
- Filesystem/network: Private staged artifacts/download copies; extraction only into approved empty destination; full import is native/offline, not HTTP.
- Expected errors: 202, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_jobs.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Prefer restore-preview/restore-extract. Deprecated restore-dry-run is legacy extraction, retained for generated-client/tests; downloads pin verified bytes.

## POST `/api/v1/projects/{project_id}/reports`

- Handler: `app.api.routes.checkpoints.create_report` (`apps/backend/app/api/routes/checkpoints.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ReportCreateRequest"}}},"required":true},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"201":{"content":{"application/json":{"schema":{"items":{"$ref":"#/components/schemas/ReportOut"},"title":"Response Create Report Api V1 Projects  Project Id  Reports Post","type":"array"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated owner's checkpoint/report/project IDs; comparisons may intentionally span own projects. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Checkpoint/report/jobs or coordinated full-data snapshots; some download/export routes have no ORM dependency.
- Filesystem/network: Private staged artifacts/download copies; extraction only into approved empty destination; full import is native/offline, not HTTP.
- Expected errors: 201, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: No exact active literal found; compatibility/native/dynamic review required.
- Existing direct test call sites: `apps/backend/tests/test_checkpoints_and_reports.py`, `apps/backend/tests/test_e2e_happy_path.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Prefer restore-preview/restore-extract. Deprecated restore-dry-run is legacy extraction, retained for generated-client/tests; downloads pin verified bytes.

## POST `/api/v1/projects/{project_id}/serial/connect`

- Handler: `app.api.routes.serial.serial_connect` (`apps/backend/app/api/routes/serial.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/SerialConnectRequest"}}},"required":true},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/SerialSessionOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Active project required for project routes/WS; session-ID routes read authenticated owner's retained session. Observed handler checks: `db.get(SerialSession`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Serial/session/log lifecycle; bounded history/cursor; WS has short-lived lookup session then no held DB transaction.
- Filesystem/network: Explicit device selection opens read-only serial; private rotating logs/export; no remote network (local WS only).
- Expected errors: 409, 500, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_e2e_happy_path.py`, `apps/backend/tests/test_serial.py`, `apps/backend/tests/test_serial_endpoint_hardening.py`, `apps/backend/tests/test_serial_resilience.py`, `apps/backend/tests/test_snapshot_producers.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Physical adapter reset/unplug/sleep behavior remains owner validation; no deliberate reset/buffer clear.

## POST `/api/v1/projects/{project_id}/serial/disconnect`

- Handler: `app.api.routes.serial.serial_disconnect` (`apps/backend/app/api/routes/serial.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"204":{"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Active project required for project routes/WS; session-ID routes read authenticated owner's retained session. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Serial/session/log lifecycle; bounded history/cursor; WS has short-lived lookup session then no held DB transaction.
- Filesystem/network: Explicit device selection opens read-only serial; private rotating logs/export; no remote network (local WS only).
- Expected errors: 204, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_e2e_happy_path.py`, `apps/backend/tests/test_serial.py`, `apps/backend/tests/test_serial_endpoint_hardening.py`, `apps/backend/tests/test_serial_resilience.py`, `apps/backend/tests/test_snapshot_producers.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Physical adapter reset/unplug/sleep behavior remains owner validation; no deliberate reset/buffer clear.

## POST `/api/v1/projects/{project_id}/serial/reconnect`

- Handler: `app.api.routes.serial.serial_reconnect` (`apps/backend/app/api/routes/serial.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/SerialConnectionStateOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Active project required for project routes/WS; session-ID routes read authenticated owner's retained session. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Serial/session/log lifecycle; bounded history/cursor; WS has short-lived lookup session then no held DB transaction.
- Filesystem/network: Explicit device selection opens read-only serial; private rotating logs/export; no remote network (local WS only).
- Expected errors: 409, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Physical adapter reset/unplug/sleep behavior remains owner validation; no deliberate reset/buffer clear.

## GET `/api/v1/projects/{project_id}/serial/sessions`

- Handler: `app.api.routes.serial.list_serial_sessions` (`apps/backend/app/api/routes/serial.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"items":{"$ref":"#/components/schemas/SerialSessionOut"},"title":"Response List Serial Sessions Api V1 Projects  Project Id  Serial Sessions Get","type":"array"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Active project required for project routes/WS; session-ID routes read authenticated owner's retained session. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Explicit device selection opens read-only serial; private rotating logs/export; no remote network (local WS only).
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`, `apps/desktop/src/api/serialStream.ts`.
- Existing direct test call sites: `apps/backend/tests/test_e2e_happy_path.py`, `apps/backend/tests/test_serial.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Physical adapter reset/unplug/sleep behavior remains owner validation; no deliberate reset/buffer clear.

## GET `/api/v1/projects/{project_id}/serial/status`

- Handler: `app.api.routes.serial.serial_status` (`apps/backend/app/api/routes/serial.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/SerialConnectionStateOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Active project required for project routes/WS; session-ID routes read authenticated owner's retained session. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Explicit device selection opens read-only serial; private rotating logs/export; no remote network (local WS only).
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`, `apps/desktop/src/api/serialStream.ts`.
- Existing direct test call sites: `apps/backend/tests/test_serial_endpoint_hardening.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Physical adapter reset/unplug/sleep behavior remains owner validation; no deliberate reset/buffer clear.

## GET `/api/v1/projects/{project_id}/state`

- Handler: `app.api.routes.projects.project_state` (`apps/backend/app/api/routes/projects.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ProjectStateOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project lookup rejects missing/archived records; app is single-owner, not multi-tenant. Observed handler checks: `ComponentOut.model_validate(c; ObservationOut.model_validate(latest_symptom; PinOut.model_validate(p; ProjectOut.model_validate(project`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Owned project directories/watchers/checkpoints; local Git status/diff only, no remote push.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_api_projects.py`, `apps/backend/tests/test_assistant_frozen_submission.py`, `apps/backend/tests/test_diagnosis_and_experiments.py`, `apps/backend/tests/test_e2e_happy_path.py`, `apps/backend/tests/test_typed_actions.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Preserve archival/revision boundaries; real firmware/device validation pending.

## GET `/api/v1/projects/{project_id}/timeline`

- Handler: `app.api.routes.projects.project_timeline` (`apps/backend/app/api/routes/projects.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"project_id","required":true,"schema":{"title":"Project Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"items":{"$ref":"#/components/schemas/TimelineEventOut"},"title":"Response Project Timeline Api V1 Projects  Project Id  Timeline Get","type":"array"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project lookup rejects missing/archived records; app is single-owner, not multi-tenant. Observed handler checks: `delegated/global`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Owned project directories/watchers/checkpoints; local Git status/diff only, no remote push.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/hooks.ts`.
- Existing direct test call sites: `apps/backend/tests/test_api_projects.py`, `apps/backend/tests/test_assistant_diagnosis_review.py`, `apps/backend/tests/test_assistant_outbound_candidate.py`, `apps/backend/tests/test_capture_inbox.py`, `apps/backend/tests/test_e2e_happy_path.py`, `apps/backend/tests/test_evidence_extraction_and_preview.py`, `apps/backend/tests/test_firmware_watcher_lifecycle.py`, `apps/backend/tests/test_project_revision_integrity.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Preserve archival/revision boundaries; real firmware/device validation pending.

## GET `/api/v1/reports/{report_id}`

- Handler: `app.api.routes.checkpoints.get_report` (`apps/backend/app/api/routes/checkpoints.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"report_id","required":true,"schema":{"title":"Report Id","type":"integer"}},{"in":"query","name":"expected_project_id","required":false,"schema":{"anyOf":[{"minimum":1,"type":"integer"},{"type":"null"}],"title":"Expected Project Id"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ReportOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated owner's checkpoint/report/project IDs; comparisons may intentionally span own projects. Observed handler checks: `db.get(Report`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Private staged artifacts/download copies; extraction only into approved empty destination; full import is native/offline, not HTTP.
- Expected errors: 404, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/screens/Checkpoints.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_checkpoints_and_reports.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Prefer restore-preview/restore-extract. Deprecated restore-dry-run is legacy extraction, retained for generated-client/tests; downloads pin verified bytes.

## GET `/api/v1/reports/{report_id}/download`

- Handler: `app.api.routes.checkpoints.download_report` (`apps/backend/app/api/routes/checkpoints.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"report_id","required":true,"schema":{"title":"Report Id","type":"integer"}},{"in":"query","name":"expected_project_id","required":false,"schema":{"anyOf":[{"minimum":1,"type":"integer"},{"type":"null"}],"title":"Expected Project Id"}},{"in":"query","name":"expected_sha256","required":false,"schema":{"anyOf":[{"pattern":"^[a-f0-9]{64}$","type":"string"},{"type":"null"}],"title":"Expected Sha256"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated owner's checkpoint/report/project IDs; comparisons may intentionally span own projects. Observed handler checks: `db.get(Report`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Private staged artifacts/download copies; extraction only into approved empty destination; full import is native/offline, not HTTP.
- Expected errors: 404, 409, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/screens/Checkpoints.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_checkpoints_and_reports.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Prefer restore-preview/restore-extract. Deprecated restore-dry-run is legacy extraction, retained for generated-client/tests; downloads pin verified bytes.

## GET `/api/v1/serial/sessions/{session_id}`

- Handler: `app.api.routes.serial.get_serial_session_entries` (`apps/backend/app/api/routes/serial.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"session_id","required":true,"schema":{"title":"Session Id","type":"integer"}},{"in":"query","name":"limit","required":false,"schema":{"default":2000,"maximum":10000,"minimum":1,"title":"Limit","type":"integer"}},{"in":"query","name":"after_id","required":false,"schema":{"default":0,"maximum":9223372036854775807,"minimum":0,"title":"After Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"items":{"$ref":"#/components/schemas/SerialEntryOut"},"title":"Response Get Serial Session Entries Api V1 Serial Sessions  Session Id  Get","type":"array"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Active project required for project routes/WS; session-ID routes read authenticated owner's retained session. Observed handler checks: `db.get(SerialSession`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Explicit device selection opens read-only serial; private rotating logs/export; no remote network (local WS only).
- Expected errors: 404, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/serialStream.ts`.
- Existing direct test call sites: `apps/backend/tests/test_e2e_happy_path.py`, `apps/backend/tests/test_serial.py`, `apps/backend/tests/test_serial_endpoint_hardening.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Physical adapter reset/unplug/sleep behavior remains owner validation; no deliberate reset/buffer clear.

## GET `/api/v1/serial/sessions/{session_id}/export`

- Handler: `app.api.routes.serial.export_serial_session` (`apps/backend/app/api/routes/serial.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"session_id","required":true,"schema":{"title":"Session Id","type":"integer"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Active project required for project routes/WS; session-ID routes read authenticated owner's retained session. Observed handler checks: `db.get(SerialSession`.
- Transaction: Commit/rollback + artifact callbacks before response (function-scoped get_db).
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Explicit device selection opens read-only serial; private rotating logs/export; no remote network (local WS only).
- Expected errors: 404, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/components/workspace/SerialMonitor.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_serial.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Physical adapter reset/unplug/sleep behavior remains owner validation; no deliberate reset/buffer clear.

## GET `/api/v1/settings/ai`

- Handler: `app.api.routes.settings.ai_settings` (`apps/backend/app/api/routes/settings.py`).
- Request schema / limits: `{"body":{},"parameters":[]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"additionalProperties":true,"title":"Response Ai Settings Api V1 Settings Ai Get","type":"object"}}},"description":"Successful Response"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated local owner settings; key/provider allowlist; runtime identity reveals private paths only with token. Observed handler checks: `delegated/global`.
- Transaction: No injected ORM transaction; service-managed boundaries as noted.
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: OS keychain/preferences; selected provider health sends an explicit bounded network request; no diagnosis generation here.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/screens/Settings.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_settings_modes.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Do not expose this interface to phones/LAN or reuse unrestricted launch token.

## POST `/api/v1/settings/ai/health`

- Handler: `app.api.routes.settings.check_ai_health` (`apps/backend/app/api/routes/settings.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"query","name":"expected_provider","required":false,"schema":{"anyOf":[{"enum":["mock","anthropic","openai","gemini"],"type":"string"},{"type":"null"}],"title":"Expected Provider"}}]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ProviderHealthOut"}}},"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated local owner settings; key/provider allowlist; runtime identity reveals private paths only with token. Observed handler checks: `delegated/global`.
- Transaction: No injected ORM transaction; service-managed boundaries as noted.
- Side effects: Preferences/keychain operations; no project DB transaction.
- Filesystem/network: OS keychain/preferences; selected provider health sends an explicit bounded network request; no diagnosis generation here.
- Expected errors: 409, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/screens/Settings.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_settings_modes.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Do not expose this interface to phones/LAN or reuse unrestricted launch token.

## PUT `/api/v1/settings/ai/key`

- Handler: `app.api.routes.settings.store_api_key` (`apps/backend/app/api/routes/settings.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/ProviderKeyUpdate"}}},"required":true},"parameters":[]}`.
- Response schema: `{"204":{"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated local owner settings; key/provider allowlist; runtime identity reveals private paths only with token. Observed handler checks: `delegated/global`.
- Transaction: No injected ORM transaction; service-managed boundaries as noted.
- Side effects: Preferences/keychain operations; no project DB transaction.
- Filesystem/network: OS keychain/preferences; selected provider health sends an explicit bounded network request; no diagnosis generation here.
- Expected errors: 204, 409, 422, 501, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/screens/Settings.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_endpoint_contracts.py`, `apps/backend/tests/test_settings_modes.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Do not expose this interface to phones/LAN or reuse unrestricted launch token.

## DELETE `/api/v1/settings/ai/key/{provider}`

- Handler: `app.api.routes.settings.remove_api_key` (`apps/backend/app/api/routes/settings.py`).
- Request schema / limits: `{"body":{},"parameters":[{"in":"path","name":"provider","required":true,"schema":{"enum":["anthropic","openai","gemini"],"title":"Provider","type":"string"}}]}`.
- Response schema: `{"204":{"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated local owner settings; key/provider allowlist; runtime identity reveals private paths only with token. Observed handler checks: `delegated/global`.
- Transaction: No injected ORM transaction; service-managed boundaries as noted.
- Side effects: Preferences/keychain operations; no project DB transaction.
- Filesystem/network: OS keychain/preferences; selected provider health sends an explicit bounded network request; no diagnosis generation here.
- Expected errors: 204, 409, 503, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/screens/Settings.tsx`.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Do not expose this interface to phones/LAN or reuse unrestricted launch token.

## PUT `/api/v1/settings/ai/mode`

- Handler: `app.api.routes.settings.update_ai_mode` (`apps/backend/app/api/routes/settings.py`).
- Request schema / limits: `{"body":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/DiagnosisModeUpdate"}}},"required":true},"parameters":[]}`.
- Response schema: `{"204":{"description":"Successful Response"},"422":{"content":{"application/json":{"schema":{"$ref":"#/components/schemas/HTTPValidationError"}}},"description":"Validation Error"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated local owner settings; key/provider allowlist; runtime identity reveals private paths only with token. Observed handler checks: `delegated/global`.
- Transaction: No injected ORM transaction; service-managed boundaries as noted.
- Side effects: Preferences/keychain operations; no project DB transaction.
- Filesystem/network: OS keychain/preferences; selected provider health sends an explicit bounded network request; no diagnosis generation here.
- Expected errors: 204, 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/components/workspace/DiagnosisPanel.tsx`, `apps/desktop/src/screens/Settings.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_capture_inbox.py`, `apps/backend/tests/test_diagnosis_request_receipts.py`, `apps/backend/tests/test_settings_modes.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Do not expose this interface to phones/LAN or reuse unrestricted launch token.

## GET `/api/v1/settings/evidence-limits`

- Handler: `app.api.routes.diagnosis.evidence_limits` (`apps/backend/app/api/routes/diagnosis.py`).
- Request schema / limits: `{"body":{},"parameters":[]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"additionalProperties":true,"title":"Response Evidence Limits Api V1 Settings Evidence Limits Get","type":"object"}}},"description":"Successful Response"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership. Observed handler checks: `delegated/global`.
- Transaction: No injected ORM transaction; service-managed boundaries as noted.
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/components/workspace/EvidenceTab.tsx`.
- Existing direct test call sites: `apps/backend/tests/test_evidence_extraction_and_preview.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.

## GET `/api/v1/settings/runtime-identity`

- Handler: `app.api.routes.settings.runtime_identity` (`apps/backend/app/api/routes/settings.py`).
- Request schema / limits: `{"body":{},"parameters":[]}`.
- Response schema: `{"200":{"content":{"application/json":{"schema":{"additionalProperties":true,"title":"Response Runtime Identity Api V1 Settings Runtime Identity Get","type":"object"}}},"description":"Successful Response"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Authenticated local owner settings; key/provider allowlist; runtime identity reveals private paths only with token. Observed handler checks: `delegated/global`.
- Transaction: No injected ORM transaction; service-managed boundaries as noted.
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: OS keychain/preferences; selected provider health sends an explicit bounded network request; no diagnosis generation here.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/screens/Settings.tsx`.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Do not expose this interface to phones/LAN or reuse unrestricted launch token.

## WS `/api/v1/ws/projects/{project_id}/serial`

- Handler: `app.api.routes.serial.serial_ws` (`apps/backend/app/api/routes/serial.py`).
- Request schema / limits: `{"body":{},"parameters":[]}`.
- Response schema: `{"events":["serial_status: backend physical state/counters","serial_line: session_id, timestamp, content","serial_heartbeat: websocket_messages_dropped"],"limits":"Receive-only; 8 subscribers/project, 15-second heartbeat, Uvicorn ping/timeout"}`.
- Authentication: LaunchAuthMiddleware: lkg-auth + token subprotocol, allowed Origin.
- Ownership: Active project required for project routes/WS; session-ID routes read authenticated owner's retained session. Observed handler checks: `delegated/global`.
- Transaction: Short-lived project lookup; no ORM held during socket subscription.
- Side effects: Serial/session/log lifecycle; bounded history/cursor; WS has short-lived lookup session then no held DB transaction.
- Filesystem/network: Explicit device selection opens read-only serial; private rotating logs/export; no remote network (local WS only).
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: `apps/desktop/src/api/serialStream.ts`.
- Existing direct test call sites: `apps/backend/tests/test_auth_boundary.py`, `apps/backend/tests/test_serial.py`, `apps/backend/tests/test_serial_endpoint_hardening.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Physical adapter reset/unplug/sleep behavior remains owner validation; no deliberate reset/buffer clear.

## GET `/docs`

- Handler: `fastapi.applications.swagger_ui_html` (`framework`).
- Request schema / limits: `{"body":{},"parameters":[]}`.
- Response schema: `{"200":{"description":"Framework HTML/JSON documentation response"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Framework documentation route; no project resource. Observed handler checks: `delegated/global`.
- Transaction: No injected ORM transaction; service-managed boundaries as noted.
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: No private artifact effects or external network.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: No exact active literal found; compatibility/native/dynamic review required.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Authenticated by global middleware; not a desktop product flow.

## HEAD `/docs`

- Handler: `fastapi.applications.swagger_ui_html` (`framework`).
- Request schema / limits: `{"body":{},"parameters":[]}`.
- Response schema: `{"200":{"description":"Framework HTML/JSON documentation response"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Framework documentation route; no project resource. Observed handler checks: `delegated/global`.
- Transaction: No injected ORM transaction; service-managed boundaries as noted.
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: No private artifact effects or external network.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: No exact active literal found; compatibility/native/dynamic review required.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Authenticated by global middleware; not a desktop product flow.

## GET `/docs/oauth2-redirect`

- Handler: `fastapi.applications.swagger_ui_redirect` (`framework`).
- Request schema / limits: `{"body":{},"parameters":[]}`.
- Response schema: `{"200":{"description":"Framework HTML/JSON documentation response"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Framework documentation route; no project resource. Observed handler checks: `delegated/global`.
- Transaction: No injected ORM transaction; service-managed boundaries as noted.
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: No private artifact effects or external network.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: No exact active literal found; compatibility/native/dynamic review required.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Authenticated by global middleware; not a desktop product flow.

## HEAD `/docs/oauth2-redirect`

- Handler: `fastapi.applications.swagger_ui_redirect` (`framework`).
- Request schema / limits: `{"body":{},"parameters":[]}`.
- Response schema: `{"200":{"description":"Framework HTML/JSON documentation response"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Framework documentation route; no project resource. Observed handler checks: `delegated/global`.
- Transaction: No injected ORM transaction; service-managed boundaries as noted.
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: No private artifact effects or external network.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: No exact active literal found; compatibility/native/dynamic review required.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Authenticated by global middleware; not a desktop product flow.

## GET `/openapi.json`

- Handler: `fastapi.applications.openapi` (`framework`).
- Request schema / limits: `{"body":{},"parameters":[]}`.
- Response schema: `{"200":{"description":"Framework HTML/JSON documentation response"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Framework documentation route; no project resource. Observed handler checks: `delegated/global`.
- Transaction: No injected ORM transaction; service-managed boundaries as noted.
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: No private artifact effects or external network.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: No exact active literal found; compatibility/native/dynamic review required.
- Existing direct test call sites: `apps/backend/tests/test_endpoint_contracts.py`.
- Missing tests: Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending.
- Action: Authenticated by global middleware; not a desktop product flow.

## HEAD `/openapi.json`

- Handler: `fastapi.applications.openapi` (`framework`).
- Request schema / limits: `{"body":{},"parameters":[]}`.
- Response schema: `{"200":{"description":"Framework HTML/JSON documentation response"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Framework documentation route; no project resource. Observed handler checks: `delegated/global`.
- Transaction: No injected ORM transaction; service-managed boundaries as noted.
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: No private artifact effects or external network.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: No exact active literal found; compatibility/native/dynamic review required.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Authenticated by global middleware; not a desktop product flow.

## GET `/redoc`

- Handler: `fastapi.applications.redoc_html` (`framework`).
- Request schema / limits: `{"body":{},"parameters":[]}`.
- Response schema: `{"200":{"description":"Framework HTML/JSON documentation response"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Framework documentation route; no project resource. Observed handler checks: `delegated/global`.
- Transaction: No injected ORM transaction; service-managed boundaries as noted.
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: No private artifact effects or external network.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: No exact active literal found; compatibility/native/dynamic review required.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Authenticated by global middleware; not a desktop product flow.

## HEAD `/redoc`

- Handler: `fastapi.applications.redoc_html` (`framework`).
- Request schema / limits: `{"body":{},"parameters":[]}`.
- Response schema: `{"200":{"description":"Framework HTML/JSON documentation response"}}`.
- Authentication: LaunchAuthMiddleware: per-launch Bearer + allowed Origin.
- Ownership: Framework documentation route; no project resource. Observed handler checks: `delegated/global`.
- Transaction: No injected ORM transaction; service-managed boundaries as noted.
- Side effects: Read/prepare response; see handler/service effects below.
- Filesystem/network: No private artifact effects or external network.
- Expected errors: 401/403 global auth/origin; 422 schema validation; service errors/500 sanitized.
- Frontend callers: No exact active literal found; compatibility/native/dynamic review required.
- Existing direct test call sites: None matched statically.
- Missing tests: No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.
- Action: Authenticated by global middleware; not a desktop product flow.

## Native Tauri commands

| Command / signature | Source | Caller | Boundary/effects |
| --- | --- | --- | --- |
| `fn local_benchmark_readback( window: WebviewWindow, state: State<'_, LocalSpeechState>, action: String, id: String, text: Option<String>, ) -> Result<String, String>` | `main.rs:70` | apps/desktop/src/components/LocalReadback.tsx, apps/desktop/src/components/__tests__/LocalReadback.test.tsx | Tauri command IPC in the local application; not HTTP or wearable API. Explicit bounded plain-text local speech using a fixed installed macOS voice; cancel on navigation/quit. No network, recording, file or hardware access. Never expose to gateway. |
| `fn set_bench_overlay( window: WebviewWindow, state: State<'_, BenchOverlayState>, enabled: bool, ) -> Result<(), String>` | `main.rs:169` | apps/desktop/src/api/native.ts, apps/desktop/src/screens/__tests__/WorkspaceProjectScope.test.tsx | Tauri command IPC in the local application; not HTTP or wearable API. Reversible, fixed main-window size/position/pin preset. No IDE access, filesystem, hardware or provider effects. Never expose to gateway. |
| `fn quit_application(app: AppHandle)` | `main.rs:286` | apps/desktop/src/components/TopNav.tsx | Tauri command IPC in the local application; not HTTP or wearable API. Offline app/process/folder-picker/recovery operation; run_recovery_action owns import/reset/restore confirmation and instance-lock lifecycle. Never expose to gateway. |
| `fn retry_backend(app: AppHandle, state: State<'_, BackendProcess>) -> Result<String, String>` | `main.rs:551` | Inline startup/recovery UI in main.rs | Tauri command IPC in the local application; not HTTP or wearable API. Offline app/process/folder-picker/recovery operation; run_recovery_action owns import/reset/restore confirmation and instance-lock lifecycle. Never expose to gateway. |
| `fn open_logs(state: State<'_, BackendProcess>) -> Result<String, String>` | `main.rs:565` | Inline startup/recovery UI in main.rs | Tauri command IPC in the local application; not HTTP or wearable API. Offline app/process/folder-picker/recovery operation; run_recovery_action owns import/reset/restore confirmation and instance-lock lifecycle. Never expose to gateway. |
| `fn open_data_folder(state: State<'_, BackendProcess>) -> Result<String, String>` | `main.rs:577` | Inline startup/recovery UI in main.rs | Tauri command IPC in the local application; not HTTP or wearable API. Offline app/process/folder-picker/recovery operation; run_recovery_action owns import/reset/restore confirmation and instance-lock lifecycle. Never expose to gateway. |
| `fn select_directory(kind: String) -> Result<Option<String>, String>` | `main.rs:589` | apps/desktop/src/api/native.ts | Tauri command IPC in the local application; not HTTP or wearable API. Offline app/process/folder-picker/recovery operation; run_recovery_action owns import/reset/restore confirmation and instance-lock lifecycle. Never expose to gateway. |
| `fn select_data_import() -> Result<Option<String>, String>` | `main.rs:616` | apps/desktop/src/api/native.ts | Tauri command IPC in the local application; not HTTP or wearable API. Offline app/process/folder-picker/recovery operation; run_recovery_action owns import/reset/restore confirmation and instance-lock lifecycle. Never expose to gateway. |
| `async fn run_recovery_action( app: AppHandle, state: State<'_, BackendProcess>, action: String, confirmation: String, archive: Option<String>, ) -> Result<String, String>` | `main.rs:637` | apps/desktop/src/api/native.ts | Tauri command IPC in the local application; not HTTP or wearable API. Offline app/process/folder-picker/recovery operation; run_recovery_action owns import/reset/restore confirmation and instance-lock lifecycle. Never expose to gateway. |

## Follow-up verification

See the December 8 sprint report for actual regression results, hosted CI URLs, source/artifact identity and remaining physical/provider/signing gates. No unreferenced route was removed. No unrestricted desktop or native command is approved for wearable access.
