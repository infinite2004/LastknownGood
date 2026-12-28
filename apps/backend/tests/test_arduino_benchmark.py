"""Project-scoped compile evidence comparison, no hardware or provider."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.domain.arduino_source import aggregate_fingerprint, capture_sketch


def _receipt(sketch: Path, *, success: bool, **overrides: Any) -> dict[str, Any]:
    files = capture_sketch(sketch)
    receipt = {
        "format": "lkg-external-build-receipt-v2",
        "recorded_at": datetime.now(UTC).isoformat(),
        "tool": "arduino-cli",
        "tool_version": "1.6.0",
        "board_fqbn": "arduino:avr:uno",
        "platform_version": "1.8.8",
        "sketch": sketch.name + ".ino",
        "source_sha256": aggregate_fingerprint(files),
        "source_scope": "sketch-tree",
        "source_files": files,
        "exit_code": 0 if success else 1,
        "success": success,
        "error_class": "none" if success else "build_failed",
        "error": "" if success else "External build failed",
        "upload_performed": False,
        "physical_test_performed": False,
    }
    receipt.update(overrides)
    return receipt


def _attach(client: Any, pid: int, receipt: dict[str, Any]) -> dict[str, Any]:
    r = client.post(
        f"/api/v1/projects/{pid}/evidence",
        data={"type": "error_message", "title": "Compile receipt", "include_in_ai_context": "false"},
        files={"file": ("build.json", json.dumps(receipt).encode(), "application/json")},
    )
    assert r.status_code == 201, r.text
    return r.json()


def _setup(client: Any, project: Any, tmp_path: Path) -> tuple[Path, str]:
    sketch = tmp_path / "Sketch"
    sketch.mkdir()
    (sketch / "Sketch.ino").write_text("void setup() {}\nvoid loop() {}\n")
    (sketch / "pins.h").write_text("#define PIN 4\n")
    pid = project["id"]
    assert client.patch(f"/api/v1/projects/{pid}", json={"firmware_path": str(sketch)}).status_code == 200
    return sketch, f"/api/v1/projects/{pid}/arduino-benchmark/compare"


def _compare(client: Any, url: str, left: Any, right: Any) -> Any:
    return client.post(url, json={"baseline_evidence_id": left["id"], "candidate_evidence_id": right["id"]})


def test_compare_reports_exact_changed_files_and_safe_next_test(client: Any, project: Any, tmp_path: Path) -> None:
    sketch, url = _setup(client, project, tmp_path)
    left = _attach(client, project["id"], _receipt(sketch, success=True))
    (sketch / "pins.h").write_text("#define PIN invalid\n")
    right = _attach(client, project["id"], _receipt(sketch, success=False))
    r = _compare(client, url, left, right)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["source_relation"] == "changed" and out["changed_files"] == ["pins.h"]
    assert out["candidate_saved_bytes"] == "match" and out["toolchain_relation"] == "same_reported"
    assert out["baseline_outcome"] == "reported_success" and out["candidate_outcome"] == "reported_failure"
    assert "Do not change wiring" in out["next_safe_test"]
    assert out["added_files"] == out["removed_files"] == []
    (sketch / "pins.h").write_text("#define PIN 6\n")
    assert _compare(client, url, left, right).json()["candidate_saved_bytes"] == "changed"


def test_architecture_and_board_mismatch_prevent_false_source_conclusion(client: Any, project: Any, tmp_path: Path) -> None:
    sketch, url = _setup(client, project, tmp_path)
    left = _attach(client, project["id"], _receipt(sketch, success=True))
    host = _attach(client, project["id"], _receipt(sketch, success=False, error_class="host_toolchain_architecture"))
    out = _compare(client, url, left, host).json()
    assert out["source_relation"] == "same" and "host compatibility" in out["next_safe_test"]
    other = _attach(client, project["id"], _receipt(sketch, success=False, board_fqbn="esp32:esp32:esp32c3"))
    out = _compare(client, url, left, other).json()
    assert out["toolchain_relation"] == "different" and "Confirm board" in out["next_safe_test"]
    assert _compare(client, url, host, other).status_code == 409


def test_benchmark_rejects_cross_project_tombstones_and_malformed_manifests(client: Any, project: Any, tmp_path: Path) -> None:
    sketch, url = _setup(client, project, tmp_path)
    left = _attach(client, project["id"], _receipt(sketch, success=True))
    invalid = _attach(client, project["id"], _receipt(sketch, success=False, source_sha256="a" * 64))
    assert _compare(client, url, left, invalid).status_code == 422
    second = client.post("/api/v1/projects", json={"name": "Other"}).json()
    other = _attach(client, second["id"], _receipt(sketch, success=False))
    assert _compare(client, url, left, other).status_code == 404
    right = _attach(client, project["id"], _receipt(sketch, success=False))
    assert _compare(client, url, left, left).status_code == 409
    artifact = Path(right["file_path"])
    artifact.write_bytes(b"tampered")
    assert _compare(client, url, left, right).status_code == 409
    assert client.delete(f"/api/v1/evidence/{right['id']}").status_code == 204
    assert _compare(client, url, left, right).status_code == 404


def test_legacy_manifest_unavailable_and_unknown_platform_labeled(client: Any, project: Any, tmp_path: Path) -> None:
    sketch, url = _setup(client, project, tmp_path)
    left_rec = _receipt(sketch, success=True, format="lkg-external-build-receipt-v1")
    left_rec.pop("source_files")
    left = _attach(client, project["id"], left_rec)
    (sketch / "pins.h").write_text("#define PIN 7\n")
    right = _attach(client, project["id"], _receipt(sketch, success=False, platform_version=None))
    out = _compare(client, url, left, right).json()
    assert not out["manifest_available"] and out["source_relation"] == "changed" and out["changed_files"] == []
    assert out["toolchain_relation"] == "unverified" and "Confirm board" in out["next_safe_test"]


def test_save_exact_benchmark_is_idempotent_and_refuses_changed_source(client: Any, project: Any, tmp_path: Path) -> None:
    sketch, url = _setup(client, project, tmp_path)
    left = _attach(client, project["id"], _receipt(sketch, success=True))
    (sketch / "pins.h").write_text("#define PIN broken\n")
    right = _attach(client, project["id"], _receipt(sketch, success=False))
    comparison = _compare(client, url, left, right).json()
    save = url.removesuffix("/compare") + "/save"
    body = {"baseline_evidence_id": left["id"], "candidate_evidence_id": right["id"], "comparison_sha256": comparison["comparison_sha256"]}
    result = client.post(save, json=body)
    assert result.status_code == 200, result.text
    evidence = result.json()
    assert evidence["include_in_ai_context"] is False and evidence["project_id"] == project["id"]
    assert json.loads(evidence["extracted_text"])["result"]["changed_files"] == ["pins.h"]
    assert client.post(save, json=body).json()["id"] == evidence["id"]
    (sketch / "pins.h").write_text("#define PIN 6\n")
    assert client.post(save, json=body).status_code == 409
    assert client.delete(f"/api/v1/evidence/{right['id']}").status_code == 204
    assert client.post(save, json=body).status_code == 404
