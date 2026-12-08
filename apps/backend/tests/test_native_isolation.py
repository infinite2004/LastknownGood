from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from app.core.config import Settings
from app.core.native_testing import validate_native_test


def harness():
    path = Path(__file__).resolve().parents[3] / "scripts/native-test-harness.py"
    spec = importlib.util.spec_from_file_location("native_harness", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def owner_root(path):
    path.mkdir(mode=0o700)
    path.chmod(0o700)
    marker = path / ".native-test-owner"
    marker.write_text("synthetic owner only")
    marker.chmod(0o600)
    return path


def test_harness_rejects_default_alias_relative_and_unowned_roots(tmp_path):
    module = harness()
    root = owner_root(tmp_path / "isolated")
    default = tmp_path / "ordinary-application-data"
    module.validate_root(root, default)
    alias = tmp_path / "alias"
    alias.symlink_to(root)
    for candidate in (alias, Path("relative"), default, tmp_path):
        with pytest.raises(ValueError):
            module.validate_root(candidate, default)
    root.chmod(0o755)
    with pytest.raises(ValueError):
        module.validate_root(root, default)


def test_backend_fails_before_writes_for_wrong_database_or_provider(tmp_path, monkeypatch):
    root = owner_root(tmp_path / "isolated")
    monkeypatch.setenv("LKG_DATA_DIR", str(root))
    settings = Settings(data_dir=root, native_test_mode=True, seed_demo_project=False, ai_provider="mock")
    validate_native_test(settings)
    for changes in ({"database_url": f"sqlite:///{tmp_path / 'wrong.db'}"}, {"ai_provider": "openai"}, {"seed_demo_project": True}):
        with pytest.raises(RuntimeError):
            validate_native_test(settings.model_copy(update=changes))
    assert not (root / "database").exists()
    assert not (tmp_path / "wrong.db").exists()


def test_backend_rejects_symlink_alias_even_when_settings_normalizes_it(tmp_path, monkeypatch):
    root = owner_root(tmp_path / "isolated")
    alias = tmp_path / "alias"
    alias.symlink_to(root)
    monkeypatch.setenv("LKG_DATA_DIR", str(alias))
    settings = Settings(data_dir=alias, native_test_mode=True, seed_demo_project=False)
    with pytest.raises(RuntimeError):
        validate_native_test(settings)


def test_native_fingerprint_detects_changes_without_opening_sqlite(tmp_path):
    module = harness()
    ordinary = tmp_path / "ordinary"
    ordinary.mkdir()
    (ordinary / "example.db").write_bytes(b"Synthetic file, never an actual project DB")
    before = module.tree_fingerprint(ordinary)
    assert module.tree_fingerprint(ordinary) == before
    (ordinary / "example.db").write_bytes(b"changed")
    assert module.tree_fingerprint(ordinary) != before
