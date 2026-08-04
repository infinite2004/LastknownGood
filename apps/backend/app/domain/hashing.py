"""File hashing utilities used by firmware tracking and checkpoints."""
from __future__ import annotations

import hashlib
from pathlib import Path

FIRMWARE_EXTENSIONS: frozenset[str] = frozenset(
    {".ino", ".cpp", ".c", ".h", ".hpp", ".py", ".json", ".yaml", ".yml", ".toml", ".ini"}
)

EXCLUDED_DIRS: frozenset[str] = frozenset({".git", "node_modules", ".pio", "build", "__pycache__", ".venv"})


def sha256_file(path: str | Path, chunk_size: int = 65536) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def is_tracked_firmware_file(path: str | Path) -> bool:
    p = Path(path)
    if p.suffix.lower() not in FIRMWARE_EXTENSIONS:
        return False
    return not any(part in EXCLUDED_DIRS for part in p.parts)


def hash_firmware_tree(root: str | Path, *, max_files: int = 2000) -> dict[str, str]:
    """Return {relative_path: sha256} for all tracked firmware files under root."""
    root_path = Path(root)
    hashes: dict[str, str] = {}
    if not root_path.is_dir():
        return hashes
    for path in sorted(root_path.rglob("*")):
        if len(hashes) >= max_files:
            break
        if path.is_file() and is_tracked_firmware_file(path.relative_to(root_path)):
            hashes[path.relative_to(root_path).as_posix()] = sha256_file(path)
    return hashes


def combined_hash(hashes: dict[str, str]) -> str:
    digest = hashlib.sha256()
    for rel_path in sorted(hashes):
        digest.update(rel_path.encode())
        digest.update(hashes[rel_path].encode())
    return digest.hexdigest()
