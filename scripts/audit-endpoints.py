#!/usr/bin/env python3
"""Inventory actual mounted HTTP/WS/native interfaces with conservative static caller evidence.

Does not start application lifespan, open SQLite, access ordinary data or call providers.
"""

from __future__ import annotations

import argparse
import ast
import inspect
import json
import os
import re
import secrets
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POLICIES = {
    "health": (
        "Supported board catalogue/global readiness; no project mutation.",
        "Read SQLite catalogue or in-memory startup state.",
        "No filesystem mutation; no network.",
        "Keep health minimal/public; catalogue is authenticated.",
    ),
    "projects": (
        "Project lookup rejects missing/archived records; app is single-owner, not multi-tenant.",
        "Project/workflow/revision/timeline changes on mutations; firmware/Git tracking is read-only.",
        "Owned project directories/watchers/checkpoints; local Git status/diff only, no remote push.",
        "Preserve archival/revision boundaries; real firmware/device validation pending.",
    ),
    "hardware": (
        "Owned project/component/pin lookups; pin-component links must belong to the same project.",
        "Configuration/revision/timeline writes on mutations.",
        "No external network or device control.",
        "Preserve cross-project relationship checks and stale-proposal invalidation.",
    ),
    "serial": (
        "Active project required for project routes/WS; session-ID routes read authenticated owner's retained session.",
        "Serial/session/log lifecycle; bounded history/cursor; WS has short-lived lookup session then no held DB transaction.",
        "Explicit device selection opens read-only serial; private rotating logs/export; no remote network (local WS only).",
        "Physical adapter reset/unplug/sleep behavior remains owner validation; no deliberate reset/buffer clear.",
    ),
    "diagnosis": (
        "Project/evidence/diagnosis/job lookups; context and result association checks enforce project ownership.",
        "Shared diagnosis orchestration; exact cloud consent, revision/image/fingerprint checks, single-flight and durable request receipts; tombstones retain historical IDs.",
        "Bounded evidence files/context; approved cloud generation or explicit health only; jobs use independent sessions.",
        "Desktop uses diagnosis-jobs; keep synchronous/regenerate compatibility. Cloud retry requires new review; offline fallback is explicit.",
    ),
    "experiments": (
        "Experiment/project state, revision, owned evidence and supported typed action validated server-side.",
        "Atomic start, one-active-test constraint, immutable completed results; user-recorded outcomes.",
        "Read-only firmware snapshot/Git inspection; no compilation, flashing or hardware writes.",
        "Never convert model prose into authorization; preserve result obligation.",
    ),
    "checkpoints": (
        "Authenticated owner's checkpoint/report/project IDs; comparisons may intentionally span own projects.",
        "Checkpoint/report/jobs or coordinated full-data snapshots; some download/export routes have no ORM dependency.",
        "Private staged artifacts/download copies; extraction only into approved empty destination; full import is native/offline, not HTTP.",
        "Prefer restore-preview/restore-extract. Deprecated restore-dry-run is legacy extraction, retained for generated-client/tests; downloads pin verified bytes.",
    ),
    "settings": (
        "Authenticated local owner settings; key/provider allowlist; runtime identity reveals private paths only with token.",
        "Preferences/keychain operations; no project DB transaction.",
        "OS keychain/preferences; selected provider health sends an explicit bounded network request; no diagnosis generation here.",
        "Do not expose this interface to phones/LAN or reuse unrestricted launch token.",
    ),
    "capture": (
        "Inbox record ownership and explicit project/symptom/experiment checks; claimed source is never authenticated identity.",
        "Private bounded normalization/dedup/quota; explicit attachment reuses Evidence; watcher opt-in.",
        "Local JPEG/PNG normalization/private artifacts/preferences/folder watcher; no cloud upload from import.",
        "Authenticated wearable provenance is reserved/unavailable until physical SDK capture and scoped bridge are independently demonstrated.",
    ),
    "assistant": (
        "Project/conversation/context-version ownership; archived projects rejected; cross-project and cross-conversation references rejected; local review and outbound-candidate bridges verify snapshot digest, current message/evidence identity, eligibility and selected file-backed evidence bytes (including images).",
        "Append-only local user notes/drafts, immutable canonical-JSON context snapshots, read-only local diagnosis-review previews and preview-only exact outbound-candidate previews; no project workflow, job, receipt, consent, provider or dispatch mutation.",
        "Local SQLite storage plus bounded read-only selected project evidence files for integrity checks and image metadata/preview; snapshots and candidate bindings hold references/checksums/manifests without file bytes or paths; no provider/network calls.",
        "Local storage, review and candidate previews only; candidate digest binds provider/model/settings, exact redacted serialization and image manifest but grants no consent; ordinary diagnosis approval remains authoritative and any send needs the separate explicit submission/consent gate.",
    ),
}


