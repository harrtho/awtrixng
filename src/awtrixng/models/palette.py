"""Palettes in requests."""

from collections.abc import Sequence
from typing import Annotated, TypeAlias

from pydantic import PlainSerializer, PlainValidator

from awtrixng.models.colors import (
    Color,
    ColorValue,
    Hsv,
    _color_to_wire,
    _parse_color_value,
)


def _parse_palette(value: object) -> str | list[Color | Hsv]:
    # A str is always a name, also one that looks like a color. A plain str is
    # returned for a subclass, which may write itself differently.
    if isinstance(value, str):
        return str.__str__(value)
    # The clock decides how many colors it takes.
    if isinstance(value, list | tuple):
        return [_parse_color_value(item) for item in value]
    raise ValueError("a palette must be a name or a list or tuple of colors")


def _palette_to_wire(value: object) -> str | list[str | list[str | int]]:
    # A list that was changed in place can hold any form of a color.
    palette = _parse_palette(value)
    if isinstance(palette, str):
        return palette
    return [_color_to_wire(color) for color in palette]


# A request field for a palette: the name of one, or the colors as a list or
# tuple. Every str is a name, and each item of a list or tuple is one color, so
# (255, 0, 0) is three colors. It holds a str or a new list of Color and Hsv.
PaletteValue: TypeAlias = Annotated[
    str | Sequence[ColorValue],
    PlainValidator(_parse_palette),
    PlainSerializer(_palette_to_wire),
]
