#!/usr/bin/env python3
"""Run the dependency-free domain test suite without pytest.

The domain tests are plain pytest-style functions with no fixtures, so they
can execute anywhere Python 3.12 exists. CI should still run the full suite
with `pytest`; this runner exists for constrained environments.
"""
from __future__ import annotations

import importlib
import inspect
import sys
import traceback
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "apps" / "backend"
sys.path.insert(0, str(BACKEND))

MODULES = [
    "tests.test_domain_safety",
    "tests.test_domain_workflow",
    "tests.test_domain_redaction",
    "tests.test_domain_comparison",
    "tests.test_domain_mock_diagnosis",
    "tests.test_domain_reporting",
    "tests.test_domain_hashing",
]


def main() -> int:
    passed, failed = 0, []
    for module_name in MODULES:
        module = importlib.import_module(module_name)
        for name, func in sorted(inspect.getmembers(module, inspect.isfunction)):
            if not name.startswith("test_"):
                continue
            try:
                func()
                passed += 1
                print(f"PASS  {module_name}.{name}")
            except Exception:
                failed.append(f"{module_name}.{name}")
                print(f"FAIL  {module_name}.{name}")
                traceback.print_exc()
    print(f"\n{passed} passed, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
