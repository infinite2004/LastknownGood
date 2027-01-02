"""Import only operator-staged Arduino receipts into the exact linked project.

There is no HTTP listener for the extension, directory watcher, serial access,
source read, or cloud transfer. The desktop user explicitly requests import.
"""

from __future__ import annotations

import hashlib
import os
import re
import stat
import uuid
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from itertools import islice
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.core.errors import ApplicationError

_SCOPE = "Operator-reviewed copied output; not an attested latest Verify, upload or hardware test."
_MAX_BYTES = 24_000


class ArduinoDiagnostic(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    format: Literal["lkg-arduino-diagnostic-v1"]
    origin: Literal["arduino-ide-extension"]
    captured_at: AwareDatetime
    sketch_path: str = Field(min_length=1, max_length=1024)
    board_fqbn: str = Field(min_length=1, max_length=256)
    selected_port: str | None = Field(max_length=256)
    output: str = Field(min_length=1, max_length=3000)
    error_class: Literal["host_architecture", "source_or_library", "port_transport", "unknown"]
    scope: Literal["Operator-reviewed copied output; not an attested latest Verify, upload or hardware test."]

    @field_validator("sketch_path", "board_fqbn", "selected_port")
    @classmethod
    def clean_metadata(cls, value: str | None) -> str | None:
        if value is not None and (not value or any(ord(c) < 32 or ord(c) == 127 for c in value)):
            raise ValueError("Invalid metadata")
        return value

    @field_validator("output")
    @classmethod
    def clean_output(cls, value: str) -> str:
        if not value.strip() or any((ord(c) < 32 and c not in "\n\t") or ord(c) == 127 for c in value):
            raise ValueError("Invalid copied output")
        return value


def classify_output(output: str) -> str:
    patterns = {
        "host_architecture": r"bad CPU type in executable|exec format error|cannot execute binary file",
        "source_or_library": (
            r"fatal error:.*no such file or directory|undefined reference to|"
            r"error: (?:expected|was not declared|invalid conversion|no matching function|redefinition)"
        ),
        "port_transport": (
            r"avrdude:.*(?:ser_open|can't open device)|could not open port|resource busy|"
            r"serial port.*(?:busy|denied|not found)"
        ),
    }
    matches = [name for name, pattern in patterns.items() if re.search(pattern, output, flags=re.IGNORECASE)]
    return matches[0] if len(matches) == 1 else "unknown"


def normalize_sketch(value: str | None) -> str | None:
    if not value or not Path(value).is_absolute():
        return None
    return value.rstrip("/") or None


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def list_receipts(root: Path, sketch_path: str) -> list[tuple[ArduinoDiagnostic, bytes, str]]:
    """Read a bounded private directory by FD; refuse links and invalid receipts."""
    if not all(hasattr(os, key) for key in ("getuid", "O_DIRECTORY", "O_NOFOLLOW", "O_NONBLOCK")):
        raise ApplicationError(status_code=409, detail="Private Arduino inbox handoff is not supported on this platform.")
    prefix = _digest(sketch_path.encode("utf-8"))
    pattern = re.compile(prefix + r"-([0-9a-f]{64})\.json")
    directory = root / "arduino-inbox"
    candidates: list[tuple[ArduinoDiagnostic, bytes, str]] = []
    try:
        directory_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return []
    except OSError as error:
        raise ApplicationError(status_code=409, detail="Private Arduino inbox is unavailable.") from error
    try:
        info = os.fstat(directory_fd)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ApplicationError(status_code=409, detail="Arduino inbox must be private to the local user.")
        with os.scandir(directory_fd) as entries:
            for index, entry in enumerate(entries):
                if index >= 64:
                    raise ApplicationError(status_code=409, detail="Arduino inbox exceeds its 64-entry limit.")
                match = pattern.fullmatch(entry.name)
                if match is None:
                    continue
                try:
                    fd = os.open(entry.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd)
                    with os.fdopen(fd, "rb") as source:
                        entry_stat = os.fstat(source.fileno())
                        if (
                            not stat.S_ISREG(entry_stat.st_mode)
                            or entry_stat.st_uid != os.getuid()
                            or entry_stat.st_mode & 0o077
                            or entry_stat.st_nlink != 1
                            or entry_stat.st_size > _MAX_BYTES
                        ):
                            raise ValueError("Unsafe receipt")
                        raw = source.read(_MAX_BYTES + 1)
                    if len(raw) > _MAX_BYTES or _digest(raw) != match[1]:
                        raise ValueError("Receipt digest changed")
                    record = ArduinoDiagnostic.model_validate_json(raw)
                    if (
                        record.sketch_path != sketch_path
                        or record.scope != _SCOPE
                        or record.error_class != classify_output(record.output)
                        or record.captured_at > datetime.now(UTC) + timedelta(minutes=5)
                    ):
                        raise ValueError("Sketch mismatch")
                except (OSError, ValidationError, ValueError) as error:
                    raise ApplicationError(
                        status_code=409, detail="An Arduino inbox receipt is invalid; no output was imported."
                    ) from error
                candidates.append((record, raw, match[1]))
    finally:
        os.close(directory_fd)
    return sorted(candidates, key=lambda candidate: (candidate[0].captured_at, candidate[2]), reverse=True)


def latest_receipt(root: Path, sketch_path: str) -> tuple[ArduinoDiagnostic, bytes, str]:
    receipts = list_receipts(root, sketch_path)
    if not receipts:
        raise ApplicationError(status_code=404, detail="No saved Arduino output matches this project's linked sketch.")
    return receipts[0]


def selected_receipt(root: Path, sketch_path: str, digest: str) -> tuple[ArduinoDiagnostic, bytes, str]:
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ApplicationError(status_code=422, detail="Invalid Arduino receipt ID.")
    for receipt in list_receipts(root, sketch_path):
        if receipt[2] == digest:
            return receipt
    raise ApplicationError(status_code=404, detail="The selected Arduino receipt is not in this linked sketch's inbox.")


def _open_private_directory(path: Path) -> int:
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    info = os.fstat(descriptor)
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        os.close(descriptor)
        raise ValueError("Directory is not private")
    return descriptor


def _read_verified_file(directory_fd: int, name: str, expected: str) -> bytes:
    descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd)
    with os.fdopen(descriptor, "rb") as source:
        info = os.fstat(source.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
            or info.st_nlink != 1
            or info.st_size > _MAX_BYTES
        ):
            raise ValueError("Unsafe artifact")
        raw = source.read(_MAX_BYTES + 1)
        after = os.fstat(source.fileno())
        if (info.st_size, info.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError("Artifact changed")
    if len(raw) > _MAX_BYTES or _digest(raw) != expected:
        raise ValueError("Artifact digest changed")
    return raw


def read_project_receipt(root: Path, project_id: int, evidence_path: str, digest: str) -> bytes:
    """Read a small checksum-verified artifact in the project's exact evidence folder."""
    try:
        relative = Path(evidence_path).absolute().relative_to(root.resolve())
        if relative.parts[:3] != ("projects", str(project_id), "evidence") or len(relative.parts) != 4:
            raise ValueError("Evidence is not a project-owned artifact")
        parent = _open_private_directory(root)
        try:
            for part in relative.parts[:-1]:
                child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
                os.close(parent)
                parent = child
            return _read_verified_file(parent, relative.name, digest)
        finally:
            os.close(parent)
    except (OSError, ValueError) as error:
        raise ApplicationError(
            status_code=409, detail="The attached receipt is missing, unsafe, or does not match its checksum."
        ) from error


def archive_attached_receipt(root: Path, sketch: str, digest: str, project_id: int, evidence_path: str) -> None:
    """Move only a verified duplicate to a private recovery archive.

    The attached evidence remains intact. If interrupted, the staged copy is
    either in the inbox or private archive, never silently deleted. The archive
    is bounded and is not searched or automatically restored.
    """
    _, selected_raw, _ = selected_receipt(root, sketch, digest)
    try:
        if read_project_receipt(root, project_id, evidence_path, digest) != selected_raw:
            raise ValueError("Evidence does not match staged receipt")
        source_fd = _open_private_directory(root / "arduino-inbox")
        try:
            archive = root / "arduino-inbox-archive"
            with suppress(FileExistsError):
                archive.mkdir(mode=0o700)
            archive_fd = _open_private_directory(archive)
            try:
                with os.scandir(archive_fd) as entries:
                    if sum(1 for _ in islice(entries, 256)) >= 256:
                        raise ApplicationError(
                            status_code=409, detail="Arduino recovery archive is full. Review it before archiving more copies."
                        )
                source_name = _digest(sketch.encode("utf-8")) + "-" + digest + ".json"
                if _read_verified_file(source_fd, source_name, digest) != selected_raw:
                    raise ValueError("Staged receipt changed")
                # Unique destination across processes. Atomic same-filesystem move,
                # never overwrite a known archive or unlink the unique evidence.
                destination = digest + "-" + uuid.uuid4().hex + ".json"
                os.rename(source_name, destination, src_dir_fd=source_fd, dst_dir_fd=archive_fd)
                _read_verified_file(archive_fd, destination, digest)
            finally:
                os.close(archive_fd)
        finally:
            os.close(source_fd)
    except (OSError, ValueError) as error:
        raise ApplicationError(
            status_code=409,
            detail="The staged or attached copy could not be verified. No evidence was deleted; inspect the private inbox and archive.",
        ) from error
