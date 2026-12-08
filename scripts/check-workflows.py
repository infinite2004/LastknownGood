#!/usr/bin/env python3
"""Reject duplicate YAML keys and malformed workflow structure before pushing."""

from __future__ import annotations

import sys
from pathlib import Path

import yaml


class UniqueLoader(yaml.BaseLoader):
    pass


def mapping(loader, node):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        if key in result:
            raise ValueError(
                f"Duplicate YAML key {key!r} at line {key_node.start_mark.line + 1}"
            )
        result[key] = loader.construct_object(value_node)
    return result


UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    for path in sorted((root / ".github/workflows").glob("*.yml")):
        data = yaml.load(path.read_text(), Loader=UniqueLoader)
        if not isinstance(data, dict) or not data.get("on") or not data.get("jobs"):
            raise ValueError(f"{path.name}: workflow requires events and jobs")
        for name, job in data["jobs"].items():
            if not isinstance(job, dict) or not (job.get("steps") or job.get("uses")):
                raise ValueError(
                    f"{path.name}: job {name} has no steps or reusable workflow"
                )
        print(f"Validated {path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
