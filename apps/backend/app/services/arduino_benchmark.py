"""Local comparison of two checksum-verified reported compile receipts.

A successful compile is not a physical known-good checkpoint. No compiler,
network, provider, serial port or upload is invoked by this comparison.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.arduino_source import MAX_FILES, MAX_SOURCE_BYTES, SOURCE_SUFFIXES, SourceFile, aggregate_fingerprint, capture_sketch

SHA = r"^[a-f0-9]{64}$"
VERSION = r"^[A-Za-z0-9.+-]{1,80}$"


class ManifestFile(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    relative_path: str = Field(min_length=1, max_length=1024)
    sha256: str = Field(pattern=SHA)
    bytes: int = Field(ge=0, le=MAX_SOURCE_BYTES)

    @field_validator("relative_path")
    @classmethod
    def safe_path(cls, value: str) -> str:
        if (
            "\\" in value
            or any(part in {"", ".", ".."} for part in value.split("/"))
            or any(ord(char) < 32 or ord(char) == 127 for char in value)
            or Path(value).suffix not in SOURCE_SUFFIXES
        ):
            raise ValueError("Invalid source path")
        return value

    def as_source(self) -> SourceFile:
        return {"relative_path": self.relative_path, "sha256": self.sha256, "bytes": self.bytes}


class ArduinoBuildReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    format: Literal["lkg-external-build-receipt-v0", "lkg-external-build-receipt-v1", "lkg-external-build-receipt-v2"]
    recorded_at: AwareDatetime
    tool: Literal["arduino-cli"]
    tool_version: str = Field(pattern=VERSION)
    board_fqbn: str = Field(pattern=r"^[A-Za-z0-9_.:-]{3,160}$")
    platform_version: str | None = Field(pattern=VERSION)
    sketch: str = Field(min_length=1, max_length=160)
    source_sha256: str = Field(pattern=SHA)
    source_scope: Literal["sketch-file", "sketch-tree"] | None = None
    source_files: list[ManifestFile] | None = Field(default=None, min_length=1, max_length=MAX_FILES)
    exit_code: int = Field(ge=-255, le=255)
    success: bool
    error_class: Literal["none", "host_toolchain_architecture", "build_failed", "source_changed", "tool_timeout", "tool_output_invalid"]
    error: str = Field(max_length=2000)
    upload_performed: Literal[False]
    physical_test_performed: Literal[False]

    @model_validator(mode="after")
    def validate_receipt(self) -> Self:
        if (
            self.board_fqbn.count(":") < 2
            or not self.sketch.endswith(".ino")
            or any(char in self.sketch for char in ("/", "\\"))
            or any(ord(char) < 32 or ord(char) == 127 for char in self.sketch)
            or self.success != (self.error_class == "none")
            or (self.success and (self.exit_code != 0 or bool(self.error)))
            or (not self.success and not self.error.strip())
            or (self.error_class in {"build_failed", "host_toolchain_architecture"} and self.exit_code == 0)
        ):
            raise ValueError("Contradictory or malformed compile receipt")
        if self.format == "lkg-external-build-receipt-v0":
            if self.source_scope not in {None, "sketch-file"} or self.source_files:
                raise ValueError("Legacy receipt scope mismatch")
        elif self.source_scope != "sketch-tree":
            raise ValueError("Missing sketch-tree scope")
        if self.format == "lkg-external-build-receipt-v2":
            manifest = self.source_files or []
            paths = {file.relative_path for file in manifest}
            if (
                not manifest
                or len(paths) != len(manifest)
                or self.sketch not in paths
                or sum(file.bytes for file in manifest) > MAX_SOURCE_BYTES
                or aggregate_fingerprint([file.as_source() for file in manifest]) != self.source_sha256
            ):
                raise ValueError("Source manifest is inconsistent")
        elif self.source_files:
            raise ValueError("Unexpected manifest on legacy receipt")
        return self


class ArduinoBenchmarkOut(BaseModel):
    project_id: int
    sketch_path: str
    baseline_evidence_id: int
    candidate_evidence_id: int
    baseline_board: str
    candidate_board: str
    baseline_outcome: Literal["reported_success"]
    candidate_outcome: Literal["reported_success", "reported_failure"]
    candidate_error_class: str
    toolchain_relation: Literal["same_reported", "different", "unverified"]
    source_relation: Literal["same", "changed", "not_comparable"]
    manifest_available: bool
    added_files: list[str]
    removed_files: list[str]
    changed_files: list[str]
    candidate_saved_bytes: Literal["match", "changed", "unavailable"]
    saved_source_sha256: str | None
    baseline_receipt_sha256: str
    candidate_receipt_sha256: str
    comparison_sha256: str = Field(pattern=SHA)
    next_safe_test: str
    limitations: list[str]


def compare_builds(
    project_id: int,
    sketch: Path,
    baseline_id: int,
    candidate_id: int,
    baseline: ArduinoBuildReceipt,
    candidate: ArduinoBuildReceipt,
    baseline_checksum: str,
    candidate_checksum: str,
) -> ArduinoBenchmarkOut:
    if baseline_id == candidate_id or not baseline.success:
        raise ValueError("Select a distinct reported successful compile as the baseline.")
    if baseline.sketch != sketch.name + ".ino" or candidate.sketch != baseline.sketch:
        raise ValueError("Select receipts for this linked sketch.")
    different_environment = (
        baseline.board_fqbn != candidate.board_fqbn
        or baseline.tool_version != candidate.tool_version
        or (
            baseline.platform_version is not None
            and candidate.platform_version is not None
            and baseline.platform_version != candidate.platform_version
        )
    )
    tools: Literal["same_reported", "different", "unverified"] = (
        "different"
        if different_environment
        else "same_reported"
        if baseline.platform_version and candidate.platform_version
        else "unverified"
    )
    comparable = baseline.source_scope == candidate.source_scope == "sketch-tree"
    relation: Literal["same", "changed", "not_comparable"] = (
        "not_comparable" if not comparable else "same" if baseline.source_sha256 == candidate.source_sha256 else "changed"
    )
    manifest = bool(baseline.source_files and candidate.source_files)
    left = {file.relative_path: file.sha256 for file in baseline.source_files or []}
    right = {file.relative_path: file.sha256 for file in candidate.source_files or []}
    added = sorted(right.keys() - left.keys()) if manifest else []
    removed = sorted(left.keys() - right.keys()) if manifest else []
    changed = sorted(path for path in left.keys() & right.keys() if left[path] != right[path]) if manifest else []
    current: Literal["match", "changed", "unavailable"] = "unavailable"
    saved_digest: str | None = None
    if candidate.source_scope == "sketch-tree":
        try:
            files = capture_sketch(sketch)
            if files == capture_sketch(sketch):
                saved_digest = aggregate_fingerprint(files)
                current = "match" if saved_digest == candidate.source_sha256 else "changed"
        except (ValueError, OSError):
            pass
    if candidate.error_class == "host_toolchain_architecture":
        next_step = "Check the compiler executable architecture and host compatibility. Repeat the same Verify before investigating wiring."
    elif candidate.error_class in {"tool_timeout", "tool_output_invalid", "source_changed"}:
        next_step = "Save and repeat a trusted Verify. Inspect the tool output; this receipt does not establish a source failure."
    elif tools != "same_reported":
        next_step = "Confirm board, compiler and platform versions; repeat Verify before attributing failure to source changes."
    elif candidate.success:
        next_step = (
            "Both report successful compilation. Record a separate hardware observation before declaring a physical known-good state."
        )
    elif relation == "changed":
        next_step = (
            "Review changed files and first compiler error. Verify baseline, then one change at a time. Do not change wiring."
            if manifest
            else "Reported source hash changed. Compare saved versions and first compiler error before changing hardware."
        )
    else:
        next_step = "Check compiler error and dependencies; no comparable source change established. Do not change wiring."
    result = ArduinoBenchmarkOut(
        project_id=project_id,
        sketch_path=str(sketch),
        baseline_evidence_id=baseline_id,
        candidate_evidence_id=candidate_id,
        baseline_board=baseline.board_fqbn,
        candidate_board=candidate.board_fqbn,
        baseline_outcome="reported_success",
        candidate_outcome="reported_success" if candidate.success else "reported_failure",
        candidate_error_class=candidate.error_class,
        toolchain_relation=tools,
        source_relation=relation,
        manifest_available=manifest,
        added_files=added,
        removed_files=removed,
        changed_files=changed,
        candidate_saved_bytes=current,
        saved_source_sha256=saved_digest,
        baseline_receipt_sha256=baseline_checksum,
        candidate_receipt_sha256=candidate_checksum,
        comparison_sha256="0" * 64,
        next_safe_test=next_step,
        limitations=[
            "This comparison validates receipt format and saved evidence checksums, not compiler authenticity or physical success.",
            "Reported platform/CLI versions do not attest libraries, build hooks, or complete dependency equality.",
            "Saved disk bytes do not include unsaved editor changes; repeat the check after editing.",
            "No cloud diagnosis, upload, serial connection or hardware test was performed by this comparison.",
        ],
    )
    body = json.dumps(result.model_dump(exclude={"comparison_sha256"}), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return result.model_copy(update={"comparison_sha256": hashlib.sha256(body).hexdigest()})
