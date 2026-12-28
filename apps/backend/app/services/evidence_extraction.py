"""Bounded, content-sniffed evidence storage and extraction."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import struct
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import UploadFile
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.core.config import Settings
from app.domain.redaction import sanitize_filename

READ_CHUNK_BYTES = 1024 * 1024
TRUNCATION_MARKER = "\n[TRUNCATED BY LASTKNOWNGOOD]"
ALLOWED_EXTENSIONS: dict[str, set[str]] = {
    "application/json": {".json"},
    "application/pdf": {".pdf"},
    "application/yaml": {".yaml", ".yml"},
    "image/gif": {".gif"},
    "image/jpeg": {".jpeg", ".jpg"},
    "image/png": {".png"},
    "text/csv": {".csv"},
    "text/markdown": {".markdown", ".md"},
    "text/plain": {".txt", ".ino", ".cpp", ".cc", ".c", ".h", ".hpp", ".ini"},
    "text/x-diff": {".diff", ".patch"},
    "text/x-log": {".log", ".out"},
}


class EvidenceExtractionError(RuntimeError):
    def __init__(self, message: str, *, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class StoredEvidence:
    path: Path
    checksum: str
    detected_mime_type: str
    extracted_text: str | None
    extraction_status: str
    metadata: dict[str, Any]


def _unique_destination(directory: Path, filename: str) -> Path:
    safe_name = sanitize_filename(filename)
    stem = Path(safe_name).stem
    suffix = Path(safe_name).suffix
    for counter in range(10_000):
        name = safe_name if counter == 0 else f"{stem}-{counter}{suffix}"
        candidate = directory / name
        if not os.path.lexists(candidate):
            return candidate
    raise EvidenceExtractionError("Could not allocate a safe evidence filename.")


async def store_and_extract_upload(
    file: UploadFile, directory: Path, settings: Settings, *, defer_extraction: bool = False
) -> StoredEvidence:
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)  # noqa: ASYNC240 - one local directory before bounded async reads
    destination = _unique_destination(directory, file.filename or "evidence.bin")
    staging = directory / f".{destination.name}.{uuid.uuid4().hex}.uploading"
    digest = hashlib.sha256()
    total = 0
    descriptor = os.open(staging, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(descriptor, "wb") as output:
            while chunk := await file.read(READ_CHUNK_BYTES):
                total += len(chunk)
                if total > settings.max_evidence_bytes:
                    raise EvidenceExtractionError(
                        f"Evidence file exceeds the {settings.max_evidence_bytes // (1024 * 1024)} MB limit.",
                        status_code=413,
                    )
                digest.update(chunk)
                output.write(chunk)
            output.flush()
            os.fsync(output.fileno())
        if defer_extraction:
            suffix = Path(file.filename or destination.name).suffix.lower()
            if suffix not in {extension for extensions in ALLOWED_EXTENSIONS.values() for extension in extensions}:
                raise EvidenceExtractionError("This file extension is not supported as evidence.")
            detected, text, status = "application/octet-stream", None, "pending"
            metadata: dict[str, Any] = {"truncated": False, "deferred": True}
        else:
            detected, text, status, metadata = extract_evidence(staging, file.filename or destination.name, file.content_type, settings)
            validate_evidence_extension(file.filename or destination.name, detected)
        suffix = Path(file.filename or destination.name).suffix.lower()
        metadata.update(
            {
                "original_bytes": total,
                "claimed_mime_type": file.content_type,
                "detected_mime_type": detected,
                "validated_extension": suffix,
                "limits": {
                    "characters": settings.max_evidence_extracted_characters,
                    "lines": settings.max_evidence_extracted_lines,
                    "pdf_pages": settings.max_evidence_pdf_pages,
                },
            }
        )
        staging.replace(destination)
        return StoredEvidence(destination, digest.hexdigest(), detected, text, status, metadata)
    except Exception:
        staging.unlink(missing_ok=True)
        raise
    finally:
        await file.close()


def validate_evidence_extension(filename: str, detected: str) -> None:
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS.get(detected, set()):
        expected = ", ".join(sorted(ALLOWED_EXTENSIONS.get(detected, set())))
        raise EvidenceExtractionError(f"File contents are {detected}, but the extension is not valid for that content. Use: {expected}.")


def _bounded_text(text: str, settings: Settings) -> tuple[str, bool, int, str | None]:
    lines = text.splitlines()
    original_lines = len(lines)
    truncated = original_lines > settings.max_evidence_extracted_lines
    reason = "line limit" if truncated else None
    if truncated:
        lines = lines[: settings.max_evidence_extracted_lines]
    result = "\n".join(lines)
    if len(result) > settings.max_evidence_extracted_characters:
        result = result[: settings.max_evidence_extracted_characters]
        truncated = True
        reason = "character limit"
    if truncated:
        content_limit = max(0, settings.max_evidence_extracted_characters - len(TRUNCATION_MARKER))
        result = result[:content_limit] + TRUNCATION_MARKER
    return result, truncated, original_lines, reason


def _image_metadata(data: bytes, mime: str) -> dict[str, int]:
    if mime == "image/png" and len(data) >= 24:
        width, height = struct.unpack(">II", data[16:24])
        return {"width": width, "height": height}
    if mime == "image/gif" and len(data) >= 10:
        width, height = struct.unpack("<HH", data[6:10])
        return {"width": width, "height": height}
    if mime == "image/jpeg":
        index = 2
        while index + 9 < len(data):
            if data[index] != 0xFF:
                index += 1
                continue
            marker = data[index + 1]
            if marker in {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}:
                height, width = struct.unpack(">HH", data[index + 5 : index + 9])
                return {"width": width, "height": height}
            if index + 4 > len(data):
                break
            segment_length = struct.unpack(">H", data[index + 2 : index + 4])[0]
            if segment_length < 2:
                break
            index += 2 + segment_length
    return {}


def _detect_text_mime(text: str, filename: str) -> str:
    # Explicit source files are UTF-8 text, not CSV merely because code contains commas.
    if Path(filename).suffix.lower() in {".ino", ".cpp", ".cc", ".c", ".h", ".hpp", ".ini"}:
        return "text/plain"
    stripped = text.lstrip("\ufeff\r\n\t ")
    try:
        json.loads(stripped)
        return "application/json"
    except (json.JSONDecodeError, ValueError):
        pass
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        if sample.count("\n") >= 1 and sample.count(dialect.delimiter) >= 2:
            return "text/csv"
    except csv.Error:
        pass
    suffix = Path(filename).suffix.lower()
    if suffix in {".md", ".markdown"}:
        return "text/markdown"
    if suffix in {".yaml", ".yml"}:
        return "application/yaml"
    if suffix in {".diff", ".patch"} or ("diff --git " in sample and "@@" in sample):
        return "text/x-diff"
    if suffix in {".log", ".out"}:
        return "text/x-log"
    return "text/plain"


def extract_evidence(
    path: Path, filename: str, claimed_mime_type: str | None, settings: Settings
) -> tuple[str, str | None, str, dict[str, Any]]:
    with path.open("rb") as source:
        prefix = source.read(32)
    if prefix.startswith(b"%PDF-"):
        try:
            reader = PdfReader(path)
            if reader.is_encrypted:
                raise EvidenceExtractionError("Encrypted PDFs are not supported.")
            page_count = len(reader.pages)
            pages_to_read = min(page_count, settings.max_evidence_pdf_pages)
            text = "\n\n".join((reader.pages[index].extract_text() or "") for index in range(pages_to_read))
        except (PdfReadError, OSError, ValueError) as error:
            raise EvidenceExtractionError("The PDF is malformed or cannot be read safely.") from error
        bounded, text_truncated, original_lines, text_reason = _bounded_text(text, settings)
        truncated = page_count > settings.max_evidence_pdf_pages or text_truncated
        reason = "PDF page limit" if page_count > settings.max_evidence_pdf_pages else text_reason
        return (
            "application/pdf",
            bounded,
            "truncated" if truncated else "complete",
            {
                "page_count": page_count,
                "pages_extracted": pages_to_read,
                "original_characters": len(text),
                "original_lines": original_lines,
                "extracted_characters": len(bounded),
                "extracted_lines": len(bounded.splitlines()),
                "truncated": truncated,
                "truncation_reason": reason,
            },
        )

    image_mime = None
    if prefix.startswith(b"\x89PNG\r\n\x1a\n"):
        image_mime = "image/png"
    elif prefix.startswith(b"\xff\xd8\xff"):
        image_mime = "image/jpeg"
    elif prefix.startswith((b"GIF87a", b"GIF89a")):
        image_mime = "image/gif"
    if image_mime:
        with path.open("rb") as source:
            image_prefix = source.read(256 * 1024)
        return image_mime, None, "metadata_only", {**_image_metadata(image_prefix, image_mime), "truncated": False}

    if prefix.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")):
        raise EvidenceExtractionError("Compressed archives are not accepted as diagnosis evidence. Extract and select specific files.")
    if b"\x00" in prefix:
        raise EvidenceExtractionError("Unsupported binary evidence. Use text, JSON, CSV, PDF, PNG, JPEG, or GIF.")

    data = path.read_bytes()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise EvidenceExtractionError("Text evidence must use UTF-8 encoding.") from error
    detected = _detect_text_mime(text, filename)
    bounded, truncated, original_lines, reason = _bounded_text(text, settings)
    return (
        detected,
        bounded,
        "truncated" if truncated else "complete",
        {
            "original_characters": len(text),
            "original_lines": original_lines,
            "extracted_characters": len(bounded),
            "extracted_lines": len(bounded.splitlines()),
            "truncated": truncated,
            "truncation_reason": reason,
            "claimed_type_matched": claimed_mime_type in {None, "", detected},
        },
    )
