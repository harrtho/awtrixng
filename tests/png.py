"""A strict decoder of the PNG files that the library writes.

It is independent of the encoder, so that tests can check what the encoder wrote.
It only reads 8 bit RGB pictures without interlacing and without filters.
"""

import struct
import zlib

Rgb = tuple[int, int, int]

_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def decode_rgb_png(data: bytes) -> tuple[int, int, list[list[Rgb]]]:
    """Return the width, the height and the rows of a PNG, top row first.

    ``ValueError`` is raised for anything that the encoder does not write.
    """
    if data[:8] != _SIGNATURE:
        raise ValueError("wrong signature")
    position = 8
    chunks: list[tuple[bytes, bytes]] = []
    while position < len(data):
        if position + 8 > len(data):
            raise ValueError("truncated chunk header")
        (length,) = struct.unpack(">I", data[position : position + 4])
        kind = data[position + 4 : position + 8]
        end = position + 8 + length
        if end + 4 > len(data):
            raise ValueError("truncated chunk")
        body = data[position + 8 : end]
        (checksum,) = struct.unpack(">I", data[end : end + 4])
        if checksum != zlib.crc32(kind + body) & 0xFFFFFFFF:
            raise ValueError(f"wrong CRC in {kind!r}")
        chunks.append((kind, body))
        position = end + 4
        if kind == b"IEND":
            break
    if position != len(data):
        raise ValueError("bytes after IEND")
    if not chunks or chunks[0][0] != b"IHDR":
        raise ValueError("IHDR must come first")
    if chunks[-1] != (b"IEND", b""):
        raise ValueError("IEND must come last and be empty")
    kinds = [kind for kind, _ in chunks[1:-1]]
    if not kinds or set(kinds) != {b"IDAT"}:
        raise ValueError("only IDAT chunks may lie between IHDR and IEND")
    header = chunks[0][1]
    if len(header) != 13:
        raise ValueError("IHDR must be 13 bytes long")
    width, height, depth, color_type, compression, filtering, interlace = struct.unpack(
        ">IIBBBBB", header
    )
    if (depth, color_type, compression, filtering, interlace) != (8, 2, 0, 0, 0):
        raise ValueError("not an 8 bit RGB picture without interlacing")
    if width < 1 or height < 1:
        raise ValueError("empty picture")
    raw = zlib.decompress(b"".join(body for kind, body in chunks if kind == b"IDAT"))
    row_size = 1 + 3 * width
    if len(raw) != height * row_size:
        raise ValueError("wrong length of the picture data")
    rows: list[list[Rgb]] = []
    for y in range(height):
        row = raw[y * row_size : (y + 1) * row_size]
        if row[0] != 0:
            raise ValueError("every filter byte must be 0")
        rows.append([(row[i], row[i + 1], row[i + 2]) for i in range(1, row_size, 3)])
    return width, height, rows
