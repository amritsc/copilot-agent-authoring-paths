"""Generate the agent icons with no image library: a 192x192 color icon and a 32x32 white outline.

Microsoft 365 requires both sizes exactly (agentpkg validate checks them). The design is a simple
three-bar chart, drawn as rectangles so the script stays dependency-free.

    python scripts/make_icons.py
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BLUE = (0, 99, 177, 255)
WHITE = (255, 255, 255, 255)
CLEAR = (0, 0, 0, 0)


def png(width: int, height: int, pixel) -> bytes:
    rows = b"".join(b"\x00" + b"".join(bytes(pixel(x, y)) for x in range(width)) for y in range(height))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)  # 8-bit RGBA
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b"")


def bars(size: int):
    """Rectangles (x0, y0, x1, y1) for three rising bars, scaled to the icon size."""
    unit = size / 32
    spec = [(7, 18, 11, 25), (14, 13, 18, 25), (21, 7, 25, 25)]
    return [tuple(round(v * unit) for v in rect) for rect in spec]


def inside(x: int, y: int, rects) -> bool:
    return any(x0 <= x < x1 and y0 <= y < y1 for x0, y0, x1, y1 in rects)


def color_icon(x: int, y: int):
    rects = bars(192)
    if inside(x, y, rects):
        return WHITE
    # Rounded square background: clear the corners outside a 24px radius.
    r, n = 24, 192
    cx = min(max(x, r), n - 1 - r)
    cy = min(max(y, r), n - 1 - r)
    return BLUE if (x - cx) ** 2 + (y - cy) ** 2 <= r * r else CLEAR


def outline_icon(x: int, y: int):
    return WHITE if inside(x, y, bars(32)) else CLEAR


def main() -> None:
    color, outline = png(192, 192, color_icon), png(32, 32, outline_icon)
    for project in ("mcp-plugin", "rest-plugin"):
        package = ROOT / "agents" / project / "appPackage"
        package.mkdir(parents=True, exist_ok=True)
        (package / "color.png").write_bytes(color)
        (package / "outline.png").write_bytes(outline)
    print("wrote color.png (192x192) and outline.png (32x32) for both agents")


if __name__ == "__main__":
    main()
