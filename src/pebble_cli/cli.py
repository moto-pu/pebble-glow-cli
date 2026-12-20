"""`pebble` command line."""

from __future__ import annotations

import argparse
import sys
from typing import Callable, Sequence

from . import __version__, protocol as p
from .colors import NAMED, expand_colors, parse_color
from .device import (
    PRODUCTS,
    DeviceError,
    DryRunTransport,
    Transport,
    find_devices,
    format_packet,
    lighting_entries,
    open_speaker,
)

DEFAULT_SLOT = 6  # same slot the SignalRGB plugin uses; it overwrites what Creative App has there


def _int_auto(text: str) -> int:
    """Accept decimal or 0x-prefixed hex."""
    return int(text, 0)


def _hex_byte(text: str) -> int:
    v = int(text.removeprefix("0x"), 16)
    if not 0 <= v <= 0xFF:
        raise argparse.ArgumentTypeError(f"not a byte: {text}")
    return v


def _effect(text: str) -> int:
    try:
        return p.effect_id(text)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from None


def _percent(text: str) -> int:
    v = int(text.rstrip("%"))
    if not 0 <= v <= 100:
        raise argparse.ArgumentTypeError("brightness must be 0-100")
    return v


def percent_to_byte(percent: int) -> int:
    return round(percent * 255 / 100)


def _slot(text: str) -> int:
    v = int(text)
    if not p.SLOT_MIN <= v <= p.SLOT_MAX:
        raise argparse.ArgumentTypeError(f"slot must be {p.SLOT_MIN}-{p.SLOT_MAX}")
    return v


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="pebble",
        description="Control the lighting of Creative Pebble X / X Plus speakers over USB.",
    )
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    ap.add_argument("-n", "--dry-run", action="store_true", help="print packets, do not touch the device")
    ap.add_argument("-d", "--device", type=int, default=0, help="index when several speakers are connected")
    ap.add_argument("--read-timeout", type=int, default=300, metavar="MS",
                    help="how long to wait for replies to queries (default 300)")
    sub = ap.add_subparsers(dest="command", required=True, metavar="COMMAND")

    sub.add_parser("list", help="show the speaker's HID interfaces")
    sub.add_parser("on", help="lighting on")
    sub.add_parser("off", help="lighting off")

    c = sub.add_parser("color", help="static colour(s), top of the speaker first",
                       description="1 colour fills the speaker; 2-5 colours make a top-to-bottom gradient. "
                                   f"Colours: #RRGGBB, #RGB or a name ({', '.join(NAMED)}).")
    c.add_argument("colors", nargs="+", metavar="COLOR")
    c.add_argument("-s", "--slot", type=_slot, default=DEFAULT_SLOT)

    e = sub.add_parser("effect", help="put an effect into a slot and activate it",
                       description="Effects (name = hex id): "
                                   + ", ".join(f"{n} = {i:02X}" for i, n in p.EFFECT_NAMES.items())
                                   + ". Names come from Creative App; see README for what is verified.")
    e.add_argument("effect", type=_effect, metavar="EFFECT")
    e.add_argument("-s", "--slot", type=_slot, default=DEFAULT_SLOT)
    e.add_argument("--speed", type=int, metavar="MS", help=f"also set speed ({p.SPEED_MIN_MS}-{p.SPEED_MAX_MS} ms)")
    e.add_argument("--direction", choices=list(p.DIRECTIONS), help="also set direction")
    e.add_argument("--color", nargs="+", metavar="COLOR", help="also set the colour: 1 colour (1-colour form, needed by morph) or 2-5 (5-colour form)")
    e.add_argument("--color2", metavar="COLOR", help="also set the second colour")

    br = sub.add_parser("brightness", help="lighting brightness in percent (0-100)")
    br.add_argument("percent", type=_percent)

    c2 = sub.add_parser("color2", help="second colour of a slot (used by morph)")
    c2.add_argument("color")
    c2.add_argument("-s", "--slot", type=_slot, default=DEFAULT_SLOT)

    di = sub.add_parser("direction", help="direction of a slot's effect (wave, chasers, peak-meter)")
    di.add_argument("direction", choices=list(p.DIRECTIONS))
    di.add_argument("-s", "--slot", type=_slot, default=DEFAULT_SLOT)
    di.add_argument("--flag", type=int, choices=[0, 1], default=0,
                    help="raw 5th byte Creative App sends (meaning unknown, default 0)")

    sp = sub.add_parser("speed", help=f"set a slot's speed in ms ({p.SPEED_MIN_MS}-{p.SPEED_MAX_MS})")
    sp.add_argument("ms", type=int)
    sp.add_argument("-s", "--slot", type=_slot, default=DEFAULT_SLOT)

    a = sub.add_parser("audio", help="audio-reactive lighting (peak-meter effect)")
    a.add_argument("-s", "--slot", type=_slot, default=DEFAULT_SLOT)

    sl = sub.add_parser("slot", help="make a slot (1-6) active")
    sl.add_argument("slot", type=_slot)

    sub.add_parser("effects", help="ask the speaker which effects it supports (prints raw replies)")
    de = sub.add_parser("describe", help="ask the speaker about one effect (prints raw replies)")
    de.add_argument("effect", type=_effect, metavar="EFFECT")

    r = sub.add_parser("raw", help="send any command: CMD [ARGS...] as hex bytes (experimental)")
    r.add_argument("bytes", nargs="+", type=_hex_byte, metavar="HEX")
    r.add_argument("--read", action="store_true", help="print replies afterwards")
    return ap


