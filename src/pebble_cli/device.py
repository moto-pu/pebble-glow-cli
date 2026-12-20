"""USB HID access to the speaker, via the `hidapi` package (cython-hidapi)."""

from __future__ import annotations

import sys
from typing import Protocol

VENDOR_ID = 0x041E
PRODUCTS = {
    0x3299: "Creative Pebble X",
    0x329A: "Creative Pebble X Plus",
}
# The lighting commands go to HID interface 0, vendor collection 0xFF01
# (README of nenakhov/signalrgb-creative-pebble-x).
INTERFACE = 0
USAGE_PAGE = 0xFF01


class DeviceError(Exception):
    pass


class Transport(Protocol):
    def write(self, data: bytes) -> None: ...
    def read(self, timeout_ms: int) -> bytes | None: ...
    def close(self) -> None: ...


def _hid():
    try:
        import hid  # type: ignore[import-not-found]
    except ImportError as e:  # pragma: no cover - depends on the environment
        raise DeviceError(
            "the 'hidapi' package could not be loaded. Install it with `pip install hidapi`."
        ) from e
    return hid


def find_devices() -> list[dict]:
    """All HID entries of a Pebble X / X Plus, every interface and collection."""
    hid = _hid()
    return [d for d in hid.enumerate(VENDOR_ID, 0) if d.get("product_id") in PRODUCTS]


def lighting_entries(entries: list[dict]) -> list[dict]:
    return [
        d
        for d in entries
        if d.get("interface_number") == INTERFACE and d.get("usage_page") == USAGE_PAGE
    ]


class HidTransport:
    def __init__(self, path: bytes):
        hid = _hid()
        self._dev = hid.device()
        try:
            self._dev.open_path(path)
        except OSError as e:
            raise DeviceError(f"could not open the speaker ({path!r}): {e}") from e

    def write(self, data: bytes) -> None:
        n = self._dev.write(data)
        if n < 0:
            raise DeviceError(f"write failed: {self._dev.error()}")

    def read(self, timeout_ms: int) -> bytes | None:
        data = self._dev.read(64, timeout_ms)
        return bytes(data) if data else None

    def close(self) -> None:
        self._dev.close()


def open_speaker(index: int = 0) -> tuple[HidTransport, dict]:
    entries = lighting_entries(find_devices())
    if not entries:
        raise DeviceError(
            "no Pebble X lighting interface found. Connect the speaker over USB "
            "(Bluetooth does not carry lighting). Run `pebble list` to see what is visible."
        )
    if index >= len(entries):
        raise DeviceError(f"device index {index} not found ({len(entries)} available)")
    entry = entries[index]
    return HidTransport(entry["path"]), entry


class DryRunTransport:
    """Prints each packet instead of sending it."""

    def __init__(self, out=None):
        self.out = out or sys.stdout
        self.sent: list[bytes] = []

    def write(self, data: bytes) -> None:
        self.sent.append(data)
        print(format_packet(data), file=self.out)

    def read(self, timeout_ms: int) -> bytes | None:
        return None

    def close(self) -> None:
        pass


def format_packet(data: bytes) -> str:
    """Hex dump with the zero padding cut off.

    For our own packets the length byte (offset 3) tells where the payload
    ends, so a trailing 00 argument (e.g. `25 00`) is still shown. For other
    data only trailing zeros are dropped.
    """
    if len(data) >= 5 and data[:3] == bytes([0x03, 0x6A, 0x3A]) and 5 + data[3] <= len(data):
        end = 5 + data[3]
    else:
        end = max(len(data.rstrip(b"\x00")), 5)
    shown = data[:end]
    return " ".join(f"{b:02X}" for b in shown) + (" ..." if len(shown) < len(data) else "")
