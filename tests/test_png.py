"""Tests for the PNG encoder, which are checked with a decoder of their own."""

import struct
import zlib
from collections.abc import Callable

import pytest

from awtrixng._png import encode_rgb_png
from tests.png import Rgb, decode_rgb_png


def _chunk(kind: bytes, data: bytes) -> bytes:
    checksum = zlib.crc32(kind + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", checksum)


def _tiny_png(header: bytes | None = None) -> bytes:
    """Return a 2x1 picture, red then blue, built by hand."""
    if header is None:
        header = struct.pack(">IIBBBBB", 2, 1, 8, 2, 0, 0, 0)
    rows = b"\x00" + bytes([255, 0, 0, 0, 0, 255])
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(rows))
        + _chunk(b"IEND", b"")
    )


def _pattern(width: int, height: int) -> list[list[Rgb]]:
    """Return a picture whose red, green and blue values lie in their own ranges.

    A mix-up of channels or rows changes the picture, and a pixel never has two
    equal channels.
    """
    return [
        [
            ((x * 5 + y) % 86, 86 + (x * 3 + y * 7) % 85, 171 + (x * 11 + y * 13) % 85)
            for x in range(width)
        ]
        for y in range(height)
    ]


def _flat(rows: list[list[Rgb]]) -> bytes:
    return bytes(channel for row in rows for pixel in row for channel in pixel)


def _scaled(rows: list[list[Rgb]], scale: int) -> list[list[Rgb]]:
    return [
        [pixel for pixel in row for _ in range(scale)]
        for row in rows
        for _ in range(scale)
    ]


class TestDecoder:
    def test_reads_a_picture_made_by_hand(self) -> None:
        assert decode_rgb_png(_tiny_png()) == (2, 1, [[(255, 0, 0), (0, 0, 255)]])

    @pytest.mark.parametrize(
        ("damage", "message"),
        [
            (lambda data: b"\x88" + data[1:], "signature"),
            (lambda data: data[:30] + b"\x00" + data[31:], "CRC"),
            (lambda data: data + b"\x00", "after IEND"),
            (lambda data: data[:-1], "truncated"),
            (lambda data: data[:-12], "IEND"),
        ],
        ids=["signature", "crc", "trailing", "truncated", "no-iend"],
    )
    def test_refuses_a_damaged_file(
        self, damage: Callable[[bytes], bytes], message: str
    ) -> None:
        with pytest.raises(ValueError, match=message):
            decode_rgb_png(damage(_tiny_png()))

    def test_refuses_a_short_header(self) -> None:
        header = struct.pack(">IIBBBB", 2, 1, 8, 2, 0, 0)
        with pytest.raises(ValueError, match="13 bytes"):
            decode_rgb_png(_tiny_png(header))

    @pytest.mark.parametrize(
        "header",
        [
            struct.pack(">IIBBBBB", 2, 1, 16, 2, 0, 0, 0),
            struct.pack(">IIBBBBB", 2, 1, 8, 6, 0, 0, 0),
            struct.pack(">IIBBBBB", 2, 1, 8, 2, 0, 0, 1),
        ],
        ids=["depth", "color-type", "interlace"],
    )
    def test_refuses_other_kinds_of_picture(self, header: bytes) -> None:
        with pytest.raises(ValueError, match="8 bit RGB"):
            decode_rgb_png(_tiny_png(header))

    def test_refuses_a_filter_byte(self) -> None:
        rows = b"\x01" + bytes([255, 0, 0, 0, 0, 255])
        data = (
            b"\x89PNG\r\n\x1a\n"
            + _chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 1, 8, 2, 0, 0, 0))
            + _chunk(b"IDAT", zlib.compress(rows))
            + _chunk(b"IEND", b"")
        )
        with pytest.raises(ValueError, match="filter"):
            decode_rgb_png(data)

    def test_refuses_a_wrong_data_length(self) -> None:
        header = struct.pack(">IIBBBBB", 3, 1, 8, 2, 0, 0, 0)
        with pytest.raises(ValueError, match="length"):
            decode_rgb_png(_tiny_png(header))


class TestEncoder:
    @pytest.mark.parametrize(("width", "height"), [(1, 1), (32, 8), (52, 16)])
    def test_round_trip(self, width: int, height: int) -> None:
        rows = _pattern(width, height)
        assert decode_rgb_png(encode_rgb_png(width, height, _flat(rows))) == (
            width,
            height,
            rows,
        )

    def test_pattern_keeps_its_channels_apart(self) -> None:
        rows = _pattern(52, 16)
        assert all(len(set(pixel)) == 3 for row in rows for pixel in row)
        assert len({pixel for row in rows for pixel in row}) > 100
        assert rows[0] != rows[1]

    def test_keeps_the_rows_apart_in_an_asymmetric_picture(self) -> None:
        # One red pixel at the top right and one blue pixel at the bottom left.
        rows = [[(0, 0, 0)] * 3 for _ in range(2)]
        rows[0][2] = (255, 0, 0)
        rows[1][0] = (0, 0, 255)
        width, height, decoded = decode_rgb_png(encode_rgb_png(3, 2, _flat(rows)))
        assert (width, height) == (3, 2)
        assert decoded[0][2] == (255, 0, 0)
        assert decoded[1][0] == (0, 0, 255)
        assert decoded == rows

    @pytest.mark.parametrize("scale", [1, 2, 3])
    def test_a_scaled_picture_is_what_the_caller_made(self, scale: int) -> None:
        rows = _scaled(_pattern(5, 3), scale)
        data = encode_rgb_png(5 * scale, 3 * scale, _flat(rows))
        assert decode_rgb_png(data) == (5 * scale, 3 * scale, rows)

    @pytest.mark.parametrize("pixel", [(0, 0, 0), (255, 255, 255)])
    def test_black_and_white(self, pixel: Rgb) -> None:
        rows = [[pixel] * 4 for _ in range(4)]
        assert decode_rgb_png(encode_rgb_png(4, 4, _flat(rows)))[2] == rows

    @pytest.mark.parametrize(
        ("width", "height", "length"),
        [(0, 1, 0), (1, 0, 0), (-1, 1, 3), (2, 2, 11), (2, 2, 13)],
    )
    def test_refuses_a_wrong_size(self, width: int, height: int, length: int) -> None:
        with pytest.raises(ValueError):
            encode_rgb_png(width, height, bytes(length))
