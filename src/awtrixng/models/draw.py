"""Drawing commands in requests."""

from collections.abc import Sequence
from typing import Annotated, Any, ClassVar

from pydantic import ConfigDict, PlainValidator

from awtrixng.models.base import _NULLABLE, RequestModel
from awtrixng.models.colors import ColorValue, _color_to_wire, _is_whole_number
from awtrixng.models.types import _INT32_MAX, _INT32_MIN, _Int32


class DrawCommand(RequestModel):
    """The base of the commands that draw one shape.

    A command is one entry of a drawing. On the wire it is a list that holds
    the name of the command and then its values, which ``_wire`` builds. The
    commands are immutable, so one object can be shared by several drawings,
    and each one can be used as a key. Their fields are given by name, and the
    methods of ``Drawing`` take them by position.

    Positions are whole numbers of pixels from the upper left corner of the area
    that is drawn on, which is the display. The ends of an area are not looked
    at here: awtrix-linux cut off what lies outside of it, and nothing wraps
    around. The clock reads a number of 32 bits, though, and a larger one
    wrapped around on awtrix-linux: 4294967299 acted as 3. So every position,
    size and radius is refused outside -2147483648 to 2147483647. A ``float``
    and a ``bool`` are refused as well, as the clock cut a fraction to a whole
    number.

    A color is anything that ``ColorValue`` takes. A command that is given
    none is drawn in the text color of the payload, which is the color of the
    clock if the payload has none. A palette is not used for it, and the clock
    refused the word ``"palette"`` as the color of a command.

    A very large filled shape or a long line can keep a clock busy and
    unresponsive, as it did on awtrix-linux. Drawings were not tried on
    hardware, where a watchdog reset is possible.
    """

    model_config = ConfigDict(frozen=True)

    # The name of the command on the wire.
    _NAME: ClassVar[str]

    def _wire(self) -> list[Any]:
        """Return the command as the list that is sent."""
        raise NotImplementedError


def _color_part(color: object) -> list[Any]:
    # A command that has no color is drawn in the text color.
    return [] if color is None else [_color_to_wire(color)]


class DrawPixel(DrawCommand):
    """One pixel at ``x`` and ``y``."""

    _NAME: ClassVar[str] = "pixel"

    x: _Int32
    y: _Int32
    color: ColorValue | None = None

    def _wire(self) -> list[Any]:
        return [self._NAME, self.x, self.y, *_color_part(self.color)]


def _is_point(point: object) -> bool:
    return (
        isinstance(point, list | tuple)
        and len(point) == 2
        and all(
            _is_whole_number(number) and _INT32_MIN <= number <= _INT32_MAX
            for number in point
        )
    )


def _parse_points(value: object) -> tuple[tuple[int, int], ...]:
    if isinstance(value, list | tuple) and value and all(map(_is_point, value)):
        return tuple((point[0], point[1]) for point in value)
    raise ValueError(
        "points must be a list or tuple of at least one (x, y) pair, with whole "
        f"numbers from {_INT32_MIN} to {_INT32_MAX}"
    )


# The points of a pixels command. A list or tuple of pairs is held as a tuple of
# tuples, so that the command can be hashed. The static type is wide, so that a
# list of lists is accepted by the type checker, which the validator accepts as
# well.
_Points = Annotated[
    Sequence[Sequence[int]],
    PlainValidator(_parse_points),
]


class DrawPixels(DrawCommand):
    """Several pixels of one color, each given as an ``(x, y)`` pair.

    Many points take far less space this way than one ``DrawPixel`` each. At
    least one point is needed: awtrix-linux refused a command without one. The
    ``color`` has no default here. ``None`` is sent as ``null``, which acted as
    leaving the color out, so the text color was used.
    """

    _NAME: ClassVar[str] = "pixels"

    color: Annotated[ColorValue | None, _NULLABLE]
    points: _Points

    def _wire(self) -> list[Any]:
        wire_color = None if self.color is None else _color_to_wire(self.color)
        return [
            self._NAME,
            wire_color,
            *(number for point in self.points for number in point),
        ]
