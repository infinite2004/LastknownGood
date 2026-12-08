#!/usr/bin/env python3
"""Supervise only a new isolated native instance; never open an ordinary app.

UI-command quit exercises the WebView→native quit handler. Forced termination is
reported separately. Neither is a claim of human Finder/camera validation.
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import secrets
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any


def validate_root(root: Path, default: Path) -> None:
    temporary = Path(tempfile.gettempdir()).resolve()
    if (
        not root.is_absolute()
        or root != root.resolve()
        or not root.is_dir()
        or root == temporary
        or not root.is_relative_to(temporary)
        or root == default
        or default.is_relative_to(root)
        or root.is_relative_to(default)
    ):
        raise ValueError(
            "Refusing default, unsafe, aliased or non-disposable native test data."
        )
    marker = root / ".native-test-owner"
    if (
        marker.is_symlink()
        or not marker.is_file()
        or root.stat().st_uid != os.getuid()
        or marker.stat().st_uid != os.getuid()
        or root.stat().st_mode & 0o077
        or marker.stat().st_mode & 0o077
    ):
        raise ValueError("A private disposable root and ownership marker are required.")


def tree_fingerprint(root: Path) -> str:
    digest = hashlib.sha256()
    if not root.exists():
        return "absent"
    for base, directories, files in os.walk(root, followlinks=False):
        directories.sort()
        for name in sorted([*directories, *files]):
            path = Path(base) / name
            digest.update(path.relative_to(root).as_posix().encode())
            if path.is_symlink():
                digest.update(os.readlink(path).encode())
            elif path.is_file():
                with path.open("rb") as handle:
                    for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                        digest.update(chunk)
    return digest.hexdigest()


def lock_free(path: Path) -> bool:
    if not path.exists():
        return True
    with path.open("rb") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            return True
        except BlockingIOError:
            return False


def run_case(
    executable: Path, mode: str, default: Path, review_seconds: int = 0
) -> dict[str, Any]:
    root = Path(tempfile.mkdtemp(prefix="lkg-native-sprint-")).resolve()
    root.chmod(0o700)
    marker = root / ".native-test-owner"
    marker.write_text(secrets.token_hex(32))
    marker.chmod(0o600)
    (root / "database").mkdir(mode=0o700)
    validate_root(root, default)
    token = secrets.token_hex(32)
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("LKG_", "VITE_LKG_"))
    }
    for key in (
        "ANTHROPIC_API_KEY",
        "OPENAI_API_KEY",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
    ):
        environment.pop(key, None)
    environment.update(
        LKG_DATA_DIR=str(root),
        LKG_DATABASE_URL=f"sqlite:///{root / 'database/last-known-good.db'}",
        LKG_NATIVE_TEST_MODE="1",
        LKG_NATIVE_TEST_TOKEN=token,
        LKG_AI_PROVIDER="mock",
        LKG_ENABLE_FAKE_SERIAL="true",
        LKG_SEED_DEMO_PROJECT="false",
        LKG_CAPTURE_INBOX_ENABLED="false",
    )
    baseline = tree_fingerprint(default)
    result: dict[str, Any] = {
        "mode": mode,
        "data_root": str(root),
        "effective_root_verified": False,
        "workflow_passed": False,
        "normal_ui_command_quit": False,
        "forced_termination": False,
    }
    log = (root / "native.log").open("w")
    process = subprocess.Popen(
        [str(executable)],
        env=environment,
        stdout=log,
        stderr=log,
        start_new_session=True,
    )
    port: int | None = None

    def api(
        path: str, payload: dict[str, Any] | None = None, method: str | None = None
    ) -> Any:
        assert port is not None
        request = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/v1{path}",
            data=json.dumps(payload).encode() if payload is not None else None,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            method=method,
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.load(response) if response.status != 204 else None

    def verify_identity() -> None:
        nonlocal port
        result["effective_root_verified"] = False
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            text = (root / "native.log").read_text(errors="replace")
            import re

            matches = re.findall(r"Uvicorn running on http://127\.0\.0\.1:(\d+)", text)
            if matches:
                port = int(matches[-1])
                try:
                    identity = api("/settings/runtime-identity")
                    if identity["data_directory"] != str(root) or identity[
                        "database_path"
                    ] != str(root / "database/last-known-good.db"):
                        raise RuntimeError(
                            "Effective native data directory mismatch; no mutation is permitted."
                        )
                    if (
                        identity["provider"] != "mock"
                        or not identity["native_test_mode"]
                    ):
                        raise RuntimeError("Native test runtime is not isolated/mock.")
                    build = identity.get("build", {})
                    if not build.get("available"):
                        raise RuntimeError("Frozen build provenance is missing.")
                    import importlib.util

                    spec = importlib.util.spec_from_file_location(
                        "lkg_provenance",
                        Path(__file__).with_name("build-provenance.py"),
                    )
                    assert spec is not None and spec.loader is not None
                    provenance = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(provenance)
                    if build["backend_source_sha256"] != provenance.backend_digest():
                        raise RuntimeError(
                            "The packaged backend differs from current source; rebuild before testing."
                        )
                    result["frozen_source_verified"] = True
                    result["build"] = build
                    result["backend_pid"] = identity["pid"]
                    result["effective_root_verified"] = True
                    break
                except (OSError, ValueError):
                    pass
            if process.poll() is not None:
                raise RuntimeError("Native instance exited before isolated readiness.")
            time.sleep(0.2)
        if not result["effective_root_verified"]:
            raise RuntimeError(
                "Native readiness timed out; no test mutations performed."
            )

    try:
        verify_identity()
        assert api("/projects") == [], (
            "New disposable root must not contain prior projects"
        )
        boards = api("/boards")
        board = next(item for item in boards if item["key"] == "esp32-s3")
        project = api(
            "/projects",
            {
                "name": "Isolated native workflow",
                "board_profile_id": board["id"],
                "baud_rate": 115200,
            },
        )
        pid = project["id"]
        api(
            f"/projects/{pid}/observations",
            {"type": "symptom", "content": "Synthetic serial observation"},
        )
        api("/capture-inbox/settings", {"enabled": True, "watch_path": None}, "PUT")
        import io

        from PIL import Image

        pixels = Image.new("RGB", (120, 80), "blue")
        image_bytes = io.BytesIO()
        exif = Image.Exif()
        exif[274] = 6
        exif[270] = "synthetic transfer metadata"
        pixels.save(image_bytes, format="JPEG", exif=exif)
        boundary = "lkg-" + secrets.token_hex(16)
        multipart = (
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="synthetic-glasses.jpg"\r\n'
                "Content-Type: image/jpeg\r\n\r\n"
            ).encode()
            + image_bytes.getvalue()
            + f"\r\n--{boundary}--\r\n".encode()
        )
        photo_request = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/v1/capture-inbox/items",
            data=multipart,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
            },
        )
        with urllib.request.urlopen(photo_request, timeout=10) as response:
            capture = json.load(response)
        assert (capture["width"], capture["height"]) == (80, 120)
        api(
            f"/capture-inbox/items/{capture['id']}/attach",
            {"project_id": pid, "include_in_ai_context": True},
        )
        preview = api(f"/projects/{pid}/diagnosis-context-preview", {})
        assert preview["image_count"] == 1 and preview["transmission_required"] is False
        result["synthetic_capture_review_and_context_passed"] = True
        diagnosis = api(f"/projects/{pid}/diagnoses", {})
        eid = diagnosis["proposed_experiment_id"]
        api(f"/experiments/{eid}/start", {"confirm_caution": True})
        api(
            f"/experiments/{eid}/complete",
            {
                "outcome": "Synthetic observation recorded",
                "hypothesis_effect": "supports",
            },
        )
        api(f"/projects/{pid}", {"status": "working"}, "PATCH")
        checkpoint = api(
            f"/projects/{pid}/checkpoints", {"name": "Native synthetic checkpoint"}
        )
        assert checkpoint["verification_status"] == "passed"
        result["workflow_passed"] = True
        assert diagnosis["visual_inspection"]["quality"] == "not_analyzed"
        exported = api("/data-exports", {})
        export_path = root / "exports" / exported["filename"]
        assert export_path.is_file() and export_path.resolve().is_relative_to(root)
        assert (
            hashlib.sha256(export_path.read_bytes()).hexdigest() == exported["sha256"]
        )
        result["full_export_verified"] = True
        if mode == "normal" and review_seconds:
            for _ in range(review_seconds):
                if process.poll() is not None:
                    raise RuntimeError(
                        "The supervised app exited during native review."
                    )
                time.sleep(1)
        if mode == "normal":
            control = root / ".native-test-control.json"
            control.write_text(json.dumps({"action": "ui_quit", "token": token}))
            control.chmod(0o600)
            process.wait(timeout=30)
            state = json.loads((root / "settings/startup-status.json").read_text())
            result["normal_ui_command_quit"] = (
                process.returncode == 0 and state["phase"] == "stopped"
            )
            if not result["normal_ui_command_quit"]:
                raise RuntimeError(
                    "UI-command quit did not finish the backend shutdown lifecycle."
                )
        else:
            os.kill(process.pid, signal.SIGKILL)
            process.wait(timeout=10)  # reap the exact owner before orphan monitoring
            result["forced_termination"] = True
        deadline = time.monotonic() + 15
        while (
            not lock_free(root / "settings/application.lock")
            and time.monotonic() < deadline
        ):
            time.sleep(0.2)
        result["sidecar_lock_released"] = lock_free(root / "settings/application.lock")
        if not result["sidecar_lock_released"]:
            raise RuntimeError("A supervised sidecar retained its data lock.")
        if mode == "normal":
            validate_root(root, default)
            sidecar = executable.parent / "lkg-backend"
            imported = subprocess.run(
                [
                    str(sidecar),
                    "--recovery-action",
                    "import",
                    "--archive",
                    str(export_path),
                    "--confirm",
                    "IMPORT",
                ],
                env=environment,
                check=False,
                capture_output=True,
                text=True,
                timeout=30,
            )
            if imported.returncode != 0:
                raise RuntimeError(
                    "Isolated offline import failed; consult the private recovery result."
                )
            assert (
                json.loads(imported.stdout.strip().splitlines()[-1])["status"] == "ok"
            )
            result["offline_import_passed"] = True
            (root / ".native-test-control.json").unlink(missing_ok=True)
            process = subprocess.Popen(
                [str(executable)],
                env=environment,
                stdout=log,
                stderr=log,
                start_new_session=True,
            )
            verify_identity()
            restored = api(f"/projects/{pid}/state")
            assert (
                restored["last_checkpoint"] is not None
                and restored["evidence_count"] == 1
            )
            assert len(api("/capture-inbox/items")) == 1
            result["restart_history_and_capture_passed"] = True
            (root / ".native-test-control.json").write_text(
                json.dumps({"action": "ui_quit", "token": token})
            )
            process.wait(timeout=30)
            assert process.returncode == 0
            assert (
                json.loads((root / "settings/startup-status.json").read_text())["phase"]
                == "stopped"
            )
            result["sidecar_lock_released"] = lock_free(
                root / "settings/application.lock"
            )
            assert result["sidecar_lock_released"]
        return result
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=5)
        if not lock_free(root / "settings/application.lock"):
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        log.close()
        result["real_data_unchanged"] = tree_fingerprint(default) == baseline
        (root / "test-result.json").write_text(json.dumps(result, indent=2))
        if not result["real_data_unchanged"]:
            raise RuntimeError(
                "Default data changed during the test; stop and investigate without automatic restoration."
            )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", required=True, type=Path)
    parser.add_argument("--mode", choices=("normal", "forced", "both"), default="both")
    parser.add_argument(
        "--review-seconds", type=int, choices=range(301), default=0, metavar="0..300"
    )
    args = parser.parse_args()
    if sys.platform != "darwin":
        raise SystemExit("Native macOS validation requires macOS.")
    app = args.app
    if app != app.resolve() or app.is_symlink():
        raise SystemExit("Use the canonical app path, not a symlink or alias.")
    executable = app / "Contents/MacOS/lastknowngood"
    if not executable.is_file():
        raise SystemExit("The app executable is missing.")
    default = (Path.home() / "Library/Application Support/LastKnownGood").resolve()
    if not lock_free(default / "settings/application.lock"):
        raise SystemExit(
            "Close the ordinary application before native isolation validation."
        )
    results = [
        run_case(executable, mode, default, args.review_seconds)
        for mode in (("normal", "forced") if args.mode == "both" else (args.mode,))
    ]
    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
