#!/usr/bin/env python3
"""Generate the ByLX xfwm4 theme from the Greybird-dark geometry.

Greybird-dark ships 56 XPM files whose geometry and button shapes are proven
in XFCE, but whose colours are hard-coded greys. This script keeps every
dimension, colour slot and pixel map exactly as it is and only rewrites the
colour table, mapping each source colour onto the ByLX palette according to
the role it plays (frame base, edge line, body, glyph) and the state encoded
in the file name (active, inactive, prelight, pressed).

Usage: recolor_xfwm4.py <source-dir> <target-dir>
"""
import re
import sys
from pathlib import Path

# ByLX palette (shared with the Plymouth theme, terminal, mc skin and btop).
BASE = "#0B1026"
BASE_DARK = "#070B1A"
SURFACE = "#101B3D"
SURFACE_INACTIVE = "#0A1024"
SURFACE_PRELIGHT = "#18274F"
EDGE = "#22D3EE"
EDGE_INACTIVE = "#164E63"
EDGE_HOVER = "#4ADE80"
TEXT = "#E6F6FF"

# Accent per window button, so the controls read as cyan / magenta / green.
BUTTON_ACCENT = {
    "close": "#F472B6",
    "hide": "#22D3EE",
    "maximize": "#4ADE80",
    "menu": TEXT,
    "shade": "#A5F3FC",
    "stick": "#86EFAC",
}
FRAME_ACCENT = EDGE

# Source colours with a fixed role; everything else is treated as a glyph
# shade (anti-aliasing) and blended towards the accent.
ROLE_BY_SOURCE = {
    "#1D1F1F": "base",
    "#414343": "edge",
    "#3B3E3F": "body",
    "#19B1A2": "accent",
}

COLOR_LINE = re.compile(r'^"(.)\s+c\s+(\S+)"')


def hex_to_rgb(value):
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def rgb_to_hex(rgb):
    return "#%02X%02X%02X" % rgb


def luminance(rgb):
    r, g, b = (channel / 255 for channel in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def blend(first, second, factor):
    a = hex_to_rgb(first)
    b = hex_to_rgb(second)
    return rgb_to_hex(tuple(round(a[i] + (b[i] - a[i]) * factor) for i in range(3)))


def parse_state(name):
    for state in ("prelight", "pressed", "inactive", "active"):
        if f"-{state}" in name:
            return state
    return "active"


def parse_kind(name):
    for button in BUTTON_ACCENT:
        if name.startswith(button + "-"):
            return button
    return "frame"


def role_colors(state):
    """Base, edge and body colours for a bitmap.

    Every button bitmap carries the window's top border in row 1 (the edge
    colour appears nowhere else in those files), so buttons must use the same
    edge colour as the frame for the window state. Otherwise the border line
    breaks above the window controls. The one exception is the prelight state:
    the hovered button turns its part of the line green, so the pointer
    position stays readable without breaking the border.
    """
    if state == "inactive":
        base, body = BASE_DARK, SURFACE_INACTIVE
        edge = EDGE_INACTIVE
    elif state == "prelight":
        base, body = BASE, SURFACE_PRELIGHT
        edge = EDGE_HOVER
    elif state == "pressed":
        base, body = BASE_DARK, SURFACE_INACTIVE
        edge = EDGE
    else:
        base, body = BASE, SURFACE
        edge = EDGE
    return base, edge, body


def accent_for(kind, state):
    accent = BUTTON_ACCENT.get(kind, FRAME_ACCENT)
    if state == "inactive":
        return blend(accent, BASE_DARK, 0.45)
    return accent


def recolor(path, target):
    lines = path.read_text().splitlines()
    header_index = next(i for i, line in enumerate(lines) if re.match(r'^"\d+ \d+ \d+ \d+"', line))
    header = re.match(r'^"(\d+) (\d+) (\d+) (\d+)"', lines[header_index])
    width, height, ncolors, _cpp = (int(part) for part in header.groups())
    color_lines = lines[header_index + 1:header_index + 1 + ncolors]

    entries = []
    for line in color_lines:
        match = COLOR_LINE.match(line.strip())
        if not match:
            raise SystemExit(f"{path.name}: cannot parse colour line {line!r}")
        entries.append((match.group(1), match.group(2)))

    kind = parse_kind(path.stem)
    state = parse_state(path.stem)
    base, edge, body = role_colors(state)
    accent = accent_for(kind, state)

    glyph_sources = [
        value for _char, value in entries
        if value != "None" and value.upper() not in ROLE_BY_SOURCE
    ]
    glyph_lums = [luminance(hex_to_rgb(value)) for value in glyph_sources]
    low = min(glyph_lums) if glyph_lums else 0.0
    high = max(glyph_lums) if glyph_lums else 1.0

    mapping = {}
    for char, value in entries:
        if value == "None":
            mapping[char] = "None"
            continue
        role = ROLE_BY_SOURCE.get(value.upper())
        if role == "base":
            mapping[char] = base
        elif role == "edge":
            mapping[char] = edge
        elif role == "body":
            mapping[char] = body
        elif role == "accent":
            mapping[char] = accent
        else:
            # Glyph anti-aliasing: keep the relative brightness of the source
            # shade, but blend from the body colour towards the accent.
            span = high - low
            factor = 1.0 if span <= 0 else (luminance(hex_to_rgb(value)) - low) / span
            mapping[char] = blend(body, accent, 0.35 + 0.65 * factor)

    out = []
    for line in lines:
        match = COLOR_LINE.match(line.strip())
        if match:
            char, value = match.group(1), match.group(2)
            if value == "None":
                out.append(line)
                continue
            new_value = mapping[char]
            out.append(line.replace(value, new_value, 1))
        else:
            out.append(line)

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(out) + "\n")
    return width, height, ncolors


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    source = Path(sys.argv[1])
    target = Path(sys.argv[2])
    count = 0
    for path in sorted(source.glob("*.xpm")):
        width, height, ncolors = recolor(path, target / path.name)
        count += 1
    print(f"recoloured {count} XPM files into {target}")


if __name__ == "__main__":
    main()
