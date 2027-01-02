#!/usr/bin/env python3
"""Stage exact-version assets with provenance. Local mode never claims release trust."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import plistlib
import shutil
import subprocess
import tempfile
from pathlib import Path

import tomllib

ROOT = Path(__file__).resolve().parents[1]


def prepare(root: Path, *, release: bool) -> Path:
    version = tomllib.loads((root / "apps/backend/pyproject.toml").read_text())[
        "project"
    ]["version"]
    subprocess.run(
        [str(root / ".venv/bin/python"), str(root / "scripts/check-versions.py")],
        cwd=root,
        check=True,
    )
    dirty = bool(
        subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=root, text=True
        ).strip()
    )
    if release and (dirty or os.environ.get("GITHUB_REF_NAME") != f"v{version}"):
        raise ValueError(
            "Release assets require a clean checkout and exact version tag; local preparation is separate."
        )
    if release:
        tag_commit = subprocess.check_output(
            ["git", "rev-parse", f"refs/tags/v{version}^{{commit}}"],
            cwd=root,
            text=True,
        ).strip()
        if (
            tag_commit
            != subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=root, text=True
            ).strip()
        ):
            raise ValueError("Release tag does not name this exact source commit.")
    bundle = root / "apps/desktop/src-tauri/target/release/bundle"
    dmg = bundle / "dmg" / f"LastKnownGood_{version}_aarch64.dmg"
    app = bundle / "macos/LastKnownGood.app"
    if dmg.is_symlink() or not dmg.is_file():
        raise ValueError(
            "The exact version/architecture DMG is missing; stale artifacts are not accepted."
        )
    with (app / "Contents/Info.plist").open("rb") as handle:
        if plistlib.load(handle)["CFBundleShortVersionString"] != version:
            raise ValueError("The app version differs from source.")
    if release:
        subprocess.run(
            [str(root / "scripts/verify-signed-release.sh")], cwd=root, check=True
        )
    target = root / "release-assets"
    if target.exists():
        raise ValueError(
            "release-assets already exists; move the previous generation aside before preparing another."
        )
    stage = Path(tempfile.mkdtemp(prefix=".release-assets-", dir=root))
    try:
        name = f"LastKnownGood-v{version}-macos-arm64.dmg"
        shutil.copy2(dmg, stage / name)
        files = {
            "release-notes.md": "release-notes.md",
            "installation-guide.md": "installation.md",
            "supported-hardware.md": "supported-hardware.md",
            "known-limitations.md": "known-limitations.md",
            "privacy-and-data.md": "privacy-and-data.md",
            "upgrade-and-rollback.md": "upgrade-and-rollback.md",
        }
        for destination, source in files.items():
            shutil.copy2(root / "docs" / source, stage / destination)
        hashes = {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(stage.iterdir())
        }
        manifest = {
            "schema_version": 1,
            "version": version,
            "architecture": "arm64",
            "source_commit": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=root, text=True
            ).strip(),
            "source_dirty": dirty,
            "distribution_verified": release,
            "signing": "Developer ID/notarization/Gatekeeper verified"
            if release
            else "local engineering artifact; no distribution trust asserted",
            "files": hashes,
        }
        stamp = root / "apps/backend/app/build-info.json"
        if stamp.is_file():
            manifest["backend_build"] = json.loads(stamp.read_text())
            if release and (
                manifest["backend_build"]["source_commit"] != manifest["source_commit"]
                or manifest["backend_build"]["source_dirty"]
            ):
                raise ValueError(
                    "The frozen backend was not built from this clean release commit."
                )
        elif release:
            raise ValueError(
                "Frozen backend provenance is required for release assets."
            )
        (stage / "release-manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n"
        )
        hashes["release-manifest.json"] = hashlib.sha256(
            (stage / "release-manifest.json").read_bytes()
        ).hexdigest()
        (stage / "checksums.txt").write_text(
            "".join(f"{digest}  {name}\n" for name, digest in sorted(hashes.items()))
        )
        stage.rename(target)
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--release", action="store_true")
    args = parser.parse_args()
    print(prepare(ROOT, release=args.release))
