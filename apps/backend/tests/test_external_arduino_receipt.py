"""The collector is explicitly invoked with a fake executable, never hardware."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest


@pytest.fixture
def collector() -> Any:
    script = Path(__file__).resolve().parents[3] / "scripts" / "arduino-build-receipt.py"
    spec = importlib.util.spec_from_file_location("arduino_receipt", script)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fake_cli(tmp_path: Path, response: str, returncode: int, *, mutate: bool = False) -> Path:
    cli = tmp_path / "arduino-cli"
    cli.write_text(
        f"#!{sys.executable}\n"
        "import pathlib, sys\n"
        "if sys.argv[1:] == ['version']:\n"
        " print('arduino-cli Version: 1.6.0'); sys.exit(0)\n"
        "assert sys.argv[1] == 'compile' and 'upload' not in sys.argv\n"
        "assert sys.argv[2:4] == ['--fqbn','arduino:avr:uno']\n"
        "assert '--build-path' in sys.argv and 'json' in sys.argv\n"
        + ("(pathlib.Path(sys.argv[-3]) / 'Sketch.ino').write_text('changed')\n" if mutate else "")
        + f"print({response!r}); sys.exit({returncode})\n"
    )
    cli.chmod(0o700)
    return cli


@pytest.mark.parametrize(
    ("data", "returncode", "mutate", "expected"),
    [
        ('{"success":true,"builder_result":{"board_platform":{"version":"1.8.8"}}}', 0, False, "none"),
        ('{"success":false,"error":"bad CPU type in executable"}', 1, False, "host_toolchain_architecture"),
        ('{"success":false,"error":"confidential compiler output"}', 1, False, "build_failed"),
        ("not json", 0, False, "tool_output_invalid"),
        ('{"success":true}', 0, True, "source_changed"),
    ],
)
def test_reported_builds(collector: Any, tmp_path: Path, data: str, returncode: int, mutate: bool, expected: str) -> None:
    sketch = tmp_path / "Sketch"
    sketch.mkdir()
    (sketch / "Sketch.ino").write_text("void setup() {}")
    (sketch / "pins.h").write_text("#define SDA_PIN 4")
    before = collector.fingerprint(sketch)
    result = tmp_path / "receipt.json"
    cli = fake_cli(tmp_path, data, returncode, mutate=mutate)
    exit_status = collector.run_build(cli, sketch, "arduino:avr:uno", result)
    receipt = json.loads(result.read_text())
    assert receipt["source_sha256"] == before
    assert receipt["source_scope"] == "sketch-tree"
    assert receipt["format"] == "lkg-external-build-receipt-v2"
    assert collector.aggregate_fingerprint(receipt["source_files"]) == before
    assert [f["relative_path"] for f in receipt["source_files"]] == ["Sketch.ino", "pins.h"]
    assert receipt["error_class"] == expected
    assert receipt["exit_code"] == returncode
    assert receipt["success"] is (expected == "none")
    assert exit_status == (0 if expected == "none" else 1)
    assert not receipt["upload_performed"] and not receipt["physical_test_performed"]
    assert "confidential compiler output" not in result.read_text()


def test_source_fingerprint_changes_and_refuses_symlink(collector: Any, tmp_path: Path) -> None:
    sketch = tmp_path / "Sketch"
    sketch.mkdir()
    (sketch / "Sketch.ino").write_text("void setup() {}")
    before = collector.fingerprint(sketch)
    (sketch / "pins.h").write_text("#define SDA_PIN 4")
    assert collector.fingerprint(sketch) != before
    (sketch / "other.h").symlink_to(sketch / "pins.h")
    with pytest.raises(ValueError, match="symlink"):
        collector.fingerprint(sketch)


def test_timeout_stops_compiler_process_group(collector: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import time

    sketch = tmp_path / "Sketch"
    sketch.mkdir()
    (sketch / "Sketch.ino").write_text("void setup() {}")
    marker = tmp_path / "escaped-child"
    cli = tmp_path / "arduino-cli"
    child = f"import time,pathlib; time.sleep(0.7); pathlib.Path({str(marker)!r}).write_text('ran')"
    cli.write_text(
        f"#!{sys.executable}\n"
        "import subprocess, sys, time\n"
        "if sys.argv[1:] == ['version']:\n"
        " print('arduino-cli Version: 1.6.0'); sys.exit(0)\n"
        f"subprocess.Popen([sys.executable,'-c',{child!r}]); time.sleep(10)\n"
    )
    cli.chmod(0o700)
    monkeypatch.setattr(collector, "COMPILE_TIMEOUT", 0.2)
    assert collector.run_build(cli, sketch, "arduino:avr:uno", tmp_path / "receipt.json") == 1
    assert json.loads((tmp_path / "receipt.json").read_text())["error_class"] == "tool_timeout"
    time.sleep(0.9)
    assert not marker.exists()
