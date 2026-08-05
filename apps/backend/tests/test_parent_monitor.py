"""Desktop ownership regression tests for the packaged backend."""

from __future__ import annotations

import os

import pytest

from app import main


def test_process_is_alive_for_current_process() -> None:
    assert main._process_is_alive(os.getpid()) is True


def test_process_is_alive_reports_missing_process(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(_pid: int, _signal: int) -> None:
        raise ProcessLookupError

    monkeypatch.setattr(main.os, "kill", missing)
    assert main._process_is_alive(12345) is False


@pytest.mark.asyncio
async def test_monitor_terminates_when_owner_disappears(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[int, int]] = []
    forced_exits: list[int] = []
    monkeypatch.setattr(main, "_process_is_alive", lambda _pid: False)
    monkeypatch.setattr(main.os, "kill", lambda pid, sig: calls.append((pid, sig)))
    monkeypatch.setattr(main.os, "_exit", lambda code: forced_exits.append(code))

    await main._monitor_desktop_processes({12345}, poll_seconds=0, termination_grace_seconds=0)

    assert calls == [(os.getpid(), main.signal.SIGTERM)]
    assert forced_exits == [0]
