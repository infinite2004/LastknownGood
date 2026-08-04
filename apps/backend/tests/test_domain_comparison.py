"""Checkpoint snapshot comparison tests."""

from app.domain.comparison import compare_snapshots, has_differences


def _snapshot(busy_pin=25, firmware_hash="aaa"):
    return {
        "board": "ESP32-S3",
        "power_source": "USB",
        "serial": {"port": "/dev/ttyUSB0", "baud_rate": 115200},
        "pins": [
            {"signal_name": "BUSY", "board_pin": busy_pin, "direction": "input", "voltage": 3.3},
            {"signal_name": "RST", "board_pin": 26, "direction": "output", "voltage": 3.3},
        ],
        "components": [{"model": "Waveshare 7.5", "type": "display", "quantity": 1, "voltage": 3.3}],
        "firmware_hashes": {"eink.ino": firmware_hash},
        "dependencies": {"GxEPD2": "1.5.0"},
        "git": {"commit": "abc123", "branch": "main", "dirty": False},
        "evidence_ids": [1, 2],
    }


def test_identical_snapshots():
    diff = compare_snapshots(_snapshot(), _snapshot())
    assert diff["identical"] and not has_differences(diff)


def test_pin_change_detected_and_categorized():
    diff = compare_snapshots(_snapshot(busy_pin=26), _snapshot(busy_pin=25))
    assert not diff["identical"]
    changed = diff["pins"]["changed"]
    assert changed and changed[0]["signal_name"] == "BUSY"
    assert changed[0]["changes"]["board_pin"] == {"from": 26, "to": 25}


def test_firmware_hash_change_detected():
    diff = compare_snapshots(_snapshot(firmware_hash="aaa"), _snapshot(firmware_hash="bbb"))
    assert diff["firmware"]["changed"] == ["eink.ino"]


def test_added_and_removed_pins():
    left, right = _snapshot(), _snapshot()
    right["pins"].append({"signal_name": "DC", "board_pin": 27})
    left["pins"].append({"signal_name": "OLD", "board_pin": 5})
    diff = compare_snapshots(left, right)
    assert diff["pins"]["added"] == ["DC"] and diff["pins"]["removed"] == ["OLD"]


def test_power_and_serial_diffs():
    right = _snapshot()
    right["power_source"] = "battery"
    right["serial"]["baud_rate"] = 9600
    diff = compare_snapshots(_snapshot(), right)
    assert diff["power"] == {"from": "USB", "to": "battery"}
    assert diff["serial"]["baud_rate"] == {"from": 115200, "to": 9600}
