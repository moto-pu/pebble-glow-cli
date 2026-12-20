"""Colour parsing for the command line."""

from __future__ import annotations

from .protocol import COLOR_COUNT, RGB

NAMED: dict[str, RGB] = {
    "black": (0, 0, 0),
    "off": (0, 0, 0),
    "white": (255, 255, 255),
    "red": (255, 0, 0),
    "green": (0, 255, 0),
    "blue": (0, 0, 255),
    "yellow": (255, 255, 0),
    "cyan": (0, 255, 255),
    "magenta": (255, 0, 255),
    "orange": (255, 128, 0),
    "purple": (128, 0, 255),
    "pink": (255, 64, 160),
}


def parse_color(text: str) -> RGB:
    """Parse '#RRGGBB', 'RRGGBB', '#RGB' or a colour name."""
    s = text.strip().lower()
    if s in NAMED:
        return NAMED[s]
    if s.startswith("#"):
        s = s[1:]
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        raise ValueError(f"unknown colour: {text!r} (use #RRGGBB or a name: {', '.join(NAMED)})")
    try:
        v = int(s, 16)
    except ValueError:
        raise ValueError(f"unknown colour: {text!r}") from None
    return (v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF


def expand_colors(colors: list[RGB]) -> list[RGB]:
    """Turn 1 or 5 colours into the 5 the speaker needs.

    1 colour fills all 5. 2-4 colours are spread as a linear gradient from
    top to bottom (the firmware then blends between the 5 points itself).
    """
    n = len(colors)
    if n == COLOR_COUNT:
        return list(colors)
    if n == 1:
        return [colors[0]] * COLOR_COUNT
    if 2 <= n < COLOR_COUNT:
        out = []
        for i in range(COLOR_COUNT):
            pos = i * (n - 1) / (COLOR_COUNT - 1)
            lo = int(pos)
            hi = min(lo + 1, n - 1)
            t = pos - lo
            out.append(tuple(round(a + (b - a) * t) for a, b in zip(colors[lo], colors[hi])))
        return out  # type: ignore[return-value]
    raise ValueError(f"give 1 to {COLOR_COUNT} colours, got {n}")
