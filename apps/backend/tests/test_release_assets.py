from __future__ import annotations

import hashlib
import importlib.util
import json
import plistlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("release_assets", ROOT / "scripts/prepare-release-assets.py")
assert spec and spec.loader
assets = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assets)


def source(tmp_path, monkeypatch):
    monkeypatch.setattr(assets.subprocess, "run", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        assets.subprocess, "check_output", lambda command, **kwargs: "synthetic-commit" if command[1] == "rev-parse" else ""
    )
    path = tmp_path / "apps/backend/pyproject.toml"
    path.parent.mkdir(parents=True)
    path.write_text('[project]\nversion="0.1.0-alpha.4"\n')
    bundle = tmp_path / "apps/desktop/src-tauri/target/release/bundle"
    (bundle / "dmg").mkdir(parents=True)
    (bundle / "dmg/LastKnownGood_0.1.0-alpha.4_aarch64.dmg").write_bytes(b"SYNTHETIC TEST; NOT A DISK IMAGE")
    info = bundle / "macos/LastKnownGood.app/Contents/Info.plist"
    info.parent.mkdir(parents=True)
    info.write_bytes(plistlib.dumps({"CFBundleShortVersionString": "0.1.0-alpha.4"}))
    (tmp_path / "docs").mkdir()
    for name in ("release-notes", "installation", "supported-hardware", "known-limitations", "privacy-and-data", "upgrade-and-rollback"):
        (tmp_path / f"docs/{name}.md").write_text("Synthetic fixture")
    return bundle


def test_assets_manifest_checksums_and_no_overwrite(tmp_path, monkeypatch):
    source(tmp_path, monkeypatch)
    target = assets.prepare(tmp_path, release=False)
    manifest = json.loads((target / "release-manifest.json").read_text())
    assert manifest["distribution_verified"] is False
    for name, digest in manifest["files"].items():
        assert hashlib.sha256((target / name).read_bytes()).hexdigest() == digest
    for line in (target / "checksums.txt").read_text().splitlines():
        digest, name = line.split("  ")
        assert "/" not in name and hashlib.sha256((target / name).read_bytes()).hexdigest() == digest
    with pytest.raises(ValueError, match="already exists"):
        assets.prepare(tmp_path, release=False)


def test_stale_artifact_and_unapproved_release_rejected(tmp_path, monkeypatch):
    bundle = source(tmp_path, monkeypatch)
    (bundle / "dmg/LastKnownGood_0.1.0-alpha.4_aarch64.dmg").rename(bundle / "dmg/LastKnownGood_0.1.0-alpha.3_aarch64.dmg")
    with pytest.raises(ValueError, match="exact version"):
        assets.prepare(tmp_path, release=False)
    monkeypatch.delenv("GITHUB_REF_NAME", raising=False)
    with pytest.raises(ValueError, match="exact version tag"):
        assets.prepare(tmp_path, release=True)
