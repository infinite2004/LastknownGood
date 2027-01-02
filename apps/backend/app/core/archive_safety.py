"""Bounded ZIP member validation shared by checkpoint and full-data recovery."""

from __future__ import annotations

import stat
import unicodedata
import zipfile
from pathlib import PurePosixPath


def safe_zip_members(archive: zipfile.ZipFile, *, max_bytes: int, max_entries: int = 20000) -> list[zipfile.ZipInfo]:
    members = archive.infolist()
    if len(members) > max_entries or sum(m.file_size for m in members) > max_bytes:
        raise ValueError("Archive exceeds the extraction size or entry-count limit.")
    names: set[str] = set()
    files: set[str] = set()
    for member in members:
        name = member.filename
        path = PurePosixPath(name)
        mode = member.external_attr >> 16
        if (
            not name
            or path.is_absolute()
            or ".." in path.parts
            or "\\" in name
            or ":" in name
            or "\x00" in name
            or any(part in {"", "."} for part in name.rstrip("/").split("/"))
            or stat.S_ISLNK(mode)
            or member.flag_bits & 1
        ):
            raise ValueError(f"Unsafe archive member: {name}")
        normalized = unicodedata.normalize("NFC", name.rstrip("/")).casefold()
        if normalized in names:
            raise ValueError("Archive has duplicate or case-colliding paths.")
        if any(parent.as_posix().casefold() in files for parent in path.parents if str(parent) != "."):
            raise ValueError("Archive has a file/directory collision.")
        if not member.is_dir() and any(existing.startswith(normalized + "/") for existing in names):
            raise ValueError("Archive has a file/directory collision.")
        if member.file_size and member.file_size > max(1, member.compress_size) * 1000:
            raise ValueError("Archive exceeds the decompression-ratio limit.")
        names.add(normalized)
        if not member.is_dir():
            files.add(normalized)
    return members
