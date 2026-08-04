"""Real serial adapter backed by pySerial. Reads happen in a worker thread so
the event loop never blocks on hardware."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from typing import Any

from app.schemas.contracts import SerialPortInfo

logger = logging.getLogger(__name__)


class SerialConnectionError(RuntimeError):
    pass


class PySerialAdapter:
    def __init__(self) -> None:
        # pySerial ships no type information, so the handle is Any by necessity.
        # It must still be declared: inferring it from `= None` would type the
        # attribute as None and silently reject every real assignment.
        self._serial: Any | None = None

    def list_ports(self) -> list[SerialPortInfo]:
        try:
            from serial.tools import list_ports
        except ImportError:
            logger.warning("pySerial is not installed; no real ports available.")
            return []
        ports: list[SerialPortInfo] = []
        for info in list_ports.comports():
            ports.append(
                SerialPortInfo(
                    device=info.device,
                    description=info.description,
                    manufacturer=info.manufacturer,
                    product=getattr(info, "product", None),
                    serial_number=info.serial_number,
                    vid=info.vid,
                    pid=info.pid,
                )
            )
        return ports

    async def connect(self, port: str, baud_rate: int) -> None:
        import serial

        def _open() -> Any:
            return serial.Serial(port=port, baudrate=baud_rate, timeout=1)

        try:
            self._serial = await asyncio.to_thread(_open)
        except serial.SerialException as error:  # busy, missing, permission
            raise SerialConnectionError(str(error)) from error

    async def disconnect(self) -> None:
        handle, self._serial = self._serial, None
        if handle is not None:
            await asyncio.to_thread(handle.close)

    async def read_lines(self) -> AsyncIterator[str]:
        import serial

        while self._serial is not None:
            try:
                raw = await asyncio.to_thread(self._serial.readline)
            except (serial.SerialException, OSError) as error:
                raise SerialConnectionError(f"Device disconnected: {error}") from error
            if raw:
                yield raw.decode("utf-8", errors="replace").rstrip("\r\n")
