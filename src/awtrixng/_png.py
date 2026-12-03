"""A minimal PNG encoder for pictures of the display."""

import struct
import zlib
from typing import Final

_SIGNATURE: Final = b"\x89PNG\r\n\x1a\n"
# 8 bits per channel, color type 2 (RGB), and no interlacing.
_BIT_DEPTH: Final = 8
_COLOR_TYPE_RGB: Final = 2
_BYTES_PER_PIXEL: Final = 3


def _chunk(kind: bytes, data: bytes) -> bytes:
    """Return a chunk: length, type, data and the CRC of type and data."""
    checksum = zlib.crc32(kind + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", checksum)


def encode_rgb_png(width: int, height: int, rgb: bytes) -> bytes:
    """Return a PNG of ``width`` x ``height`` pixels.

    ``rgb`` holds three bytes per pixel, red first. The top row comes first.
    """
    if width < 1 or height < 1:
        raise ValueError("width and height must be at least 1")
    row_length = width * _BYTES_PER_PIXEL
    if len(rgb) != row_length * height:
        raise ValueError("rgb must hold three bytes for every pixel")
    header = struct.pack(
        ">IIBBBBB", width, height, _BIT_DEPTH, _COLOR_TYPE_RGB, 0, 0, 0
    )
    # Every row starts with the filter type 0, which leaves the bytes as they are.
    rows = b"".join(
        b"\x00" + rgb[start : start + row_length]
        for start in range(0, len(rgb), row_length)
    )
    return (
        _SIGNATURE
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(rows, 9))
        + _chunk(b"IEND", b"")
    )
