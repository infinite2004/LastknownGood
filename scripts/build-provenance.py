#!/usr/bin/env python3
"""Stamp the backend input tree and installed runtime dependencies before freezing."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def backend_digest(root: Path = ROOT) -> str:
    digest = hashlib.sha256()
    paths = sorted((root / "apps/backend/app").rglob("*.py")) + [
        root / "apps/backend/pyproject.toml"
    ]
    for path in paths:
        digest.update(
            path.relative_to(root).as_posix().encode()
            + b"\0"
            + path.read_bytes()
            + b"\0"
        )
    return digest.hexdigest()


def main() -> None:
    payload = {
        "schema_version": 1,
        "source_commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        "source_dirty": bool(
            subprocess.check_output(
                ["git", "status", "--porcelain"], cwd=ROOT, text=True
            ).strip()
        ),
        "backend_source_sha256": backend_digest(),
        "dependencies": {
            name: importlib.metadata.version(name)
            for name in (
                "fastapi",
                "sqlalchemy",
                "pydantic",
                "Pillow",
                "pypdf",
                "uvicorn",
            )
        },
    }
    (ROOT / "apps/backend/app/build-info.json").write_text(
        json.dumps(payload, sort_keys=True, indent=2) + "\n"
    )


if __name__ == "__main__":
    main()
