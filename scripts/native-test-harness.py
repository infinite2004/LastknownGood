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
import urllib.error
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

    def expect_http_error(
        path: str,
        payload: dict[str, Any] | None,
        status: int,
        method: str | None = None,
    ) -> None:
        try:
            api(path, payload, method)
        except urllib.error.HTTPError as error:
            if error.code != status:
                raise
        else:
            raise AssertionError(f"Expected HTTP {status} for {path}")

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
        # Exercise the new guided board records and frozen approval contract
        # against the actual packaged backend, not a source-only substitute.
        bench = api("/projects", {"name": "Synthetic guided native bench"})
        bench_id = bench["id"]
        bench_path = f"/projects/{bench_id}"
        revision = bench["revision"]
        api(
            bench_path,
            {
                "expected_revision": revision,
                "board_profile_id": board["id"],
                "power_source": "Synthetic USB",
            },
            "PATCH",
        )
        expect_http_error(
            bench_path,
            {"expected_revision": revision, "power_source": "Stale write"},
            409,
            "PATCH",
        )
        revision = api(f"{bench_path}/state")["project"]["revision"]
        component = api(
            f"{bench_path}/components",
            {"type": "Display", "expected_revision": revision},
        )
        expect_http_error(
            f"{bench_path}/pins",
            {
                "signal_name": "SDA",
                "board_pin": "GPIO17",
                "expected_revision": revision,
            },
            409,
        )
        revision = api(f"{bench_path}/state")["project"]["revision"]
        pin = api(
            f"{bench_path}/pins",
            {
                "signal_name": "SDA",
                "board_pin": "GPIO17",
                "component_id": component["id"],
                "expected_revision": revision,
            },
        )
        assert pin["verified"] is False and pin["voltage"] is None
        result["guided_board_revision_guard_passed"] = True
        symptom = api(
            f"{bench_path}/observations",
            {"type": "symptom", "content": "Synthetic display freezes"},
        )
        conversation = api(
            f"{bench_path}/conversations", {"title": "Synthetic frozen review"}
        )
        conversation_path = f"{bench_path}/conversations/{conversation['id']}"
        message = api(
            f"{conversation_path}/messages",
            {"kind": "note", "content": "Synthetic password=not-real note."},
        )
        image_bytes = io.BytesIO()
        Image.new("RGB", (16, 16), "grey").save(image_bytes, format="PNG")
        boundary = "lkg-" + secrets.token_hex(16)
        multipart = (
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="type"\r\n\r\nwiring_photo\r\n'
                f'--{boundary}\r\nContent-Disposition: form-data; name="title"\r\n\r\nSynthetic frozen bench image\r\n'
                f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="synthetic-frozen.png"\r\nContent-Type: image/png\r\n\r\n'
            ).encode()
            + image_bytes.getvalue()
            + f"\r\n--{boundary}--\r\n".encode()
        )
        evidence_request = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/v1{bench_path}/evidence",
            data=multipart,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
            },
        )
        with urllib.request.urlopen(evidence_request, timeout=10) as response:
            evidence = json.load(response)
        api(f"/evidence/{evidence['id']}", {"include_in_ai_context": True}, "PATCH")
        version = api(
            f"{conversation_path}/context-versions",
            {"message_ids": [message["id"]], "evidence_ids": [evidence["id"]]},
        )
        version_path = f"{conversation_path}/context-versions/{version['id']}"
        preview_body = {
            "symptom_observation_id": symptom["id"],
            "include_serial": False,
        }
        candidate = api(f"{version_path}/diagnosis-outbound-preview", preview_body)
        assert "not-real" not in json.dumps(candidate["context"])
        assert candidate["image_manifest"][0]["evidence_id"] == evidence["id"]
        submission = {
            **preview_body,
            "request_id": f"native-{secrets.token_hex(16)}",
            "approved": True,
            "candidate_approval_digest": candidate["candidate_approval_digest"],
        }
        jobs_path = f"{version_path}/diagnosis-jobs"
        expect_http_error(jobs_path, {**submission, "approved": False}, 409)
        expect_http_error(
            jobs_path, {**submission, "candidate_approval_digest": "0" * 64}, 409
        )
        job = api(jobs_path, submission)
        job_id = job["id"]
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            job = api(f"/jobs/{job_id}")
            if job["status"] in {"completed", "failed", "cancelled"}:
                break
            time.sleep(0.2)
        assert (
            job["status"] == "completed" and job["attempts"] == job["max_attempts"] == 1
        )
        expect_http_error(jobs_path, submission, 409)
        expect_http_error(f"/jobs/{job_id}/retry", None, 409, "POST")
        provenance = api(f"{bench_path}/state")["diagnosis_provenance"]
        assert (
            provenance["job_id"] == job_id
            and provenance["conversation_id"] == conversation["id"]
        )
        assert (
            provenance["context_version_id"] == version["id"]
            and provenance["diagnosis_id"] == job["result"]["diagnosis_id"]
        )
        citation = next(
            item
            for item in provenance["citations"]
            if item["evidence_id"] == evidence["id"]
        )
        assert (
            citation["reviewed"]
            and citation["availability"] == "current"
            and citation["checksum_matches_review"] is True
        )
        assert api(f"/projects/{pid}/state")["diagnosis_provenance"]["job_id"] is None
        result["frozen_approval_and_citation_passed"] = True
        # Native checkpoint recovery and report acceptance: operate only inside
        # the already identity-verified, disposable test root.
        firmware = root / "synthetic-firmware"
        firmware.mkdir()
        source = firmware / "main.ino"
        first_bytes = b"// Synthetic revision one\n"
        second_bytes = b"// Synthetic revision two\n"
        source.write_bytes(first_bytes)
        api(
            f"/projects/{pid}",
            {"firmware_path": str(firmware), "status": "working"},
            "PATCH",
        )
        first = api(f"/projects/{pid}/checkpoints", {"name": "Synthetic revision one"})
        source.write_bytes(second_bytes)
        second = api(f"/projects/{pid}/checkpoints", {"name": "Synthetic revision two"})
        compare = {
            "left_checkpoint_id": first["id"],
            "right_checkpoint_id": second["id"],
        }
        diff = api("/checkpoints/compare", compare)
        assert diff["differences"]["firmware"]["changed"] == ["main.ino"]
        expect_http_error(
            "/checkpoints/compare", {**compare, "right_checkpoint_id": first["id"]}, 422
        )
        api(bench_path, {"status": "working"}, "PATCH")
        foreign = api(f"{bench_path}/checkpoints", {"name": "Other project checkpoint"})
        expect_http_error(
            "/checkpoints/compare",
            {**compare, "right_checkpoint_id": foreign["id"]},
            404,
        )
        restore_path = f"/checkpoints/{first['id']}"
        destination = root / "synthetic-restored"
        preview = api(
            f"{restore_path}/restore-preview", {"destination": str(destination)}
        )
        assert preview["destination"] == str(destination) and not destination.exists()
        digest = first["archive_file_sha256"]
        assert preview["archive_file_sha256"] == digest
        approval = {
            "destination": str(destination),
            "archive_file_sha256": digest,
            "approved": True,
        }
        expect_http_error(
            f"{restore_path}/restore-extract", {**approval, "approved": False}, 409
        )
        expect_http_error(
            f"{restore_path}/restore-extract",
            {**approval, "archive_file_sha256": "0" * 64},
            409,
        )
        assert not destination.exists()
        assert (
            api(f"{restore_path}/restore-extract", approval)["verification"] == "passed"
        )
        assert (
            destination / "main.ino"
        ).read_bytes() == first_bytes and source.read_bytes() == second_bytes
        expect_http_error(f"{restore_path}/restore-extract", approval, 409)
        assert (destination / "main.ino").read_bytes() == first_bytes
        assert source.read_bytes() == second_bytes
        archives = list(root.rglob(f"checkpoint-{first['id']}.zip"))
        assert len(archives) == 1 and archives[0].resolve().is_relative_to(root)
        archive = archives[0]
        original_archive = archive.read_bytes()
        assert hashlib.sha256(original_archive).hexdigest() == digest
        import zipfile

        tamper_destination = root / "synthetic-tampered-restore"
        try:
            with zipfile.ZipFile(archive, "a") as zf:
                zf.comment = b"Synthetic changed archive bytes"
            expect_http_error(
                f"{restore_path}/restore-preview",
                {"destination": str(tamper_destination)},
                422,
            )
            expect_http_error(
                f"{restore_path}/restore-extract",
                {**approval, "destination": str(tamper_destination)},
                422,
            )
            assert not tamper_destination.exists()
        finally:
            with tempfile.NamedTemporaryFile(
                dir=archive.parent, delete=False
            ) as staged:
                staged.write(original_archive)
                staged.flush()
                os.fsync(staged.fileno())
                staged_path = Path(staged.name)
            try:
                os.replace(staged_path, archive)
            finally:
                staged_path.unlink(missing_ok=True)
        assert hashlib.sha256(archive.read_bytes()).hexdigest() == digest
        restored_preview = api(
            f"{restore_path}/restore-preview", {"destination": str(tamper_destination)}
        )
        assert restored_preview["archive_file_sha256"] == digest
        assert not tamper_destination.exists()
        result["checkpoint_verified_restore_and_tamper_guard_passed"] = True

        report_job = api(f"/projects/{pid}/report-jobs", {"format": "both"})
        report_job_id = report_job["id"]
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            report_job = api(f"/jobs/{report_job_id}")
            if report_job["status"] in {"completed", "failed", "cancelled"}:
                break
            time.sleep(0.2)
        assert report_job["status"] == "completed" and report_job["attempts"] == 1
        report_ids = report_job["result"]["report_ids"]
        assert len(report_ids) == 2

        report_baseline: dict[int, tuple[str, str]] = {}

        def verify_reports(*, initial: bool = False) -> None:
            jobs = api(f"/projects/{pid}/jobs")
            saved_job = next(j for j in jobs if j["id"] == report_job_id)
            assert (
                saved_job["status"] == "completed"
                and saved_job["result"]["report_ids"] == report_ids
            )
            assert all(j["id"] != report_job_id for j in api(f"{bench_path}/jobs"))
            formats = set()
            for rid in report_ids:
                path = f"/reports/{rid}"
                report = api(f"{path}?expected_project_id={pid}")
                formats.add(report["format"])
                checksum = report["checksum"]
                assert report["project_id"] == pid and len(checksum) == 64
                expect_http_error(f"{path}?expected_project_id={bench_id}", None, 404)
                expect_http_error(
                    f"{path}/download?expected_project_id={bench_id}", None, 404
                )
                expect_http_error(
                    f"{path}/download?expected_sha256={'0' * 64}", None, 409
                )
                request = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/v1{path}/download?expected_project_id={pid}&expected_sha256={checksum}",
                    headers={"Authorization": f"Bearer {token}"},
                )
                with urllib.request.urlopen(request, timeout=10) as response:
                    assert response.headers["x-lkg-sha256"] == checksum
                    downloaded = response.read()
                    assert (
                        downloaded
                        and hashlib.sha256(downloaded).hexdigest() == checksum
                    )
                    if report["format"] == "json":
                        assert isinstance(json.loads(downloaded), dict)
                    else:
                        assert "## Restoration Instructions" in downloaded.decode(
                            "utf-8"
                        )
                identity = (report["format"], checksum)
                if initial:
                    report_baseline[rid] = identity
                else:
                    assert report_baseline[rid] == identity
            assert formats == {"markdown", "json"}

        verify_reports(initial=True)
        result["report_scope_and_download_passed"] = True
        exported = api("/data-exports", {})
        export_path = root / "exports" / exported["filename"]
        assert export_path.is_file() and export_path.resolve().is_relative_to(root)
        assert (
            hashlib.sha256(export_path.read_bytes()).hexdigest() == exported["sha256"]
        )
        result["full_export_verified"] = True
        # Leave the fake peripheral active through shutdown. Never enumerate or
        # select a physical port: this mode explicitly enables only the test input.
        serial = api(
            f"/projects/{pid}/serial/connect",
            {"port": "FAKE-ESP32", "baud_rate": 115200},
        )
        sid = serial["id"]
        assert serial["port"] == "FAKE-ESP32" and serial["project_id"] == pid
        deadline = time.monotonic() + 15
        retained: list[dict[str, Any]] = []
        while time.monotonic() < deadline:
            retained = api(f"/serial/sessions/{sid}")
            if len(retained) >= 3:
                break
            time.sleep(0.2)
        assert [row["content"] for row in retained[:3]] == [
            "Boot OK",
            "init display",
            "refresh start",
        ]
        assert api(f"/projects/{pid}/serial/status")["active_session_id"] == sid
        result["fake_serial_live_passed"] = True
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
        # Restart the same unmodified fixture BEFORE importing its earlier
        # snapshot; otherwise retained serial data would be silently masked.
        (root / ".native-test-control.json").unlink(missing_ok=True)
        process = subprocess.Popen(
            [str(executable)],
            env=environment,
            stdout=log,
            stderr=log,
            start_new_session=True,
        )
        verify_identity()
        fresh_state = api(f"/projects/{pid}/serial/status")
        assert (
            fresh_state["state"] == "disconnected"
            and fresh_state["active_session_id"] is None
        )
        history = api(f"/projects/{pid}/serial/sessions")
        saved = next(row for row in history if row["id"] == sid)
        assert saved["ended_at"] is not None and saved["status"] in {"closed", "error"}
        assert api(f"/serial/sessions/{sid}")[: len(retained)] == retained
        assert api(f"{bench_path}/serial/sessions") == []
        result["fake_serial_shutdown_history_passed"] = True
        control = root / ".native-test-control.json"
        control.write_text(json.dumps({"action": "ui_quit", "token": token}))
        control.chmod(0o600)
        process.wait(timeout=30)
        assert process.returncode == 0 and lock_free(root / "settings/application.lock")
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
            verify_reports()
            result["report_persisted_after_import_and_restart"] = True
            restored_bench = api(f"{bench_path}/state")
            assert restored_bench["project"]["power_source"] == "Synthetic USB"
            assert len(restored_bench["components"]) == len(restored_bench["pins"]) == 1
            assert restored_bench["diagnosis_provenance"]["job_id"] == job_id
            assert api(f"/jobs/{job_id}")["status"] == "completed"
            expect_http_error(jobs_path, submission, 409)
            api(f"/evidence/{evidence['id']}", method="DELETE")
            tombstone = next(
                item
                for item in api(f"{bench_path}/state")["diagnosis_provenance"][
                    "citations"
                ]
                if item["evidence_id"] == evidence["id"]
            )
            assert (
                tombstone["availability"] == "removed"
                and tombstone["deleted_at"]
                and not tombstone["currently_included"]
            )
            expect_http_error(f"/evidence/{evidence['id']}/content", None, 410)
            result["frozen_history_restart_and_tombstone_passed"] = True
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
            # An actual damaged SQLite file in the disposable instance must
            # fail closed. Restore from the latest verified startup backup,
            # preserving the damaged bytes outside the selectable backup set.
            validate_root(root, default)
            database = root / "database/last-known-good.db"
            corrupt = b"synthetic unrecoverable SQLite header"
            # Ensure no outstanding DB connection or journal before injection.
            assert lock_free(root / "settings/application.lock")
            assert database.is_file() and not database.is_symlink()
            assert all(
                not Path(f"{database}{suffix}").exists()
                for suffix in ("-wal", "-shm", "-journal")
            )
            database.write_bytes(corrupt)
            control = root / ".native-test-control.json"
            control.unlink(missing_ok=True)
            status_path = root / "settings/startup-status.json"
            previous_status = status_path.read_bytes()
            process = subprocess.Popen(
                [str(executable)],
                env=environment,
                stdout=log,
                stderr=log,
                start_new_session=True,
            )
            deadline = time.monotonic() + 40
            while time.monotonic() < deadline:
                current_status = status_path.read_bytes()
                if current_status != previous_status:
                    state = json.loads(current_status)
                    if state["phase"] == "failed":
                        break
                    assert state["phase"] != "ready", (
                        "Corrupt fixture unexpectedly became ready"
                    )
                time.sleep(0.2)
            else:
                raise RuntimeError(
                    "Corrupt fixture did not reach explicit failure state"
                )
            assert state["error_code"] == "database_corrupt" and state["ready"] is False
            assert database.read_bytes() == corrupt
            deadline = time.monotonic() + 10
            while (
                not lock_free(root / "settings/application.lock")
                and time.monotonic() < deadline
            ):
                time.sleep(0.2)
            assert lock_free(root / "settings/application.lock")
            result["corrupt_startup_failed_closed"] = True
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                process.wait(timeout=15)
            assert lock_free(root / "settings/application.lock")
            recovered = subprocess.run(
                [str(sidecar), "--recovery-action", "restore-latest"],
                check=False,
                env=environment,
                capture_output=True,
                text=True,
                timeout=30,
            )
            assert recovered.returncode == 0, "Native recovery command failed"
            receipt = json.loads(recovered.stdout.strip().splitlines()[-1])
            assert receipt["status"] == "ok"
            preserved = Path(receipt["safety_backup"]).resolve()
            assert (
                preserved.is_relative_to(root)
                and preserved.parent.name == "damaged-pre-restore"
            )
            assert (preserved / "source.sqlite3").read_bytes() == corrupt
            result["corrupt_database_preserved"] = True
            process = subprocess.Popen(
                [str(executable)],
                env=environment,
                stdout=log,
                stderr=log,
                start_new_session=True,
            )
            verify_identity()
            assert api(f"/projects/{pid}/state")["last_checkpoint"] is not None
            verify_reports()
            result["corrupt_database_restored_and_restarted"] = True
            control.write_text(json.dumps({"action": "ui_quit", "token": token}))
            control.chmod(0o600)
            process.wait(timeout=30)
            assert process.returncode == 0 and lock_free(
                root / "settings/application.lock"
            )
        return result
    finally:
        try:
            # Only signal the process group while the supervised leader is
            # still alive. A reaped PID/PGID is not a safe identity.
            if process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=5)
            deadline = time.monotonic() + 15
            while (
                not lock_free(root / "settings/application.lock")
                and time.monotonic() < deadline
            ):
                time.sleep(0.2)
            result["sidecar_lock_released"] = lock_free(
                root / "settings/application.lock"
            )
            if not result["sidecar_lock_released"]:
                raise RuntimeError(
                    "Isolated sidecar lock remains held; inspect the supervised test before retrying."
                )
        finally:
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
