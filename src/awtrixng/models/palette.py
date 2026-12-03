"""Palettes in requests."""

from collections.abc import Sequence
from typing import Annotated, TypeAlias

from pydantic import PlainSerializer, PlainValidator

from awtrixng.models.base import RequestModel
from awtrixng.models.colors import (
    Color,
    ColorValue,
    Hsv,
    _color_to_wire,
    _parse_color_value,
)


class PaletteStop(RequestModel):
    """A color of a palette at a position of its own.

    ``pos`` is a whole number from 0 to 100, the place of the color along the
    palette in percent. The clock answers a number outside 0 to 100 with an
    error, so it is not checked here. It cut a fraction to a whole number
    without an error (a ``pos`` of 99.9 acted as 99), so a ``float`` is refused.
    The clock sorted the stops by position, and it took two stops at one
    position as a hard edge. It also took a single stop, which gave one color.

    A palette is either a list of colors or a list of these, and the two cannot
    be mixed in one list. A ``dict`` is not taken in place of a stop.

    A palette keeps the stop objects it was given. A list or tuple is copied
    into a new list, but the stops in it are shared with the caller, so a change
    to one of them shows in the palette. Assigning a value to a stop checks it,
    and the stops of a palette are checked again when the request is built.
    """

    color: ColorValue
    pos: int


def _parse_palette(value: object) -> str | list[Color | Hsv] | list[PaletteStop]:
    # A str is always a name, also one that looks like a color. A plain str is
    # returned for a subclass, which may write itself differently.
    if isinstance(value, str):
        return str.__str__(value)
    # The clock decides how many colors it takes.
    if isinstance(value, list | tuple):
        stops = [item for item in value if isinstance(item, PaletteStop)]
        if not stops:
            return [_parse_color_value(item) for item in value]
        if len(stops) != len(value):
            raise ValueError(
                "a list of colors and a list of PaletteStop cannot be mixed in "
                "one palette"
            )
        return list(stops)
    raise ValueError(
        "a palette must be a name, or a list or tuple of colors or of PaletteStop"
    )


def _palette_to_wire(
    value: object,
) -> str | list[str | list[str | int]] | list[dict[str, str | list[str | int] | int]]:
    # A list that was changed in place can hold any form of a color.
    palette = _parse_palette(value)
    if isinstance(palette, str):
        return palette
    colors = [item for item in palette if not isinstance(item, PaletteStop)]
    if len(colors) == len(palette):
        return [_color_to_wire(color) for color in colors]
    return [
        {"color": _color_to_wire(stop.color), "pos": stop.pos}
        for stop in palette
        if isinstance(stop, PaletteStop)
    ]


# A request field for a palette: the name of one, a list or tuple of colors, or
# a list or tuple of PaletteStop, which put each color at a position. Every str
# is a name, and each item of a list or tuple is one color, so (255, 0, 0) is
# three colors. It holds a str or a new list of Color and Hsv, or of PaletteStop.
# The static type lets the two kinds meet in one list, as a union of two lists
# would make mypy read a list of mixed colors as a list of object. A mixed list
# is refused when it is validated.
PaletteValue: TypeAlias = Annotated[
    str | Sequence[ColorValue | PaletteStop],
    PlainValidator(_parse_palette),
    PlainSerializer(_palette_to_wire),
]
