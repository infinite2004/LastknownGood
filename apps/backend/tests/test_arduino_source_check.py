"""Explicit saved-sketch checks share the external collector's hash format."""

import hashlib
import json
from pathlib import Path
from typing import Any


def _check(client: Any, project: Any, root: Path) -> str:
    root.mkdir()
    assert client.patch(f"/api/v1/projects/{project['id']}", json={"firmware_path": str(root)}).status_code == 200
    return f"/api/v1/projects/{project['id']}/arduino-source/check"


def test_fingerprint_matches_legacy_sketch_tree_and_changes(client: Any, project: Any, tmp_path: Path) -> None:
    root = tmp_path / "TestSketch"
    route = _check(client, project, root)
    assert client.post(route).status_code == 409
    main = root / "TestSketch.ino"
    main.write_text("void setup() {}\n// private source marker\n")
    header = root / "pins.h"
    header.write_text("#define PIN 4\n")
    expected = hashlib.sha256(
        json.dumps(
            sorted((p.name, hashlib.sha256(p.read_bytes()).hexdigest()) for p in (main, header)), separators=(",", ":"), ensure_ascii=False
        ).encode()
    ).hexdigest()
    result = client.post(route)
    assert result.status_code == 200, result.text
    checked = result.json()
    assert checked["source_sha256"] == expected
    assert checked["project_id"] == project["id"]
    assert "private source marker" not in result.text
    assert checked["scope"].startswith("Saved disk bytes")
    header.write_text("#define PIN 5\n")
    changed = client.post(route).json()
    assert changed["source_sha256"] != expected
    assert changed["files"][0]["sha256"] == checked["files"][0]["sha256"]


def test_scan_rejects_links_unrelated_and_unsupported_files(client: Any, project: Any, tmp_path: Path) -> None:
    root = tmp_path / "TestSketch"
    route = _check(client, project, root)
    (root / "TestSketch.ino").write_text("void setup() {}")
    external = tmp_path / "secret.h"
    external.write_text("private")
    link = root / "secret.h"
    link.symlink_to(external)
    assert client.post(route).status_code == 409
    link.unlink()
    import os

    os.link(external, link)
    assert client.post(route).status_code == 409
    link.unlink()
    unsupported = root / ".DS_Store"
    unsupported.write_bytes(b"not source")
    assert client.post(route).status_code == 409
    unsupported.unlink()
    other = client.post("/api/v1/projects", json={"name": "Other", "firmware_path": str(root)})
    assert other.status_code == 201
    assert client.post(route).status_code == 409
