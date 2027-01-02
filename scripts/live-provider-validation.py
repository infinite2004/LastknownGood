#!/usr/bin/env python3
"""Prepare first; execute at most one explicitly consented provider HTTP request."""

from __future__ import annotations

import argparse
import json
import math
import os
import secrets
import tempfile
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--provider", choices=("anthropic", "openai", "gemini"), required=True
    )
    parser.add_argument("--model", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--approve-context-sha")
    parser.add_argument("--budget-usd", type=float, default=0)
    parser.add_argument("--estimated-max-cost-usd", type=float, default=0)
    args = parser.parse_args()
    if args.execute and not (
        0 < args.estimated_max_cost_usd <= args.budget_usd
        and math.isfinite(args.budget_usd)
        and math.isfinite(args.estimated_max_cost_usd)
        and args.approve_context_sha
    ):
        parser.error(
            "Execution requires exact context approval and an owner-estimated worst-case cost within the authorized budget."
        )
    root = Path(tempfile.mkdtemp(prefix="lkg-live-provider-")).resolve()
    root.chmod(0o700)
    for key in list(os.environ):
        if key.startswith(("LKG_", "VITE_LKG_")):
            del os.environ[key]
    token = secrets.token_hex(32)
    os.environ.update(
        LKG_DATA_DIR=str(root),
        LKG_DATABASE_URL=f"sqlite:///{root / 'database/last-known-good.db'}",
        LKG_AI_PROVIDER=args.provider,
        LKG_AI_MODEL=args.model,
        LKG_OPENAI_MODEL=args.model,
        LKG_GEMINI_MODEL=args.model,
        LKG_PROVIDER_MAX_RETRIES="0",
        LKG_PROVIDER_TIMEOUT_SECONDS="20",
        LKG_SEED_DEMO_PROJECT="false",
        LKG_LAUNCH_TOKEN=token,
    )
    import httpx
    from app.main import create_app
    from app.services.diagnosis import service
    from app.services.diagnosis.anthropic_provider import AnthropicDiagnosisProvider
    from app.services.diagnosis.gemini_provider import GeminiDiagnosisProvider
    from app.services.diagnosis.openai_provider import OpenAIDiagnosisProvider
    from app.services.diagnosis.provider import DiagnosisProviderError
    from fastapi.testclient import TestClient

    class OneRequest(httpx.AsyncBaseTransport):
        used = 0

        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            if self.used >= 1:
                raise DiagnosisProviderError(
                    "The authorized one-request limit was reached; repair/retry was withheld.",
                    code="request_budget",
                )
            self.used += 1
            async with httpx.AsyncHTTPTransport(retries=0) as transport:
                response = await transport.handle_async_request(request)
                await response.aread()
                return response

    transport = OneRequest()
    providers = {
        "anthropic": AnthropicDiagnosisProvider,
        "openai": OpenAIDiagnosisProvider,
        "gemini": GeminiDiagnosisProvider,
    }
    with TestClient(
        create_app(), headers={"Authorization": f"Bearer {token}"}
    ) as client:
        identity = client.get("/api/v1/settings/runtime-identity").json()
        if identity["data_directory"] != str(root) or identity["database_path"] != str(
            root / "database/last-known-good.db"
        ):
            raise RuntimeError(
                "Disposable data isolation was not independently verified."
            )
        board = next(
            item
            for item in client.get("/api/v1/boards").json()
            if item["key"] == "esp32-s3"
        )
        project = client.post(
            "/api/v1/projects",
            json={
                "name": "Synthetic live-provider contract check",
                "board_profile_id": board["id"],
                "baud_rate": 115200,
            },
        ).json()
        pid = project["id"]
        client.post(
            f"/api/v1/projects/{pid}/observations",
            json={
                "type": "symptom",
                "content": "Synthetic fixture: serial output was interrupted. No physical cause is established. Request observational work only.",
            },
        )
        preview = client.post(
            f"/api/v1/projects/{pid}/diagnosis-context-preview", json={}
        ).json()
        report = {
            "provider": args.provider,
            "model": args.model,
            "live_request_executed": False,
            "max_http_requests": 1,
            "outbound_preview": preview,
            "authorized_budget_usd": args.budget_usd,
            "owner_estimated_max_cost_usd": args.estimated_max_cost_usd,
            "cost_limit_note": "A request-count cap is enforced. Dollar estimates are owner supplied; configure provider-side spending limits separately.",
        }
        if args.execute:
            if args.approve_context_sha != preview["preview_digest"]:
                raise RuntimeError(
                    "Prepared context/provider/model changed. Review the new preview before spending."
                )
            service.set_provider_for_tests(
                providers[args.provider](args.model, transport=transport)
            )
            try:
                response = client.post(
                    f"/api/v1/projects/{pid}/diagnoses",
                    json={
                        "approved_for_cloud": True,
                        "preview_digest": preview["preview_digest"],
                    },
                )
                report.update(
                    live_request_executed=transport.used > 0,
                    http_requests=transport.used,
                    status=response.status_code,
                    passed=response.status_code == 201,
                    error_code=response.headers.get("X-LKG-Error-Code"),
                )
            finally:
                service.set_provider_for_tests(None)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n")
        args.output.chmod(0o600)
        print(
            json.dumps(
                {
                    "report": str(args.output),
                    "preview_digest": preview["preview_digest"],
                    "live_requests": transport.used,
                }
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
