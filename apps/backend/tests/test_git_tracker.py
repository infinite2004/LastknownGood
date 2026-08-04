"""Git detection is read-only and resilient to non-repos."""

import subprocess

from app.services.firmware.git_tracker import get_git_state


def test_non_repo_returns_none(tmp_path):
    assert get_git_state(str(tmp_path)) is None
    assert get_git_state(None) is None
    assert get_git_state(str(tmp_path / "missing")) is None


def test_repo_state_detected(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.email", "t@t"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.name", "t"], check=True)
    (tmp_path / "main.ino").write_text("void setup(){}\n")
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-qm", "initial"], check=True)
    state = get_git_state(str(tmp_path))
    assert state is not None, "a freshly initialised repository must be detected"
    assert state["is_repo"] and state["commit"] and not state["dirty"]

    (tmp_path / "main.ino").write_text("void setup(){/*changed*/}\n")
    state = get_git_state(str(tmp_path))
    assert state is not None
    assert state["dirty"] and "main.ino" in state["changed_files"]