def packets_for(args: argparse.Namespace) -> tuple[list[bytes], bool]:
    """Packets to send for a command, and whether to read replies after."""
    cmd = args.command
    if cmd == "on":
        return [p.light(True)], False
    if cmd == "off":
        return [p.light(False)], False
    if cmd == "color":
        colors = expand_colors([parse_color(x) for x in args.colors])
        return [
            p.light(True),
            p.set_slot_effect(args.slot, p.EFFECT_STATIC),
            p.activate_slot(args.slot),
            p.set_colors(args.slot, colors),
        ], False
    if cmd == "effect":
        pkts = [p.light(True), p.set_slot_effect(args.slot, args.effect), p.activate_slot(args.slot)]
        if args.speed is not None:
            pkts.append(p.set_speed(args.slot, args.speed))
        if args.direction is not None:
            pkts.append(p.set_direction(args.slot, p.DIRECTIONS[args.direction]))
        if args.color is not None:
            # One colour goes out in the 1-colour form, which Morph needs;
            # several are expanded to the 5-colour form that Static uses.
            cols = [parse_color(x) for x in args.color]
            pkts.append(p.set_colors(args.slot, cols if len(cols) == 1 else expand_colors(cols)))
        if args.color2 is not None:
            pkts.append(p.set_color2(args.slot, parse_color(args.color2)))
        return pkts, False
    if cmd == "audio":
        return [
            p.light(True),
            p.set_slot_effect(args.slot, p.EFFECT_PEAK_METER),
            p.activate_slot(args.slot),
        ], False
    if cmd == "brightness":
        return [p.set_brightness(percent_to_byte(args.percent))], False
    if cmd == "color2":
        return [p.set_color2(args.slot, parse_color(args.color))], False
    if cmd == "direction":
        return [p.set_direction(args.slot, p.DIRECTIONS[args.direction], args.flag)], False
    if cmd == "speed":
        return [p.set_speed(args.slot, args.ms)], False
    if cmd == "slot":
        return [p.activate_slot(args.slot)], False
    if cmd == "effects":
        return [p.list_effects()], True
    if cmd == "describe":
        return [p.describe_effect(args.effect)], True
    if cmd == "raw":
        return [p.packet(args.bytes[0], args.bytes[1:])], args.read
    raise ValueError(f"unknown command: {cmd}")


def cmd_list() -> int:
    entries = find_devices()
    if not entries:
        print("No Pebble X / X Plus found over USB.")
        return 1
    lighting = {id(d) for d in lighting_entries(entries)}
    for d in entries:
        mark = "*" if id(d) in lighting else " "
        name = PRODUCTS.get(d["product_id"], "?")
        print(f"{mark} {d['vendor_id']:04X}:{d['product_id']:04X} {name}  "
              f"interface={d.get('interface_number')} usage_page=0x{d.get('usage_page', 0):04X} "
              f"usage=0x{d.get('usage', 0):04X}  path={d['path'].decode(errors='replace')}")
    print("(* = lighting interface used by this tool)")
    return 0


def run(args: argparse.Namespace, opener: Callable[[int], Transport] | None = None) -> int:
    if args.command == "list":
        return cmd_list()

    pkts, want_reply = packets_for(args)
    if args.dry_run:
        dev: Transport = DryRunTransport()
    else:
        dev = (opener or (lambda i: open_speaker(i)[0]))(args.device)
    try:
        for pkt in pkts:
            dev.write(pkt)
        if want_reply and not args.dry_run:
            got = 0
            while (data := dev.read(args.read_timeout)) is not None:
                print(format_packet(data))
                got += 1
            if not got:
                print(f"(no reply within {args.read_timeout} ms)", file=sys.stderr)
    finally:
        dev.close()
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    try:
        return run(args)
    except (DeviceError, ValueError) as e:
        print(f"pebble: error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
