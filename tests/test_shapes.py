import struct
import zlib

from authy_export.gui.shapes import box, draw, ring


def read_pixels(png, width, height):
    """Decode the only kind of PNG that the module writes."""
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    chunks, position = {}, 8
    while position < len(png):
        (length,) = struct.unpack(">I", png[position : position + 4])
        kind, data = png[position + 4 : position + 8], png[position + 8 : position + 8 + length]
        assert struct.pack(">I", zlib.crc32(kind + data)) == png[position + 8 + length :][:4]
        chunks[kind], position = data, position + 12 + length
    assert struct.unpack(">II", chunks[b"IHDR"][:8]) == (width, height)
    rows, stride = zlib.decompress(chunks[b"IDAT"]), 4 * width + 1
    return lambda x, y: tuple(rows[y * stride + 1 + 4 * x :][:4])


def test_box_has_smooth_transparent_corners():
    pixel = read_pixels(draw(20, 10, [(box(0, 0, 20, 10, 4), "#102030")]), 20, 10)
    assert pixel(10, 5) == (0x10, 0x20, 0x30, 255)
    assert pixel(0, 0)[3] == 0
    assert 0 < pixel(1, 1)[3] < 255


def test_later_shapes_cover_earlier_ones():
    layers = [(box(0, 0, 11, 11, 0), "#ffffff"), (ring(5.5, 5.5, 4, 2), "#000000")]
    pixel = read_pixels(draw(11, 11, layers), 11, 11)
    assert pixel(5, 5) == (255, 255, 255, 255)
    assert pixel(1, 5) == (0, 0, 0, 255)
