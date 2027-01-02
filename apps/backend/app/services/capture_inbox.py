"""Experimental wearable-photo inbox: local normalization and explicit evidence attachment."""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import os
import stat
import threading
import time
import uuid
import warnings
import weakref
from pathlib import Path

from fastapi import UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.datastructures import Headers

from app.core.config import Settings, get_settings
from app.core.errors import ApplicationError
from app.db.models.entities import CaptureItem, Evidence, Experiment, Observation
from app.db.session import get_session_factory
from app.domain.redaction import sanitize_filename
from app.schemas.contracts import CaptureAttachRequest
from app.services.evidence_extraction import store_and_extract_upload
from app.services.projects import get_project_or_404, revise_project
from app.services.timeline import record_event

_decode_slots = threading.BoundedSemaphore(2)


def require_enabled() -> Settings:
    settings = get_settings()
    if not settings.capture_inbox_enabled:
        raise ApplicationError(
            status_code=409, detail="Capture Inbox is experimental and disabled. Enable it before importing photographs."
        )
    return settings


def inbox_directory(settings: Settings) -> Path:
    root = settings.data_dir / "capture-inbox"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    root.chmod(0o700)
    return root


def normalize_photo(path: Path, settings: Settings) -> tuple[bytes, int, int]:
    """Decode at most two bounded images, transpose orientation, copy pixels only.

    A new RGB image has no EXIF/XMP/ICC/comments; saving without metadata avoids
    silently forwarding camera location, identity or transfer metadata.
    """
    with _decode_slots, warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            with Image.open(path, formats=["JPEG", "PNG"]) as probe:
                if probe.width < 1 or probe.height < 1 or probe.width * probe.height > settings.capture_max_pixels:
                    raise ApplicationError(status_code=413, detail="The decoded photograph exceeds the pixel limit.")
                if getattr(probe, "n_frames", 1) != 1:
                    raise ApplicationError(status_code=422, detail="Use a single-frame JPEG or PNG photograph.")
                probe.verify()
            with Image.open(path, formats=["JPEG", "PNG"]) as original:
                oriented = ImageOps.exif_transpose(original)
                oriented.thumbnail((2048, 2048))
                rgb = oriented.convert("RGB")
                clean = Image.new("RGB", rgb.size)
                clean.paste(rgb)
                output = io.BytesIO()
                clean.save(output, format="JPEG", quality=90, exif=b"", icc_profile=None)
                payload = output.getvalue()
                if len(payload) > settings.max_evidence_bytes:
                    raise ApplicationError(status_code=413, detail="The normalized image exceeds the evidence byte limit.")
                return payload, clean.width, clean.height
        except (
            UnidentifiedImageError,
            OSError,
            SyntaxError,
            ValueError,
            Image.DecompressionBombError,
            Image.DecompressionBombWarning,
        ) as error:
            raise ApplicationError(
                status_code=422, detail="The photograph could not be safely decoded. Export a complete JPEG or PNG and retry."
            ) from error


async def _ingest_photo(db: Session, file: UploadFile, *, source: str = "wearable_import") -> CaptureItem:
    settings = require_enabled()
    origins = {
        "wearable_import": "claimed_wearable",
        "claimed_wearable": "claimed_wearable",
        "manual": "manual_import",
        "phone_transfer": "phone_transfer",
        "desktop_camera": "desktop_camera",
        "watched_folder": "unknown",
    }
    if source not in origins:
        raise ApplicationError(status_code=422, detail="Unknown photograph source.")
    # Start the ORM transaction/barrier before creating any app-managed artifact.
    count = db.query(CaptureItem).count()
    directory = inbox_directory(settings)
    staging = directory / f".{uuid.uuid4().hex}.uploading"
    digest = hashlib.sha256()
    total = 0
    descriptor = os.open(staging, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(descriptor, "wb") as output:
            while chunk := await file.read(1024 * 1024):
                total += len(chunk)
                if total > settings.max_evidence_bytes:
                    raise ApplicationError(status_code=413, detail="The transferred photograph exceeds the file-size limit.")
                output.write(chunk)
                digest.update(chunk)
            output.flush()
            os.fsync(output.fileno())
        source_digest = digest.hexdigest()
        duplicate = db.query(CaptureItem).filter_by(source_sha256=source_digest).first()
        if duplicate is not None:
            try:
                capture_path(duplicate)
            except ApplicationError as error:
                raise ApplicationError(
                    status_code=409, detail="The matching inbox copy is damaged or missing. Remove it, then retry the transfer."
                ) from error
            return duplicate
        normalized, width, height = await asyncio.to_thread(normalize_photo, staging, settings)
        if hashlib.sha256(staging.read_bytes()).hexdigest() != source_digest:
            raise ApplicationError(status_code=409, detail="The staged transfer changed; reimport the original photograph.")
        normalized_digest = hashlib.sha256(normalized).hexdigest()
        duplicate = db.query(CaptureItem).filter_by(normalized_sha256=normalized_digest).first()
        if duplicate is not None:
            try:
                capture_path(duplicate)
            except ApplicationError as error:
                raise ApplicationError(
                    status_code=409, detail="The matching inbox copy is damaged or missing. Remove it, then retry the transfer."
                ) from error
            return duplicate
        used = sum(path.stat().st_size for path in directory.glob("*.jpg") if path.is_file() and not path.is_symlink())
        if count >= settings.capture_max_items or used + len(normalized) > settings.capture_max_storage_bytes:
            raise ApplicationError(
                status_code=409, detail="Capture Inbox is full. Remove reviewed inbox copies before importing more photographs."
            )
        path = directory / f"{uuid.uuid4().hex}.jpg"
        from app.core.artifacts import register_created_file

        register_created_file(db, path)
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as output:
            output.write(normalized)
            output.flush()
            os.fsync(output.fileno())
        if hashlib.sha256(path.read_bytes()).hexdigest() != normalized_digest:
            path.unlink(missing_ok=True)
            raise ApplicationError(status_code=422, detail="Photograph staging checksum failed. Retry the import.")
        item = CaptureItem(
            provenance=origins[source],
            source_sha256=source_digest,
            normalized_sha256=normalized_digest,
            file_path=str(path),
            title=sanitize_filename(file.filename or "Circuit photograph")[:255],
            source=source,
            status="review",
            width=width,
            height=height,
            size_bytes=len(normalized),
        )
        db.add(item)
        db.flush()
        return item
    finally:
        staging.unlink(missing_ok=True)
        await file.close()


def get_capture(db: Session, item_id: int) -> CaptureItem:
    item = db.get(CaptureItem, item_id)
    if item is None:
        raise ApplicationError(status_code=404, detail="Capture item not found.")
    return item


def owned_capture_path(item: CaptureItem) -> Path:
    path = Path(item.file_path)
    base = get_settings().data_dir / "capture-inbox"
    if path.parent.resolve() != base.resolve():
        raise ApplicationError(status_code=404, detail="The inbox path is outside the private capture directory.")
    return path


def capture_path(item: CaptureItem) -> Path:
    path = owned_capture_path(item)
    if path.is_symlink() or not path.is_file():
        raise ApplicationError(status_code=404, detail="The inbox copy is unavailable. Remove it and reimport the original photograph.")
    if path.stat().st_size > get_settings().max_evidence_bytes or hashlib.sha256(path.read_bytes()).hexdigest() != item.normalized_sha256:
        raise ApplicationError(status_code=422, detail="The inbox photograph changed after review. Remove it and reimport it.")
    return path


async def attach_capture(db: Session, item: CaptureItem, payload: CaptureAttachRequest) -> Evidence:
    require_enabled()
    if item.evidence_id is not None:
        raise ApplicationError(status_code=409, detail="This capture is already attached. Open its project evidence.")
    project = get_project_or_404(db, payload.project_id)
    if payload.observation_id is not None:
        observation = db.get(Observation, payload.observation_id)
        if observation is None or observation.project_id != project.id or observation.type != "symptom":
            raise ApplicationError(status_code=422, detail="Choose an existing symptom in the selected project.")
    if payload.experiment_id is not None:
        experiment = db.get(Experiment, payload.experiment_id)
        if experiment is None or experiment.project_id != project.id:
            raise ApplicationError(status_code=422, detail="Choose an experiment in the selected project.")
    path = capture_path(item)
    from app.core.artifacts import register_created_file
    from app.core.paths import project_dir

    duplicate = (
        db.query(Evidence).filter(Evidence.deleted_at.is_(None)).filter_by(project_id=project.id, checksum=item.normalized_sha256).first()
    )
    if duplicate is None:
        with path.open("rb") as handle:
            upload = UploadFile(
                file=io.BytesIO(handle.read()), filename=f"capture-{item.id}.jpg", headers=Headers({"content-type": "image/jpeg"})
            )
        stored = await store_and_extract_upload(upload, project_dir(project.id, "evidence"), get_settings())
        register_created_file(db, stored.path)
        duplicate = Evidence(
            project_id=project.id,
            type="wiring_photo",
            title=item.title,
            file_path=str(stored.path),
            mime_type="image/jpeg",
            checksum=stored.checksum,
            source="capture_import",
            include_in_ai_context=payload.include_in_ai_context,
            extraction_status=stored.extraction_status,
            extraction_metadata_json=json.dumps(
                {
                    **stored.metadata,
                    "capture_id": item.id,
                    "capture_origin_claim": item.provenance,
                    "capture_origin_authenticated": False,
                    "capture_source_sha256": item.source_sha256,
                    "capture_normalized_sha256": item.normalized_sha256,
                    "observation_id": payload.observation_id,
                    "experiment_id": payload.experiment_id,
                    "metadata_stripped": True,
                    "orientation_normalized": True,
                }
            ),
        )
        db.add(duplicate)
        db.flush()
    item.project_id = project.id
    item.observation_id = payload.observation_id
    item.experiment_id = payload.experiment_id
    item.evidence_id = duplicate.id
    item.status = "imported"
    revise_project(db, project, "Reviewed photograph attached as evidence")
    record_event(
        db,
        project.id,
        "capture_attached",
        "Reviewed Capture Inbox photograph attached; no cloud transmission",
        related_entity_type="evidence",
        related_entity_id=duplicate.id,
        metadata={"capture_id": item.id, "symptom_id": payload.observation_id, "experiment_id": payload.experiment_id},
    )
    return duplicate


def validate_watch_path(value: str | None, settings: Settings) -> str | None:
    if not value:
        return None
    path = Path(value).expanduser()
    if not path.is_absolute() or any(part.is_symlink() for part in (path, *path.parents)) or not path.is_dir():
        raise ApplicationError(status_code=422, detail="Choose a readable dedicated folder without symbolic links or aliases.")
    resolved = path.resolve()
    if resolved in {Path.home().resolve(), Path(resolved.anchor)} or resolved.is_relative_to(settings.data_dir):
        raise ApplicationError(status_code=422, detail="Choose a dedicated transfer folder outside the application data directory.")
    if not os.access(resolved, os.R_OK | os.X_OK):
        raise ApplicationError(status_code=422, detail="The transfer folder is not readable.")
    return str(resolved)


class CaptureWatcher:
    def __init__(self) -> None:
        self.guard = threading.Lock()
        self.seen: dict[Path, tuple[int, int, float]] = {}
        self.attempted: dict[Path, tuple[int, int]] = {}
        self.failures: dict[Path, str] = {}
        self.path: str | None = None
        self.error: str | None = None
        self.task: asyncio.Task[None] | None = None

    def ready_files(self, settings: Settings, now: float) -> list[Path]:
        with self.guard:
            return self._ready_files(settings, now)

    def _ready_files(self, settings: Settings, now: float) -> list[Path]:
        folder = validate_watch_path(settings.capture_watch_path, settings)
        if folder != self.path:
            self.seen.clear()
            self.attempted.clear()
            self.failures.clear()
            self.path = folder
        if folder is None:
            return []
        ready: list[Path] = []
        paths = sorted(Path(folder).iterdir())[:500]
        for path in paths:
            if path.suffix.lower() not in {".jpg", ".jpeg", ".png"} or path.is_symlink() or not path.is_file():
                continue
            try:
                info = path.stat()
            except OSError:
                # A concurrent rename/removal must not prevent later files being scanned.
                continue
            if info.st_size == 0 or info.st_size > settings.max_evidence_bytes:
                continue
            prior = self.seen.get(path)
            signature = (info.st_size, info.st_mtime_ns)
            if prior is None or prior[:2] != signature:
                self.seen[path] = (*signature, now)
            elif now - prior[2] >= 2 and self.attempted.get(path) != signature:
                self.attempted[path] = signature
                ready.append(path)
        live = set(paths)
        self.seen = {p: value for p, value in self.seen.items() if p in live}
        self.attempted = {p: value for p, value in self.attempted.items() if p in live}
        self.failures = {p: message for p, message in self.failures.items() if p in live}
        return ready

    def still_current(self, path: Path) -> bool:
        settings = get_settings()
        if not settings.capture_inbox_enabled or not settings.capture_watch_path:
            return False
        try:
            folder = validate_watch_path(settings.capture_watch_path, settings)
        except ApplicationError:
            return False
        with self.guard:
            return folder is not None and folder == self.path and path.parent == Path(folder)

    def _record_failure(self, path: Path, message: str) -> None:
        bounded = f"{path.name}: {message}"[:300]
        with self.guard:
            self.failures[path] = bounded
            self.error = bounded

    def _record_success(self, path: Path) -> None:
        with self.guard:
            self.failures.pop(path, None)
            self.error = next(iter(self.failures.values()), None)

    async def scan_once(self, now: float | None = None) -> None:
        settings = get_settings()
        if not settings.capture_inbox_enabled or not settings.capture_watch_path:
            return
        try:
            paths = await asyncio.to_thread(self.ready_files, settings, time.monotonic() if now is None else now)
            for path in paths:
                if not self.still_current(path):
                    break
                try:
                    data = await asyncio.to_thread(read_completed_transfer, path, settings.max_evidence_bytes)
                    if not self.still_current(path):
                        break
                    with get_session_factory()() as db:
                        upload = UploadFile(file=io.BytesIO(data), filename=path.name)
                        await ingest_photo(db, upload, source="watched_folder")
                        db.commit()
                except SQLAlchemyError:
                    if not self.still_current(path):
                        break
                    self._record_failure(
                        path,
                        "The inbox could not be saved. Free disk space or resolve storage permissions, then retry the folder.",
                    )
                except (OSError, ApplicationError) as error:
                    if not self.still_current(path):
                        break
                    message = (
                        str(error)
                        if isinstance(error, ApplicationError)
                        else ("The photograph could not be read. Check the transfer and retry.")
                    )
                    self._record_failure(path, message)
                else:
                    self._record_success(path)
            with self.guard:
                self.error = next(iter(self.failures.values()), None)
        except SQLAlchemyError:
            with self.guard:
                self.error = "The inbox could not be saved. Free disk space or resolve storage permissions, then retry the folder."
        except (OSError, ApplicationError) as error:
            with self.guard:
                self.error = str(error)[:300]

    async def run(self) -> None:
        while True:
            await asyncio.sleep(1)
            await self.scan_once()


def read_completed_transfer(path: Path, limit: int) -> bytes:
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(descriptor, "rb") as source:
        before = os.fstat(source.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size < 1 or before.st_size > limit:
            raise ApplicationError(status_code=422, detail="The transfer is incomplete or exceeds the byte limit.")
        data = source.read(limit + 1)
        after = os.fstat(source.fileno())
        if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino) or len(
            data
        ) != before.st_size:
            raise ApplicationError(status_code=409, detail="The photograph is still transferring. Retry after it finishes.")
        return data


watcher = CaptureWatcher()


_ingestion_locks: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = weakref.WeakKeyDictionary()


async def ingest_photo(db: Session, file: UploadFile, *, source: str = "wearable_import") -> CaptureItem:
    loop = asyncio.get_running_loop()
    lock = _ingestion_locks.setdefault(loop, asyncio.Lock())
    async with lock:
        item = await _ingest_photo(db, file, source=source)
        # Persist quota/duplicate decisions before admitting the next import.
        db.commit()
        return item
