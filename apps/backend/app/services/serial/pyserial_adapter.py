"""Real serial adapter backed by pySerial. Reads happen in a worker thread so
the event loop never blocks on hardware."""

from __future__ import annotations

import asyncio
import errno
import logging
from collections.abc import AsyncIterator
from typing import Any

from app.schemas.contracts import SerialPortInfo

logger = logging.getLogger(__name__)


ERROR_DETAILS: dict[str, tuple[str, str]] = {
    "SERIAL_SESSION_SAVE_FAILED": (
        "The serial connection was closed because its session could not be saved.",
        "Review disk space and storage permissions, then retry.",
    ),
    "SERIAL_PERMISSION_DENIED": ("macOS denied access to this serial device.", "Check device permissions, then reconnect."),
    "SERIAL_PORT_BUSY": ("Another process is using this serial port.", "Close the other serial monitor, then reconnect."),
    "SERIAL_DEVICE_REMOVED": (
        "The serial device is no longer available.",
        "Reconnect the cable; automatic recovery requires a unique saved device identity.",
    ),
    "SERIAL_INVALID_BAUD": ("The selected baud rate is not supported.", "Select a supported baud rate and retry."),
    "SERIAL_OPEN_FAILED": ("The serial port could not be opened.", "Verify the port and cable, then retry or select another port."),
    "SERIAL_READ_FAILED": ("Reading from the serial device failed.", "Reconnect the device or continue the experiment without serial."),
    "SERIAL_AMBIGUOUS_DEVICE": (
        "More than one device matches the saved serial identity.",
        "Select the intended port manually; no replacement was opened.",
    ),
    "SERIAL_IDENTITY_UNVERIFIED": (
        "The saved serial device cannot be uniquely identified.",
        "Verify the device and explicitly select its port before connecting again.",
    ),
    "SERIAL_RECONNECT_IN_PROGRESS": (
        "The session is already managing its connection.",
        "Wait for the current reconnect attempt or disconnect to stop reading.",
    ),
    "SERIAL_RECONNECT_FAILED": (
        "Automatic reconnect attempts were exhausted.",
        "Reconnect now, select another port, or preserve the session for later.",
    ),
    "SERIAL_MALFORMED_DATA": (
        "The device emitted data that is not valid UTF-8.",
        "Check the baud rate; undecodable bytes were replaced safely.",
    ),
}


class SerialConnectionError(RuntimeError):
    def __init__(self, code: str, technical_detail: str | None = None) -> None:
        explanation, recovery_action = ERROR_DETAILS[code]
        super().__init__(explanation)
        self.code = code
        self.explanation = explanation
        self.recovery_action = recovery_action
        self.technical_detail = technical_detail


def classify_serial_error(error: BaseException, *, reading: bool = False) -> SerialConnectionError:
    detail = f"{type(error).__name__}: {error}"
    text = str(error).lower()
    error_number = getattr(error, "errno", None)
    if isinstance(error, ValueError) or "baud" in text:
        return SerialConnectionError("SERIAL_INVALID_BAUD", detail)
    if isinstance(error, PermissionError) or error_number in {errno.EACCES, errno.EPERM} or "permission" in text:
        return SerialConnectionError("SERIAL_PERMISSION_DENIED", detail)
    if error_number in {errno.EBUSY} or "busy" in text or "resource busy" in text:
        return SerialConnectionError("SERIAL_PORT_BUSY", detail)
    if error_number in {errno.ENOENT, errno.ENXIO, errno.ENODEV} or any(
        word in text for word in ("disconnected", "no such file", "not found")
    ):
        return SerialConnectionError("SERIAL_DEVICE_REMOVED", detail)
    return SerialConnectionError("SERIAL_READ_FAILED" if reading else "SERIAL_OPEN_FAILED", detail)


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
            # Construct the handle closed so pySerial does not assert its
            # default RTS/DTR values while opening the port. On ESP32 boards
            # those active-low signals are commonly wired to EN and GPIO0;
            # leaving them asserted can hold the target in reset.
            handle = serial.Serial(port=None, baudrate=baud_rate, timeout=1)
            handle.dtr = False
            handle.rts = False
            handle.port = port
            handle.open()

            # Monitoring must not pulse reset or discard the input buffer.
            # Driver-specific line behavior still requires physical validation.
            return handle

        opening = asyncio.create_task(asyncio.to_thread(_open))
        try:
            self._serial = await asyncio.shield(opening)
        except asyncio.CancelledError:
            # A worker may still open the port after a disconnect request.
            # Wait for it and close the handle instead of leaking a connection.
            try:
                handle = await opening
            except (serial.SerialException, OSError, ValueError):
                pass
            else:
                await asyncio.to_thread(handle.close)
            raise
        except (serial.SerialException, OSError, ValueError) as error:  # busy, missing, permission, invalid baud
            raise classify_serial_error(error) from error

    async def disconnect(self) -> None:
        handle, self._serial = self._serial, None
        if handle is not None:
            await asyncio.to_thread(handle.close)

    async def read_lines(self) -> AsyncIterator[str]:
        import serial

        while self._serial is not None:
            try:
                raw = await asyncio.to_thread(self._serial.readline, 65536)
            except (serial.SerialException, OSError) as error:
                raise classify_serial_error(error, reading=True) from error
            if raw:
                try:
                    yield raw.decode("utf-8").rstrip("\r\n")
                except UnicodeDecodeError:
                    logger.warning("SERIAL_MALFORMED_DATA: replaced undecodable bytes from the active device")
                    yield raw.decode("utf-8", errors="replace").rstrip("\r\n")
