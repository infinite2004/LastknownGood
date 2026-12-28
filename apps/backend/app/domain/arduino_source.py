"""Bounded, read-only Arduino sketch fingerprint shared with the compile collector."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from pathlib import Path
from typing import TypedDict

MAX_FILES = 128
MAX_SOURCE_BYTES = 4 * 1024 * 1024
MAX_ENTRIES = 512
MAX_DEPTH = 12
SOURCE_SUFFIXES = frozenset({".ino", ".c", ".cc", ".cpp", ".h", ".hpp", ".S", ".s", ".json", ".yaml", ".yml", ".txt", ".ini"})


class SourceFile(TypedDict):
    relative_path: str
    sha256: str
    bytes: int


def aggregate_fingerprint(files: list[SourceFile]) -> str:
    pairs = sorted((f["relative_path"], f["sha256"]) for f in files)
    return hashlib.sha256(json.dumps(pairs, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def capture_sketch(root: Path, snapshot: Path | None = None) -> list[SourceFile]:
    """Read only a direct Arduino sketch tree, refuse links and unsupported content.

    An optional private snapshot receives exactly the bytes that were hashed.
    This is saved disk content, not unsaved IDE buffers or compiler dependencies.
    """
    if not all(hasattr(os, key) for key in ("O_DIRECTORY", "O_NOFOLLOW", "O_NONBLOCK")):
        raise ValueError("Secure sketch scanning is unavailable on this platform.")
    if root.is_symlink() or not root.is_dir() or root.resolve() != root.absolute():
        raise ValueError("Choose a direct sketch folder without symlink aliases.")
    if root == Path.home().resolve() or root == Path(root.anchor):
        raise ValueError("Choose a specific Arduino sketch folder.")
    files: list[SourceFile] = []
    count, total = 0, 0

    def visit(directory_fd: int, parts: tuple[str, ...]) -> None:
        nonlocal count, total
        if len(parts) > MAX_DEPTH:
            raise ValueError("Sketch directory nesting exceeds the fingerprint limit.")
        before_dir = os.fstat(directory_fd)
        with os.scandir(directory_fd) as entries:
            for entry in entries:
                count += 1
                if count > MAX_ENTRIES:
                    raise ValueError("Sketch exceeds the directory-entry limit.")
                rel = "/".join((*parts, entry.name))
                if len(rel) > 1024 or any(ord(c) < 32 or ord(c) == 127 for c in rel):
                    raise ValueError("Unsupported source path.")
                if entry.is_symlink():
                    raise ValueError("Sketch tree contains a symlink.")
                if entry.is_dir(follow_symlinks=False):
                    child = os.open(entry.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory_fd)
                    try:
                        visit(child, (*parts, entry.name))
                    finally:
                        os.close(child)
                    continue
                if Path(entry.name).suffix not in SOURCE_SUFFIXES:
                    raise ValueError("Sketch folder contains unsupported files; choose a source-only Arduino sketch.")
                if not entry.is_file(follow_symlinks=False):
                    raise ValueError("Sketch contains a non-regular file.")
                fd = os.open(entry.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd)
                with os.fdopen(fd, "rb") as handle:
                    before = os.fstat(handle.fileno())
                    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
                        raise ValueError("Sketch contains a non-regular or hard-linked file.")
                    if len(files) >= MAX_FILES or total + before.st_size > MAX_SOURCE_BYTES:
                        raise ValueError("Sketch source exceeds fingerprint limits.")
                    data = handle.read(min(before.st_size + 1, MAX_SOURCE_BYTES - total + 1))
                    after = os.fstat(handle.fileno())
                    if len(data) != before.st_size or (before.st_size, before.st_mtime_ns, before.st_ino) != (
                        after.st_size,
                        after.st_mtime_ns,
                        after.st_ino,
                    ):
                        raise ValueError("Source changed while hashing.")
                # A replaced directory entry must not silently count as current disk source.
                current = os.stat(entry.name, dir_fd=directory_fd, follow_symlinks=False)
                if (after.st_dev, after.st_ino, after.st_mtime_ns, after.st_size) != (
                    current.st_dev,
                    current.st_ino,
                    current.st_mtime_ns,
                    current.st_size,
                ):
                    raise ValueError("Source changed while hashing.")
                total += len(data)
                if snapshot is not None:
                    target = snapshot.joinpath(*parts, entry.name)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with target.open("xb") as output:
                        output.write(data)
                files.append({"relative_path": rel, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
        after_dir = os.fstat(directory_fd)
        if (before_dir.st_mtime_ns, before_dir.st_ino) != (after_dir.st_mtime_ns, after_dir.st_ino):
            raise ValueError("Source directory changed while hashing.")

    root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        visit(root_fd, ())
        root_info = os.fstat(root_fd)
        path_info = root.stat(follow_symlinks=False)
        if (root_info.st_dev, root_info.st_ino) != (path_info.st_dev, path_info.st_ino):
            raise ValueError("Sketch folder changed while hashing.")
    finally:
        os.close(root_fd)
    if root.name + ".ino" not in {file["relative_path"] for file in files}:
        raise ValueError("Choose the sketch folder containing its matching .ino file.")
    return sorted(files, key=lambda item: item["relative_path"])
