"""Pin a bounded verified private copy before returning a download response.

Retention/unlink after preparation cannot break the response. Directory-fd opens
reject symlinks in every relative component; copies are private and auto-closed.
"""

from __future__ import annotations

import hashlib
import os
import stat
import tempfile
import zipfile
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote

from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask
from starlette.types import Receive, Scope, Send

from app.core.archive_safety import safe_zip_members
from app.core.errors import ApplicationError


def prepare_download(
    path: Path,
    root: Path,
    *,
    checksum: str | None = None,
    media_type: str | None = None,
    filename: str | None = None,
    max_bytes: int = 2 * 1024**3,
    archive: bool = False,
) -> StreamingResponse:
    try:
        relative = path.absolute().relative_to(root.resolve())
        if not relative.parts or any(part in {"..", "."} for part in relative.parts):
            raise ValueError("Unsafe artifact path")
        parent = os.open(root.resolve(), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            for part in relative.parts[:-1]:
                child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
                os.close(parent)
                parent = child
            descriptor = os.open(relative.parts[-1], os.O_RDONLY | os.O_NOFOLLOW, dir_fd=parent)
        finally:
            os.close(parent)
    except (OSError, ValueError) as error:
        raise ApplicationError(status_code=404, detail="The private artifact is missing or its path is unsafe.") from error
    try:
        # Ownership passes to the response, which closes on completion or disconnect.
        spool: tempfile.SpooledTemporaryFile[bytes] = tempfile.SpooledTemporaryFile(max_size=1024 * 1024, mode="w+b")  # noqa: SIM115
    except OSError as error:
        os.close(descriptor)
        raise ApplicationError(status_code=503, detail="Private download staging failed. Check storage and retry.") from error
    try:
        with os.fdopen(descriptor, "rb") as source:
            before = os.fstat(source.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_size > max_bytes:
                raise ApplicationError(status_code=413, detail="The artifact exceeds the download limit.")
            digest, total = hashlib.sha256(), 0
            while chunk := source.read(1024 * 1024):
                total += len(chunk)
                if total > max_bytes:
                    raise ApplicationError(status_code=413, detail="The artifact exceeds the download limit.")
                spool.write(chunk)
                digest.update(chunk)
            after = os.fstat(source.fileno())
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise ApplicationError(status_code=409, detail="The artifact changed while preparing the download. Retry.")
        actual = digest.hexdigest()
        if checksum is not None and checksum != actual:
            raise ApplicationError(status_code=409, detail="The artifact checksum changed. Review or regenerate it before downloading.")
        spool.seek(0)
        if archive:
            try:
                with zipfile.ZipFile(spool) as package:
                    safe_zip_members(package, max_bytes=max_bytes)
                    if package.testzip() is not None:
                        raise ValueError("Corrupt ZIP payload")
            except (OSError, ValueError, zipfile.BadZipFile) as error:
                raise ApplicationError(status_code=409, detail="The archive is corrupt or exceeds safety limits.") from error
            spool.seek(0)

        def chunks() -> Iterator[bytes]:
            try:
                while chunk := spool.read(64 * 1024):
                    yield chunk
            finally:
                spool.close()

        headers = {
            "Content-Length": str(total),
            "X-LKG-SHA256": actual,
            "X-LKG-Integrity": "checksum-verified" if checksum else ("zip-crc-only" if archive else "unchecked-source-copy"),
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(Path(filename or path.name).name, safe='')}",
        }

        class PinnedDownload(StreamingResponse):
            async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
                try:
                    await super().__call__(scope, receive, send)
                finally:
                    spool.close()

        return PinnedDownload(
            chunks(), media_type=media_type or "application/octet-stream", headers=headers, background=BackgroundTask(spool.close)
        )
    except OSError as error:
        spool.close()
        raise ApplicationError(status_code=503, detail="Private download staging failed. Check storage and retry.") from error
    except BaseException:
        spool.close()
        raise