def normalized(path: str) -> str:
    path = re.sub(r"\$\{[^}]*\}|\{[^}]*\}", "{}", path.split("?")[0])
    return path.removeprefix("/api/v1")


def literals(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(
            part.value if isinstance(part, ast.Constant) else "{}"
            for part in node.values
        )
    return None


def generate() -> tuple[dict, str]:
    root = Path(tempfile.mkdtemp(prefix="lkg-endpoint-inventory-")).resolve()
    for name in list(os.environ):
        if name.startswith("LKG_"):
            del os.environ[name]
    os.environ.update(
        LKG_DATA_DIR=str(root),
        LKG_DATABASE_URL=f"sqlite:///{root / 'database/last-known-good.db'}",
        LKG_AI_PROVIDER="mock",
        LKG_SEED_DEMO_PROJECT="false",
        LKG_LAUNCH_TOKEN=secrets.token_hex(32),
    )
    from app.main import create_app
    from fastapi.routing import APIWebSocketRoute

    app = create_app()
    schema = app.openapi()
    tests: dict[tuple[str, str], set[str]] = {}
    for file in sorted((ROOT / "apps/backend/tests").glob("test_*.py")):
        for node in ast.walk(ast.parse(file.read_text())):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.args
            ):
                method = node.func.attr.upper()
                path = literals(node.args[0])
                if path and method in {
                    "GET",
                    "POST",
                    "PUT",
                    "PATCH",
                    "DELETE",
                    "WEBSOCKET_CONNECT",
                }:
                    tests.setdefault(
                        (
                            "WS" if method == "WEBSOCKET_CONNECT" else method,
                            normalized(path),
                        ),
                        set(),
                    ).add(str(file.relative_to(ROOT)))
    frontend: dict[str, set[str]] = {}
    for file in sorted((ROOT / "apps/desktop/src").rglob("*")):
        if file.suffix not in {".ts", ".tsx"} or "__tests__" in file.parts:
            continue
        for path in re.findall(r'["`](/[^"`\s]*)["`]', file.read_text()):
            frontend.setdefault(normalized(path), set()).add(
                str(file.relative_to(ROOT))
            )
    entries = []
    seen = set()

    def mounted(routes, prefix=""):
        for candidate in routes:
            original = getattr(candidate, "original_router", None)
            if original is not None:
                yield from mounted(
                    original.routes, prefix + candidate.include_context.prefix
                )
            else:
                yield candidate, prefix + candidate.path

    for route, route_path in mounted(app.routes):
        websocket = isinstance(route, APIWebSocketRoute)
        handler = getattr(route, "endpoint", None)
        if handler is None:
            continue
        source = inspect.getsource(handler)
        module = handler.__module__.split(".")[-1]
        methods = ["WS"] if websocket else sorted(getattr(route, "methods", set()))
        for method in methods:
            key = (method, route_path)
            if key in seen:
                raise ValueError(f"Duplicate operation {key}")
            seen.add(key)
            operation = (
                schema.get("paths", {}).get(route_path, {}).get(method.lower(), {})
            )
            policy = POLICIES.get(
                module,
                (
                    "Framework documentation route; no project resource.",
                    "No DB transaction.",
                    "No private artifact effects or external network.",
                    "Authenticated by global middleware; not a desktop product flow.",
                ),
            )
            if handler.__name__ == "submit_frozen_context_diagnosis_job":
                policy = (
                    "Explicit candidate digest, symptom and serial, project/conversation/version ownership, current eligibility and exact payload revalidation; request ID reserved once.",
                    "Atomic durable queued diagnosis job and one-use receipt; worker claims the receipt before inference and links result, no auto-replay after cancellation/restart.",
                    "Revalidates selected local files; the worker may call the explicitly approved provider using the bound candidate, otherwise rejects. Mock mode is simulated.",
                    "Require separate explicit confirmation per request. Never reuse a local review digest, bypass a stale or blocked candidate, or retry frozen approval.",
                )
            checks = sorted(
                set(
                    re.findall(
                        r"(?:[\w.]*get_project_or_404|[\w.]*get_capture|db\.get\([^\n]*?|[\w.]*validate[\w]*\([^\n]*?)(?=\n|\)|,)",
                        source,
                    )
                )
            )
            dependencies = getattr(
                getattr(route, "dependant", None), "dependencies", []
            )
            transaction = (
                "Commit/rollback + artifact callbacks before response (function-scoped get_db)."
                if any(
                    getattr(item.call, "__name__", "") == "get_db"
                    for item in dependencies
                )
                else (
                    "Short-lived project lookup; no ORM held during socket subscription."
                    if websocket
                    else "No injected ORM transaction; service-managed boundaries as noted."
                )
            )
            callers = sorted(frontend.get(normalized(route_path), ()))
            coverage = sorted(tests.get((method, normalized(route_path)), ()))
            entries.append(
                {
                    "method": method,
                    "path": route_path,
                    "handler": f"{handler.__module__}.{handler.__name__}",
                    "source": str(
                        Path(inspect.getsourcefile(handler)).relative_to(ROOT)
                    )
                    if handler.__module__.startswith("app.")
                    else "framework",
                    "request_schema": operation.get("requestBody", {}),
                    "parameters": operation.get("parameters", []),
                    "response_schema": (
                        {
                            "events": [
                                "serial_status: backend physical state/counters",
                                "serial_line: session_id, timestamp, content",
                                "serial_heartbeat: websocket_messages_dropped",
                            ],
                            "limits": "Receive-only; 8 subscribers/project, 15-second heartbeat, Uvicorn ping/timeout",
                        }
                        if websocket
                        else operation.get(
                            "responses",
                            {
                                "200": {
                                    "description": "Framework HTML/JSON documentation response"
                                }
                            },
                        )
                    ),
                    "authentication": "Public minimal readiness (origin still checked)"
                    if route_path == "/api/v1/health"
                    else (
                        "LaunchAuthMiddleware: lkg-auth + token subprotocol, allowed Origin"
                        if websocket
                        else "LaunchAuthMiddleware: per-launch Bearer + allowed Origin"
                    ),
                    "ownership": policy[0],
                    "observed_handler_checks": checks,
                    "transaction": transaction,
                    "side_effects": policy[1]
                    if method not in {"GET", "HEAD"}
                    else "Read/prepare response; see handler/service effects below.",
                    "filesystem_network": policy[2],
                    "errors": sorted(set(re.findall(r"status_code=(\d+)", source)))
                    + [
                        "401/403 global auth/origin; 422 schema validation; service errors/500 sanitized"
                    ],
                    "frontend_callers": callers,
                    "direct_test_call_sites": coverage,
                    "coverage_limit": "Static literal route references only; not measured branch coverage or a claim every behavior is tested.",
                    "missing_tests": "Review dynamic/native callers and failure branches; owner physical/provider/camera tests remain pending."
                    if coverage
                    else "No exact literal call-site match. May be covered indirectly; add targeted regression for changed behavior.",
                    "recommended_action": policy[3],
                    "deprecated": bool(operation.get("deprecated")),
                    "openapi_included": bool(operation),
                }
            )
    expected = {
        (method.upper(), path)
        for path, operations in schema["paths"].items()
        for method in operations
        if method.lower()
        in {"get", "post", "put", "patch", "delete", "head", "options"}
    }
    if not expected.issubset(seen):
        raise ValueError(f"Mounted route inventory is incomplete: {expected - seen}")
    native_source = (ROOT / "apps/desktop/src-tauri/src/main.rs").read_text()
    native = []
    for match in re.finditer(
        r"#\[tauri::command\]\s*((?:async\s+)?fn\s+(\w+)[^{]+)\{", native_source
    ):
        name = match[2]
        callers = [
            str(file.relative_to(ROOT))
            for file in (ROOT / "apps/desktop/src").rglob("*")
            if file.suffix in {".ts", ".tsx"}
            and re.search(rf"[\"\']{name}[\"\']", file.read_text())
        ]
        native.append(
            {
                "command": name,
                "signature": " ".join(match[1].split()),
                "source_line": native_source[: match.start()].count("\n") + 1,
                "frontend_callers": callers,
                "boundary": "Tauri command IPC in the local application; not HTTP or wearable API.",
                "effects": (
                    "Reversible, fixed main-window size/position/pin preset. No IDE access, filesystem, hardware or provider effects. Never expose to gateway."
                    if name == "set_bench_overlay"
                    else "Explicit bounded plain-text local speech using a fixed installed macOS voice; cancel on navigation/quit. No network, recording, file or hardware access. Never expose to gateway."
                    if name == "local_benchmark_readback"
                    else "Offline app/process/folder-picker/recovery operation; run_recovery_action owns import/reset/restore confirmation and instance-lock lifecycle. Never expose to gateway."
                ),
            }
        )
    inventory = {
        "version": app.version,
        "operations": sorted(entries, key=lambda e: (e["path"], e["method"])),
        "native_commands": native,
    }
    lines = [
        "# API endpoint and native interface audit",
        "",
        f"Generated from actual mounted application + OpenAPI, version `{app.version}`. Run `.venv/bin/python scripts/audit-endpoints.py --check` for drift.",
        "",
        "## Boundaries and coverage method",
        "",
        "All private operations use the single-owner per-launch middleware; there is no multi-tenant account model. OpenAPI now advertises Bearer security; health is minimal/public. WebSockets are separately inventoried. CORS OPTIONS is middleware-only, origin-restricted preflight, not a private data operation. Framework docs/OpenAPI endpoints are authenticated too.",
        "",
        "Direct test references and frontend literals are conservative static evidence, not execution/branch coverage. Generated TS clients expose all OpenAPI operations but are not counted as active UI callers. Paths assembled dynamically can be missed; missing matches are review items, not proof an endpoint is unused. Expected errors list handler literals plus shared validation/service errors; service-level errors are not exhaustively inferred.",
        "",
        "Deprecated restore-dry-run retains legacy extraction behavior; only generated-client/tests reference it directly. Use canonical read-only restore-preview and separately approved restore-extract. Full application import remains a native/offline operation under the instance lock, not an HTTP endpoint.",
        "",
        "Diagnosis sync/regenerate/jobs share orchestration. The UI prefers jobs. Cloud request receipts consume request IDs before I/O; interrupted cloud work cannot auto-retry. Explicit evidence deletion retains tombstones/IDs/checksums; content is gone (410) and current context excludes it. Import source labels remain unverified claims.",
        "",
        f"Inventory: **{len(entries)} HTTP-method/WebSocket operations**, **{len(native)} native commands**. No duplicate mounted method/path pairs found.",
        "",
    ]
    for e in inventory["operations"]:
        request = {"body": e["request_schema"], "parameters": e["parameters"]}
        lines += [
            f"## {e['method']} `{e['path']}`",
            "",
            f"- Handler: `{e['handler']}` (`{e['source']}`).",
            f"- Request schema / limits: `{json.dumps(request, sort_keys=True, separators=(',', ':'))}`.",
            f"- Response schema: `{json.dumps(e['response_schema'], sort_keys=True, separators=(',', ':'))}`.",
            f"- Authentication: {e['authentication']}.",
            f"- Ownership: {e['ownership']} Observed handler checks: `{'; '.join(e['observed_handler_checks']) or 'delegated/global'}`.",
            f"- Transaction: {e['transaction']}",
            f"- Side effects: {e['side_effects']}",
            f"- Filesystem/network: {e['filesystem_network']}",
            f"- Expected errors: {', '.join(e['errors'])}.",
            f"- Frontend callers: {', '.join('`' + p + '`' for p in e['frontend_callers']) or 'No exact active literal found; compatibility/native/dynamic review required'}.",
            f"- Existing direct test call sites: {', '.join('`' + p + '`' for p in e['direct_test_call_sites']) or 'None matched statically'}.",
            f"- Missing tests: {e['missing_tests']}",
            f"- Action: {e['recommended_action']}"
            + (" **Deprecated compatibility operation.**" if e["deprecated"] else ""),
            "",
        ]
    lines += [
        "## Native Tauri commands",
        "",
        "| Command / signature | Source | Caller | Boundary/effects |",
        "| --- | --- | --- | --- |",
    ]
    for n in native:
        lines.append(
            f"| `{n['signature']}` | `main.rs:{n['source_line']}` | {', '.join(n['frontend_callers']) or 'Inline startup/recovery UI in main.rs'} | {n['boundary']} {n['effects']} |"
        )
    lines += [
        "",
        "## Follow-up verification",
        "",
        "See the December 8 sprint report for actual regression results, hosted CI URLs, source/artifact identity and remaining physical/provider/signing gates. No unreferenced route was removed. No unrestricted desktop or native command is approved for wearable access.",
        "",
    ]
    return inventory, "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    inventory, markdown = generate()
    outputs = {
        ROOT / "docs/api-endpoint-inventory.json": json.dumps(
            inventory, indent=2, sort_keys=True
        )
        + "\n",
        ROOT / "docs/api-endpoint-audit.md": markdown,
    }
    for path, content in outputs.items():
        if args.check:
            if not path.exists() or path.read_text() != content:
                raise SystemExit(f"Endpoint audit drift: {path.name}")
        else:
            path.write_text(content)
    print(
        f"Audited {len(inventory['operations'])} operations and {len(inventory['native_commands'])} native commands"
    )
