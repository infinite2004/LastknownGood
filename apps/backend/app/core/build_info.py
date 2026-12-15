"""Immutable packaged build provenance; development runs may have no stamp."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def build_info() -> dict[str, Any]:
    path = Path(__file__).resolve().parents[1] / "build-info.json"
    try:
        value = json.loads(path.read_text())
    except (OSError, ValueError):
        return {"available": False}
    return {"available": True, **value} if isinstance(value, dict) else {"available": False}
