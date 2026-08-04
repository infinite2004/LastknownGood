"""Read-only Git introspection via subprocess. Never commits, pushes, or
mutates the repository in any way."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)
_TIMEOUT = 10


def _git(repo: Path, *args: str) -> str | None:
    """Run a read-only git command and return stdout, or None on any failure.

    Security notes for the S603/S607 suppressions below:
    * `shell=False` (the default) and a fixed argv list — no string is ever
      interpolated into a shell, so repository paths cannot inject commands.
    * `git` is resolved from PATH deliberately: the whole point is to inspect
      the user's own git installation, and hard-coding `/usr/bin/git` would
      break Homebrew, Xcode CLT, and nix installs alike.
    * Only read-only subcommands are ever passed by callers in this module;
      committing, pushing, resetting, and checking out are never invoked.
    """
    try:
        result = subprocess.run(  # noqa: S603 - fixed argv, shell=False, read-only subcommands
            ["git", "-C", str(repo), *args],  # noqa: S607 - user's own git, resolved from PATH by design
            capture_output=True,
            text=True,
            timeout=_TIMEOUT,
            check=False,
        )
        return result.stdout.strip() if result.returncode == 0 else None
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None


def get_git_state(path: str | None) -> dict[str, Any] | None:
    """Return branch, commit, dirty flag, changed files, and a diff summary,
    or None if the path is not inside a Git work tree (or Git is missing)."""
    if not path:
        return None
    repo = Path(path)
    if not repo.is_dir():
        return None
    inside = _git(repo, "rev-parse", "--is-inside-work-tree")
    if inside != "true":
        return None
    branch = _git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    commit = _git(repo, "rev-parse", "HEAD")
    status = _git(repo, "status", "--porcelain") or ""
    changed_files = [parts[1] for line in status.splitlines() if line.strip() and len(parts := line.strip().split(maxsplit=1)) == 2]
    diff_stat = _git(repo, "diff", "--stat") or ""
    return {
        "is_repo": True,
        "branch": branch,
        "commit": commit,
        "commit_short": commit[:8] if commit else None,
        "dirty": bool(changed_files),
        "changed_files": changed_files[:100],
        "diff_summary": diff_stat[-4000:],
    }


def get_dirty_diff(path: str | None, max_bytes: int = 200_000) -> str | None:
    if not path:
        return None
    diff = _git(Path(path), "diff")
    if diff is None:
        return None
    return diff[:max_bytes]


def compare_commits(path: str, left: str, right: str) -> str | None:
    return _git(Path(path), "diff", "--stat", f"{left}..{right}")
