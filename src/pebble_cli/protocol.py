"""Creative Pebble X lighting protocol: pure packet builders, no I/O.

Source: the "Protocol" section of the README of
https://github.com/nenakhov/signalrgb-creative-pebble-x (MIT), which was
worked out from USB captures of Creative App. Every command is a 64-byte
HID output report with report ID 3:

    03 6A 3A <len> 00 <cmd> <args...>   (zero-padded to 64 bytes)
    len = 1 (cmd) + number of argument bytes

Commands not listed in that README are not implemented here.
"""

from __future__ import annotations

from typing import Iterable, Sequence

REPORT_ID = 0x03
HEADER = (REPORT_ID, 0x6A, 0x3A)
PACKET_SIZE = 64
MAX_PAYLOAD = PACKET_SIZE - 5  # header(3) + len(1) + 00(1)

CMD_LIGHT = 0x25
CMD_BRIGHTNESS = 0x27
CMD_LIST_EFFECTS = 0x21
CMD_DESCRIBE_EFFECT = 0x22
CMD_SET_SLOT_EFFECT = 0x29
CMD_SET_SLOT_PARAM = 0x2B
CMD_ACTIVATE_SLOT = 0x2D

PARAM_COLORS = 0x01
PARAM_COLOR2 = 0x02
PARAM_SPEED = 0x03
PARAM_DIRECTION = 0x04

# Direction values Creative App sends are 1-4. 4 = bottom-to-top was checked
# on a real speaker; the other names follow Creative App's direction names
# and were not checked visually.
DIRECTIONS = {
    "left-to-right": 1,
    "right-to-left": 2,
    "top-to-bottom": 3,
    "bottom-to-top": 4,
}

SLOT_MIN, SLOT_MAX = 1, 6
SPEED_MIN_MS, SPEED_MAX_MS = 250, 6000
COLOR_COUNT = 5  # the README says a packet with 6+ colours is ignored

# Effect names follow the names Creative App uses. The id-to-name mapping is
# inferred: 03 is Static, only PeakMeter (0A) lacks a speed parameter in the
# speaker's own `22 <effect>` reply (fits an audio-driven effect), and the
# effects looked as named on a real speaker.
# The ids below are the 8 the speaker reports for `21`, in its order.
EFFECT_NAMES = {
    0x0B: "chasers",
    0x08: "aurora",
    0x0A: "peak-meter",  # audio reactive (inferred)
    0x09: "glowing",
    0x04: "wave",
    0x01: "colour-cycle",
    0x03: "static",
    0x07: "morph",
}
KNOWN_EFFECT_IDS = tuple(EFFECT_NAMES)
EFFECT_STATIC = 0x03
EFFECT_PEAK_METER = 0x0A


def effect_id(text: str) -> int:
    """Effect name (e.g. 'peak-meter') or hex id (e.g. '0A')."""
    key = text.strip().lower().replace("_", "-").replace("color", "colour")
    for k, v in EFFECT_NAMES.items():
        if v == key or v.replace("-", "") == key:
            return k
    try:
        v = int(key.removeprefix("0x"), 16)
    except ValueError:
        raise ValueError(f"unknown effect: {text!r} ({', '.join(EFFECT_NAMES.values())})") from None
    if not 0 <= v <= 0xFF:
        raise ValueError(f"effect id out of range: {text!r}")
    return v

RGB = tuple[int, int, int]


def packet(cmd: int, args: Iterable[int] = ()) -> bytes:
    """Build one 64-byte output report for a command and its arguments."""
    body = [cmd, *args]
    if len(body) > MAX_PAYLOAD:
        raise ValueError(f"command too long: {len(body)} bytes (max {MAX_PAYLOAD})")
    for b in body:
        if not 0 <= b <= 0xFF:
            raise ValueError(f"byte out of range: {b}")
    data = bytes([*HEADER, len(body), 0x00, *body])
    return data.ljust(PACKET_SIZE, b"\x00")


def _check_slot(slot: int) -> None:
    if not SLOT_MIN <= slot <= SLOT_MAX:
        raise ValueError(f"slot must be {SLOT_MIN}-{SLOT_MAX}: {slot}")


def light(on: bool) -> bytes:
    return packet(CMD_LIGHT, [0x01 if on else 0x00])


def set_slot_effect(slot: int, effect: int) -> bytes:
    _check_slot(slot)
    return packet(CMD_SET_SLOT_EFFECT, [slot, effect])


def activate_slot(slot: int) -> bytes:
    _check_slot(slot)
    return packet(CMD_ACTIVATE_SLOT, [slot])


def set_colors(slot: int, colors: Sequence[RGB]) -> bytes:
    """Set the slot's colour parameter: 5 colours (top first) or 1 colour.

    Static takes 5 colours (README of the reference plugin). Morph ignored a
    5-colour packet and took a 1-colour one (seen on the real speaker,
    2026-12-20). Which form other effects take is not known.
    """
    _check_slot(slot)
    if len(colors) not in (1, COLOR_COUNT):
        raise ValueError(f"1 or {COLOR_COUNT} colours are needed, got {len(colors)}")
    args = [slot, PARAM_COLORS, 0x01]
    for r, g, b in colors:
        args += [0xFF, b, g, r]  # FF B G R
    return packet(CMD_SET_SLOT_PARAM, args)


def set_speed(slot: int, ms: int) -> bytes:
    _check_slot(slot)
    if not SPEED_MIN_MS <= ms <= SPEED_MAX_MS:
        raise ValueError(f"speed must be {SPEED_MIN_MS}-{SPEED_MAX_MS} ms: {ms}")
    return packet(CMD_SET_SLOT_PARAM, [slot, PARAM_SPEED, ms & 0xFF, ms >> 8])


def list_effects() -> bytes:
    return packet(CMD_LIST_EFFECTS)


def describe_effect(effect: int) -> bytes:
    return packet(CMD_DESCRIBE_EFFECT, [effect])


def set_brightness(value: int) -> bytes:
    """Lighting brightness, 0-255 (Creative App sends `27 <value>`)."""
    if not 0 <= value <= 0xFF:
        raise ValueError(f"brightness must be 0-255: {value}")
    return packet(CMD_BRIGHTNESS, [value])


def set_color2(slot: int, color: RGB) -> bytes:
    """Second colour (used by Morph): `2B <slot> 02 01 FF B G R`."""
    _check_slot(slot)
    r, g, b = color
    return packet(CMD_SET_SLOT_PARAM, [slot, PARAM_COLOR2, 0x01, 0xFF, b, g, r])


def set_direction(slot: int, direction: int, flag: int = 0) -> bytes:
    """Direction: `2B <slot> 04 <direction> <flag>`.

    Creative App was seen sending a 5th byte, 00 except once 01. Its meaning
    is not known, so it is exposed as a raw flag.
    """
    _check_slot(slot)
    if direction not in DIRECTIONS.values():
        raise ValueError(f"direction must be 1-4: {direction}")
    if flag not in (0, 1):
        raise ValueError(f"flag must be 0 or 1: {flag}")
    return packet(CMD_SET_SLOT_PARAM, [slot, PARAM_DIRECTION, direction, flag])
