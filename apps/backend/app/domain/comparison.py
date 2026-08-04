"""Categorized comparison between two checkpoint snapshots.

Snapshots are the plain-dict ``snapshot_json`` payloads stored on checkpoints:
{ board, power_source, serial: {port, baud_rate}, pins: [...], components: [...],
  firmware_hashes: {path: sha256}, git: {...}, dependencies: {...}, evidence_ids: [...] }
"""

from __future__ import annotations

from typing import Any


def _index(items: list[dict[str, Any]] | None, key: str) -> dict[str, dict[str, Any]]:
    return {str(item.get(key, "")): item for item in (items or [])}


def _diff_keyed(
    left: list[dict[str, Any]] | None,
    right: list[dict[str, Any]] | None,
    key: str,
    fields: list[str],
) -> dict[str, Any]:
    left_index, right_index = _index(left, key), _index(right, key)
    added = sorted(set(right_index) - set(left_index))
    removed = sorted(set(left_index) - set(right_index))
    changed: list[dict[str, Any]] = []
    for name in sorted(set(left_index) & set(right_index)):
        deltas = {
            f: {"from": left_index[name].get(f), "to": right_index[name].get(f)}
            for f in fields
            if left_index[name].get(f) != right_index[name].get(f)
        }
        if deltas:
            changed.append({key: name, "changes": deltas})
    return {"added": added, "removed": removed, "changed": changed}


def _diff_mapping(left: dict[str, Any] | None, right: dict[str, Any] | None) -> dict[str, Any]:
    left, right = left or {}, right or {}
    added = sorted(set(right) - set(left))
    removed = sorted(set(left) - set(right))
    changed = sorted(k for k in set(left) & set(right) if left[k] != right[k])
    return {"added": added, "removed": removed, "changed": changed}


def _diff_scalar(left: Any, right: Any) -> dict[str, Any] | None:
    return None if left == right else {"from": left, "to": right}


def compare_snapshots(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    """Return categorized differences between two snapshots (left -> right)."""
    result: dict[str, Any] = {
        "pins": _diff_keyed(left.get("pins"), right.get("pins"), "signal_name", ["board_pin", "direction", "voltage", "component"]),
        "components": _diff_keyed(left.get("components"), right.get("components"), "model", ["type", "quantity", "voltage"]),
        "firmware": _diff_mapping(left.get("firmware_hashes"), right.get("firmware_hashes")),
        "dependencies": _diff_mapping(left.get("dependencies"), right.get("dependencies")),
        "power": _diff_scalar(left.get("power_source"), right.get("power_source")),
        "board": _diff_scalar(left.get("board"), right.get("board")),
        "serial": {
            "port": _diff_scalar((left.get("serial") or {}).get("port"), (right.get("serial") or {}).get("port")),
            "baud_rate": _diff_scalar((left.get("serial") or {}).get("baud_rate"), (right.get("serial") or {}).get("baud_rate")),
        },
        "git": {
            "commit": _diff_scalar((left.get("git") or {}).get("commit"), (right.get("git") or {}).get("commit")),
            "branch": _diff_scalar((left.get("git") or {}).get("branch"), (right.get("git") or {}).get("branch")),
            "dirty": _diff_scalar((left.get("git") or {}).get("dirty"), (right.get("git") or {}).get("dirty")),
        },
        "evidence": _diff_mapping(
            {str(i): True for i in left.get("evidence_ids", [])},
            {str(i): True for i in right.get("evidence_ids", [])},
        ),
    }
    result["identical"] = not has_differences(result)
    return result


def has_differences(diff: dict[str, Any]) -> bool:
    def _busy(value: Any) -> bool:
        if value is None:
            return False
        if isinstance(value, dict):
            if set(value) == {"from", "to"}:
                return True
            return any(_busy(v) for k, v in value.items() if k != "identical")
        if isinstance(value, list):
            return bool(value)
        return False

    return any(_busy(v) for k, v in diff.items() if k != "identical")
