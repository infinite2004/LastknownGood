#!/usr/bin/env python3
"""Supervise a mock-only disposable sidecar; never inherit database settings."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import secrets
import signal
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location(
        "native_guard", Path(__file__).with_name("native-test-harness.py")
    )
    assert spec and spec.loader
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    default = (Path.home() / "Library/Application Support/LastKnownGood").resolve()
    root = Path(tempfile.mkdtemp(prefix="lkg-sidecar-smoke-")).resolve()
    root.chmod(0o700)
    marker = root / ".native-test-owner"
    marker.write_text(secrets.token_hex(32))
    marker.chmod(0o600)
    guard.validate_root(root, default)
    if not guard.lock_free(default / "settings/application.lock"):
        raise RuntimeError("Close the ordinary app before isolated sidecar validation.")
    baseline = guard.tree_fingerprint(default)
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("LKG_", "VITE_LKG_"))
    }
    for key in (
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
    ):
        env.pop(key, None)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    token = secrets.token_hex(32)
    env.update(
        LKG_DATA_DIR=str(root),
        LKG_DATABASE_URL=f"sqlite:///{root / 'database/last-known-good.db'}",
        LKG_PORT=str(port),
        LKG_LAUNCH_TOKEN=token,
        LKG_NATIVE_TEST_MODE="1",
        LKG_AI_PROVIDER="mock",
        LKG_SEED_DEMO_PROJECT="false",
    )
    with (root / "sidecar.log").open("w") as log:
        process = subprocess.Popen(
            [str(args.binary.resolve())],
            env=env,
            stdout=log,
            stderr=log,
            start_new_session=True,
        )
        try:
            deadline = time.monotonic() + 40
            identity = None
            while time.monotonic() < deadline and process.poll() is None:
                try:
                    request = urllib.request.Request(
                        f"http://127.0.0.1:{port}/api/v1/settings/runtime-identity",
                        headers={"Authorization": f"Bearer {token}"},
                    )
                    with urllib.request.urlopen(request, timeout=1) as response:
                        identity = json.load(response)
                    break
                except (OSError, ValueError):
                    time.sleep(0.2)
            if (
                identity is None
                or identity["data_directory"] != str(root)
                or identity["database_path"]
                != str(root / "database/last-known-good.db")
                or identity["provider"] != "mock"
                or not identity["native_test_mode"]
            ):
                raise RuntimeError(
                    "Effective isolated runtime identity was not verified."
                )
            provenance_spec = importlib.util.spec_from_file_location(
                "provenance", Path(__file__).with_name("build-provenance.py")
            )
            assert provenance_spec and provenance_spec.loader
            provenance = importlib.util.module_from_spec(provenance_spec)
            provenance_spec.loader.exec_module(provenance)
            if (
                identity["build"].get("backend_source_sha256")
                != provenance.backend_digest()
            ):
                raise RuntimeError("Frozen sidecar differs from current source.")
            # Signal only the authenticated Python PID in this owned process group.
            backend_pid = int(identity["pid"])
            if os.getpgid(backend_pid) != process.pid:
                raise RuntimeError(
                    "Backend process is outside the supervised process group."
                )
            os.kill(backend_pid, signal.SIGTERM)
            process.wait(timeout=25)
            if json.loads((root / "settings/startup-status.json").read_text())[
                "phase"
            ] != "stopped" or not guard.lock_free(root / "settings/application.lock"):
                raise RuntimeError("Sidecar did not complete graceful shutdown.")
            print(
                json.dumps(
                    {
                        "passed": True,
                        "frozen_source_verified": True,
                        "binary_sha256": hashlib.sha256(
                            args.binary.read_bytes()
                        ).hexdigest(),
                    }
                )
            )
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=5)
            if guard.tree_fingerprint(default) != baseline:
                raise RuntimeError(
                    "Ordinary data changed; investigate without automatic restoration."
                )


if __name__ == "__main__":
    main()
