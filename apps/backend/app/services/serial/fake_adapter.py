"""Fake serial adapter — makes the app and demo fully usable without hardware.

Emits the spec's Frozen E-Ink boot sequence, then keeps reporting a stuck
BUSY line.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from app.schemas.contracts import SerialPortInfo

FAKE_PORT = "FAKE-ESP32"
BOOT_SCRIPT: tuple[str, ...] = ("Boot OK", "init display", "refresh start", "BUSY = HIGH", "BUSY = HIGH")


class FakeSerialAdapter:
    def __init__(self, interval_seconds: float = 0.4) -> None:
        self._connected = False
        self._interval = interval_seconds

    def list_ports(self) -> list[SerialPortInfo]:
        return [
            SerialPortInfo(
                device=FAKE_PORT,
                description="Simulated ESP32-S3 (demo device)",
                manufacturer="LastKnownGood",
                product="Fake ESP32-S3",
                serial_number="FAKE0001",
                vid=0x303A,
                pid=0x1001,
                is_fake=True,
            )
        ]

    async def connect(self, port: str, baud_rate: int) -> None:
        self._connected = True

    async def disconnect(self) -> None:
        self._connected = False

    async def read_lines(self) -> AsyncIterator[str]:
        for line in BOOT_SCRIPT:
            if not self._connected:
                return
            yield line
            await asyncio.sleep(self._interval)
        while self._connected:
            yield "BUSY = HIGH"
            await asyncio.sleep(max(self._interval, 1.0))
