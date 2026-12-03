"""Small GIF and JPEG images for the tests, built without a library."""

import struct

Rgb = tuple[int, int, int]

_CLEAR = 4
_END = 5


def gif_bytes(width: int, height: int, color: Rgb = (255, 0, 0)) -> bytes:
    """Return a valid GIF89a of one color, with a black second palette entry.

    The pixels are compressed as plain literals, with a clear code after every
    second one, so that the code size never grows beyond 3 bits. The result is
    larger than a real encoder writes, and it is readable by any decoder.
    """
    out = bytearray(b"GIF89a")
    # A palette of two colors follows the screen, and no color is transparent.
    out += struct.pack("<HHBBB", width, height, 0x80, 0, 0)
    out += bytes((0, 0, 0)) + bytes(color)
    out += b"," + struct.pack("<HHHHB", 0, 0, width, height, 0)
    out.append(2)  # the smallest code size
    codes: list[int] = []
    for start in range(0, width * height, 2):
        codes.append(_CLEAR)
        codes.extend([1] * min(2, width * height - start))
    codes.append(_END)
    packed = bytearray()
    buffer = 0
    bits = 0
    for code in codes:
        buffer |= code << bits
        bits += 3
        while bits >= 8:
            packed.append(buffer & 0xFF)
            buffer >>= 8
            bits -= 8
    if bits:
        packed.append(buffer & 0xFF)
    for start in range(0, len(packed), 255):
        block = packed[start : start + 255]
        out.append(len(block))
        out += block
    out += b"\x00;"
    return bytes(out)


def jpeg_stub() -> bytes:
    """Return the start and end markers of a JPEG with a JFIF header.

    This is no picture: no decoder reads it. It only has the bytes by which a
    JPEG is recognized.
    """
    start_of_image = b"\xff\xd8"
    jfif = (
        b"\xff\xe0"
        + struct.pack(">H", 16)
        + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    )
    end_of_image = b"\xff\xd9"
    return start_of_image + jfif + end_of_image
