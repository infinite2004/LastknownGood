from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("release_verification", ROOT / "scripts/verify-release-assets.py")
assert spec and spec.loader
verification = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verification)
VERSION = "0.1.0-alpha.5"
COMMIT = "a" * 40


def stage(root: Path, mutate=None):
    names = [
        f"LastKnownGood-v{VERSION}-macos-arm64.dmg",
        "release-notes.md",
        "installation-guide.md",
        "supported-hardware.md",
        "known-limitations.md",
        "privacy-and-data.md",
        "upgrade-and-rollback.md",
    ]
    for name in names:
        (root / name).write_bytes(b"synthetic fixture; not a signed artifact")
    manifest = {
        "schema_version": 1,
        "architecture": "arm64",
        "version": VERSION,
        "source_commit": COMMIT,
        "source_dirty": False,
        "distribution_verified": True,
        "backend_build": {"source_commit": COMMIT, "source_dirty": False, "backend_source_sha256": "b" * 64},
        "files": {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in names},
    }
    if mutate:
        mutate(manifest)
    (root / "release-manifest.json").write_text(json.dumps(manifest))
    (root / "checksums.txt").write_text(
        "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in sorted(root.iterdir()))
    )


def test_exact_release_inventory_passes(tmp_path):
    stage(tmp_path)
    verification.verify(tmp_path, VERSION, COMMIT, True)


@pytest.mark.parametrize("target", ["source", "backend"])
@pytest.mark.parametrize("value", [True, None, "false"])
def test_trust_requires_explicit_clean_source_and_backend(tmp_path, target, value):
    def mutate(manifest):
        (manifest if target == "source" else manifest["backend_build"])["source_dirty"] = value

    stage(tmp_path, mutate)
    with pytest.raises(ValueError, match="Trusted clean"):
        verification.verify(tmp_path, VERSION, COMMIT, True)


@pytest.mark.parametrize("defect", ["missing_dmg", "architecture", "schema", "backend_hash", "commit", "unsigned"])
def test_invalid_manifest_rejected_even_with_consistent_control_checksums(tmp_path, defect):
    def mutate(manifest):
        if defect == "missing_dmg":
            manifest["files"].pop(f"LastKnownGood-v{VERSION}-macos-arm64.dmg")
        elif defect == "backend_hash":
            manifest["backend_build"]["backend_source_sha256"] = "unknown"
        elif defect == "commit":
            manifest["backend_build"]["source_commit"] = "c" * 40
        elif defect == "unsigned":
            manifest["distribution_verified"] = False
        else:
            manifest["architecture" if defect == "architecture" else "schema_version"] = "unsupported"

    stage(tmp_path, mutate)
    with pytest.raises(ValueError):
        verification.verify(tmp_path, VERSION, COMMIT, True)


@pytest.mark.parametrize("name", ["release-manifest.json", "checksums.txt", "release-notes.md"])
def test_symlinked_controls_or_payload_rejected(tmp_path, name):
    stage(tmp_path)
    target = tmp_path / name
    saved = tmp_path.parent / f"saved-{tmp_path.name}-{name}"
    target.rename(saved)
    target.symlink_to(saved)
    with pytest.raises(ValueError):
        verification.verify(tmp_path, VERSION, COMMIT, True)


def test_mutated_payload_rejected(tmp_path):
    stage(tmp_path)
    (tmp_path / "release-notes.md").write_text("changed after verification")
    with pytest.raises(ValueError, match="checksum mismatch"):
        verification.verify(tmp_path, VERSION, COMMIT, True)
