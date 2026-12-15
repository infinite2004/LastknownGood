#!/usr/bin/env python3
"""Require one version across Python, npm, Tauri, Cargo, and release tag."""

from __future__ import annotations

import ast
import json
import os
import re
import sys
from pathlib import Path

import tomllib

ROOT = Path(__file__).resolve().parents[1]
python_version = tomllib.loads((ROOT / "apps/backend/pyproject.toml").read_text())[
    "project"
]["version"]
npm_version = json.loads((ROOT / "apps/desktop/package.json").read_text())["version"]
tauri_version = json.loads(
    (ROOT / "apps/desktop/src-tauri/tauri.conf.json").read_text()
)["version"]
cargo_version = tomllib.loads((ROOT / "apps/desktop/src-tauri/Cargo.toml").read_text())[
    "package"
]["version"]
versions = {
    "python": python_version,
    "npm": npm_version,
    "tauri": tauri_version,
    "cargo": cargo_version,
}
runtime_tree = ast.parse((ROOT / "apps/backend/app/core/config.py").read_text())
versions["runtime"] = next(
    node.value.value
    for node in ast.walk(runtime_tree)
    if isinstance(node, ast.AnnAssign)
    and isinstance(node.target, ast.Name)
    and node.target.id == "app_version"
    and isinstance(node.value, ast.Constant)
)
lock = json.loads((ROOT / "apps/desktop/package-lock.json").read_text())
versions["npm-lock"] = lock["version"]
versions["npm-lock-root"] = lock["packages"][""]["version"]
versions["cargo-lock"] = next(
    item["version"]
    for item in tomllib.loads((ROOT / "apps/desktop/src-tauri/Cargo.lock").read_text())[
        "package"
    ]
    if item["name"] == "lastknowngood"
)
tag = os.environ.get("GITHUB_REF_NAME", "")
if tag.startswith("v"):
    versions["tag"] = tag[1:]
if len(set(versions.values())) != 1 or not re.fullmatch(
    r"\d+\.\d+\.\d+(?:-(?:alpha|beta)\.\d+)?", python_version
):
    print("Version mismatch: " + json.dumps(versions, sort_keys=True))
    sys.exit(1)
print(f"Version values agree: {python_version}")
