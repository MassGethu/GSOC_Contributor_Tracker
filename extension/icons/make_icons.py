"""Draw the extension icons (16/32/48/128 px PNGs) with the standard library only.

    python extension/icons/make_icons.py

The mark is the tracker's signature "interval strip": a night tile with three
blocks of activity in the source colours (editor cyan, chat violet, agent amber).
"""
import struct
import zlib
from pathlib import Path

NIGHT = (10, 14, 24)
BLOCKS = [  # (x0, x1) as fractions of the tile, colour
    ((0.16, 0.42), (34, 211, 238)),
    ((0.48, 0.64), (167, 139, 250)),
    ((0.70, 0.84), (251, 191, 36)),
]


def pixel(x: float, y: float, size: int) -> tuple:
    r = 0.22 * size                      # rounded tile corners
    cx = min(max(x, r), size - r)
    cy = min(max(y, r), size - r)
    if (x - cx) ** 2 + (y - cy) ** 2 > r * r:
        return (0, 0, 0, 0)
    u, v = x / size, y / size
    if 0.38 <= v <= 0.62:
        for (x0, x1), colour in BLOCKS:
            if x0 <= u <= x1:
                return (*colour, 255)
    if 0.36 <= v <= 0.64 and 0.12 <= u <= 0.88:
        return (20, 26, 40, 255)         # the strip's inset track
    return (*NIGHT, 255)


def png(size: int) -> bytes:
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            # 4x supersampling for smooth corners
            samples = [pixel(x + dx / 4, y + dy / 4, size) for dx in (0.5, 1.5, 2.5, 3.5)
                       for dy in (0.5, 1.5, 2.5, 3.5)]
            row += bytes(round(sum(s[i] for s in samples) / 16) for i in range(4))
        rows.append(bytes(row))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    for size in (16, 32, 48, 128):
        (here / f"{size}.png").write_bytes(png(size))
    print("icons written to", here)
