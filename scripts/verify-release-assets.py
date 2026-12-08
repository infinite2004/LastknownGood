#!/usr/bin/env python3
"""Verify every published payload and its exact candidate identity, without secrets."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def verify(root: Path, version: str, commit: str, require_trusted: bool) -> None:
    manifest = json.loads((root / "release-manifest.json").read_text())
    if manifest["version"] != version or manifest["source_commit"] != commit:
        raise ValueError("Release identity differs from reviewed tag/source")
    if require_trusted and (
        manifest.get("distribution_verified") is not True
        or manifest.get("source_dirty")
        or manifest.get("backend_build", {}).get("source_commit") != commit
    ):
        raise ValueError("Trusted clean candidate evidence is required")
    seen = set()
    for line in (root / "checksums.txt").read_text().splitlines():
        digest, name = line.split("  ", 1)
        if name != Path(name).name or name in seen or (root / name).is_symlink():
            raise ValueError("Unsafe or duplicate asset filename")
        seen.add(name)
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != digest:
            raise ValueError("Release asset checksum mismatch")
    if seen != set(manifest["files"]) | {"release-manifest.json"}:
        raise ValueError("Release inventory differs from checksum list")
    if {p.name for p in root.iterdir()} != seen | {"checksums.txt"}:
        raise ValueError("Unexpected release payload")
    for name, digest in manifest["files"].items():
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != digest:
            raise ValueError("Manifest checksum mismatch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--version", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--require-trusted", action="store_true")
    args = parser.parse_args()
    verify(args.root, args.version, args.commit, args.require_trusted)
    print("Release assets and source identity verified")
