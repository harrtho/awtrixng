"""The picture on the display."""

from typing import Annotated, Final, Self

from pydantic import Field, StrictInt, model_validator

from awtrixng._png import encode_rgb_png
from awtrixng.models.base import ResponseModel
from awtrixng.models.colors import Color

_MAX_COLOR: Final = 0xFFFFFF
_MAX_SCALE: Final = 64

# StrictInt, because answers are not read strictly: a str, a float or a bool
# must not pass as a size or a color.
_Size = Annotated[StrictInt, Field(ge=1)]


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


class Screen(ResponseModel):
    """The picture that the display shows, as the clock reports it.

    ``pixels`` holds one packed ``0xRRGGBB`` number for each pixel. The top row
    comes first and each row runs from left to right, so the pixel in column
    ``x`` of row ``y`` is ``pixels[y * width + x]``. Black is 0. ``pixel()``,
    ``rows()`` and ``to_png()`` turn the numbers into colors, a grid and an
    image file.

    All three fields are required, and the count must be ``width * height``,
    or reading the answer fails. ``pixels`` is a plain list that can be changed
    in place; the methods check it again and raise ``ValueError`` if it no
    longer fits.
    """

    width: _Size
    height: _Size
    pixels: list[StrictInt]

    @model_validator(mode="after")
    def _check_answer(self) -> Self:
        self._check_pixels()
        return self

    def _check_pixels(self) -> None:
        if len(self.pixels) != self.width * self.height:
            raise ValueError("pixels must hold one color for each pixel")
        if not all(
            _is_int(value) and 0 <= value <= _MAX_COLOR for value in self.pixels
        ):
            raise ValueError("a pixel must be a color from 0 to 0xFFFFFF")

    def pixel(self, x: int, y: int) -> Color:
        """Return the color of the pixel in column ``x`` of row ``y``.

        Both count from 0 at the top left. ``ValueError`` is raised for a value
        that is not an int, or that lies outside the picture; a negative one does
        not count from the end. The whole list is checked on every call, so a
        loop over many pixels is faster with ``rows()``.
        """
        self._check_pixels()
        if not _is_int(x) or not _is_int(y):
            raise ValueError("x and y must be ints")
        if not 0 <= x < self.width or not 0 <= y < self.height:
            raise ValueError(
                f"x must be from 0 to {self.width - 1} "
                f"and y from 0 to {self.height - 1}"
            )
        return Color.from_int(self.pixels[y * self.width + x])

    def rows(self) -> list[list[Color]]:
        """Return the picture as rows of colors, the top row first.

        Every row runs from left to right. Each call returns new lists.
        """
        self._check_pixels()
        return [
            [Color.from_int(value) for value in self.pixels[start : start + self.width]]
            for start in range(0, len(self.pixels), self.width)
        ]

    def to_png(self, scale: int = 1) -> bytes:
        """Return the picture as the bytes of a PNG file.

        Every pixel becomes a square of ``scale`` by ``scale`` pixels, so that
        a picture of a few pixels can be seen. ``scale`` is an int from 1 to 64;
        ``ValueError`` is raised for any other value.

        The image is built in memory: at the largest scale every pixel of the
        picture takes about 12 kB, and the size of the picture is not limited
        here, so a clock that reports a huge display can use a lot of memory.
        """
        if not _is_int(scale) or not 1 <= scale <= _MAX_SCALE:
            raise ValueError(f"scale must be an int from 1 to {_MAX_SCALE}")
        self._check_pixels()
        lines: list[bytes] = []
        for start in range(0, len(self.pixels), self.width):
            line = b"".join(
                value.to_bytes(3, "big") * scale
                for value in self.pixels[start : start + self.width]
            )
            lines.extend([line] * scale)
        return encode_rgb_png(self.width * scale, self.height * scale, b"".join(lines))
