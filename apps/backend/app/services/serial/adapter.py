"""SerialAdapter protocol — all hardware access goes through this interface."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Protocol, runtime_checkable

from app.schemas.contracts import SerialPortInfo


@runtime_checkable
class SerialAdapter(Protocol):
    def list_ports(self) -> list[SerialPortInfo]: ...

    async def connect(self, port: str, baud_rate: int) -> None: ...

    async def disconnect(self) -> None: ...

    def read_lines(self) -> AsyncIterator[str]: ...
