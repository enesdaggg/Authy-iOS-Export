"""Draw small images with smooth edges, which Tk cannot do by itself."""

import struct
import zlib
from collections.abc import Callable, Sequence

# Returns the distance from a point to the edge of a shape. It is negative inside the shape.
Shape = Callable[[float, float], float]


def box(left: float, top: float, right: float, bottom: float, radius: float) -> Shape:
    """Return a rectangle with rounded corners."""
    center_x, center_y = (left + right) / 2, (top + bottom) / 2
    inner_x, inner_y = (right - left) / 2 - radius, (bottom - top) / 2 - radius

    def distance(x: float, y: float) -> float:
        dx, dy = abs(x - center_x) - inner_x, abs(y - center_y) - inner_y
        outside = (max(dx, 0) ** 2 + max(dy, 0) ** 2) ** 0.5
        return float(outside + min(max(dx, dy), 0) - radius)

    return distance


def ring(center_x: float, center_y: float, radius: float, thickness: float) -> Shape:
    """Return a circle line. The radius is measured to the middle of the line."""

    def distance(x: float, y: float) -> float:
        from_center = ((x - center_x) ** 2 + (y - center_y) ** 2) ** 0.5
        return float(abs(from_center - radius) - thickness / 2)

    return distance


def draw(width: int, height: int, layers: Sequence[tuple[Shape, str]]) -> bytes:
    """Return a PNG image of shapes in ``#rrggbb`` colors, from back to front."""
    colors = [(shape, tuple(bytes.fromhex(color[1:]))) for shape, color in layers]
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        for x in range(width):
            red = green = blue = alpha = 0.0
            for shape, color in colors:
                cover = min(max(0.5 - shape(x + 0.5, y + 0.5), 0.0), 1.0)
                if not cover:
                    continue
                total = cover + alpha * (1 - cover)
                red, green, blue = (
                    (new * cover + old * alpha * (1 - cover)) / total
                    for new, old in zip(color, (red, green, blue), strict=True)
                )
                alpha = total
            rows += bytes(round(value) for value in (red, green, blue, alpha * 255))
    return _encode_png(width, height, bytes(rows))


def _encode_png(width: int, height: int, rows: bytes) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        checksum = zlib.crc32(kind + data)
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", checksum)

    # Eight bits per channel, with transparency.
    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )
