#!/usr/bin/env python3
"""Explicit local Arduino compile: emit a small, untrusted evidence receipt.

Run this only on a trusted sketch/platform. Arduino platforms may run build hooks.
The wrapper issues no upload, serial open, shell command or AI request.
Trusted platform hooks are not sandboxed.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

# Load the repo-owned, standard-library-only source fingerprint implementation.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps/backend"))
from app.domain.arduino_source import aggregate_fingerprint, capture_sketch  # noqa: E402

MAX_RESULT_BYTES = 8 * 1024 * 1024
COMPILE_TIMEOUT = 120
MAX_MANIFEST_BYTES = 8500


def fingerprint(root: Path, snapshot: Path | None = None) -> str:
    return aggregate_fingerprint(capture_sketch(root, snapshot))


def run_build(cli: Path, sketch: Path, fqbn: str, output: Path) -> int:
    if cli.name != "arduino-cli" or not cli.is_file() or not os.access(cli, os.X_OK):
        raise ValueError("Select an installed, trusted arduino-cli executable.")
    if not re.fullmatch(r"[A-Za-z0-9_.:-]{3,160}", fqbn) or fqbn.count(":") < 2:
        raise ValueError("Use an explicit Arduino board FQBN (e.g. arduino:avr:uno).")
    if output.suffix != ".json" or output.exists() or output.is_symlink():
        raise ValueError("Select a new JSON receipt outside the sketch.")
    if output.parent.resolve() == sketch or sketch in output.parent.resolve().parents:
        raise ValueError("Save receipt outside the sketch source folder.")
    if os.name != "posix":
        raise ValueError("Compile receipt collector currently requires macOS or Linux.")
    version = subprocess.run(
        [str(cli), "version"], capture_output=True, text=True, timeout=10, check=True
    )
    match = re.search(r"Version:\s*([A-Za-z0-9.+-]{1,80})", version.stdout)
    if not match:
        raise ValueError("Arduino CLI version could not be identified.")
    code = -1
    error_class = "tool_output_invalid"
    summary = "Compiler response could not be validated."
    platform = None
    success = False
    # Raw compiler output stays private and temporary, not in the receipt.
    with (
        tempfile.TemporaryDirectory(prefix="lkg-arduino-build-") as tmp,
        (Path(tmp) / "stdout").open("w+b") as stdout,
        (Path(tmp) / "stderr").open("w+b") as stderr,
    ):
        snapshot = Path(tmp).resolve() / "source" / sketch.name
        source_files = capture_sketch(sketch, snapshot)
        before = aggregate_fingerprint(source_files)
        if (
            len(
                json.dumps(
                    source_files, separators=(",", ":"), ensure_ascii=False
                ).encode()
            )
            > MAX_MANIFEST_BYTES
        ):
            raise ValueError(
                "Source manifest too large for a complete receipt. Choose a smaller sketch."
            )
        try:
            proc = subprocess.Popen(
                [
                    str(cli),
                    "compile",
                    "--fqbn",
                    fqbn,
                    "--build-path",
                    str(Path(tmp) / "build"),
                    str(snapshot),
                    "--format",
                    "json",
                ],
                stdout=stdout,
                stderr=stderr,
                start_new_session=True,
            )
            try:
                code = proc.wait(timeout=COMPILE_TIMEOUT)
            except BaseException:
                # Terminate the process group, not just the CLI parent.
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
                raise
            stdout.seek(0, os.SEEK_END)
            if stdout.tell() <= MAX_RESULT_BYTES:
                stdout.seek(0)
                try:
                    parsed = json.load(stdout)
                    platform = (
                        parsed.get("builder_result", {})
                        .get("board_platform", {})
                        .get("version")
                    )
                    if not isinstance(platform, str) or not re.fullmatch(
                        r"[A-Za-z0-9.+-]{1,80}", platform
                    ):
                        platform = None
                    err = parsed.get("error", "")
                    if not isinstance(err, str):
                        raise TypeError("Malformed compiler error.")
                    if code == 0 and parsed.get("success") is True:
                        success, error_class, summary = True, "none", ""
                    elif code != 0 and parsed.get("success") is False:
                        error_class = (
                            "host_toolchain_architecture"
                            if "bad cpu type in executable" in err.lower()
                            else "build_failed"
                        )
                        summary = (
                            "Host compiler executable is incompatible with this CPU."
                            if error_class == "host_toolchain_architecture"
                            else "External build failed; inspect the Arduino IDE/CLI output locally."
                        )
                except (ValueError, TypeError, AttributeError):
                    pass
        except subprocess.TimeoutExpired:
            error_class, summary = (
                "tool_timeout",
                "External compile exceeded 120 seconds.",
            )
        try:
            after = fingerprint(sketch)
            snapshot_after = fingerprint(snapshot)
        except (OSError, ValueError):
            after = snapshot_after = None
    if before != after or before != snapshot_after:
        success, error_class, summary = (
            False,
            "source_changed",
            "Source changed while compiling; repeat the build.",
        )
    receipt = {
        "format": "lkg-external-build-receipt-v2",
        "recorded_at": dt.datetime.now(dt.UTC).isoformat(),
        "tool": "arduino-cli",
        "tool_version": match.group(1),
        "board_fqbn": fqbn,
        "platform_version": platform,
        "sketch": sketch.name + ".ino",
        "source_sha256": before,
        "source_scope": "sketch-tree",
        "source_files": source_files,
        "exit_code": code,
        "success": success,
        "error_class": error_class,
        "error": summary,
        "upload_performed": False,
        "physical_test_performed": False,
    }
    with output.open("x", encoding="utf-8") as f:
        json.dump(receipt, f, separators=(",", ":"), ensure_ascii=False)
        f.write("\n")
    print(
        f"Local receipt written ({error_class}); wrapper did not invoke upload: {output}"
    )
    return 0 if success else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--arduino-cli",
        required=True,
        type=Path,
        help="Trusted installed Arduino CLI path",
    )
    parser.add_argument(
        "--sketch", required=True, type=Path, help="Trusted Arduino sketch folder"
    )
    parser.add_argument("--fqbn", required=True)
    parser.add_argument(
        "--output",
        required=True,
        type=Path,
        help="New local JSON path outside the sketch",
    )
    args = parser.parse_args()
    try:
        if args.sketch.is_symlink() or not args.sketch.is_dir():
            raise ValueError("Choose a direct Arduino sketch folder.")
        return run_build(
            args.arduino_cli.absolute(),
            args.sketch.resolve(),
            args.fqbn,
            args.output.absolute(),
        )
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"Receipt not created: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
