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


class DrawLine(DrawCommand):
    """A line from ``x1``, ``y1`` to ``x2``, ``y2``, both ends included.

    On awtrix-linux, a line drawn from either end looked the same, and a line
    that started and ended on one point was a single pixel. A line from far
    outside the display to the other side showed the part that crosses it. Ends
    of a very large number made the clock busy for seconds, as did the other
    large sizes below: nothing is done about that here, as nothing is drawn
    wrong.
    """

    _NAME: ClassVar[str] = "line"

    x1: _Int32
    y1: _Int32
    x2: _Int32
    y2: _Int32
    color: ColorValue | None = None

    def _wire(self) -> list[Any]:
        return [
            self._NAME,
            self.x1,
            self.y1,
            self.x2,
            self.y2,
            *_color_part(self.color),
        ]


class _Box(DrawCommand):
    """A command for a rectangle at ``x``, ``y`` that is ``w`` by ``h`` pixels."""

    x: _Int32
    y: _Int32
    w: _Int32
    h: _Int32
    color: ColorValue | None = None

    def _wire(self) -> list[Any]:
        return [
            self._NAME,
            self.x,
            self.y,
            self.w,
            self.h,
            *_color_part(self.color),
        ]


class DrawRect(_Box):
    """The outline of a rectangle, one pixel wide.

    ``x`` and ``y`` are its upper left corner, and it spans ``w`` columns and
    ``h`` rows. A size that is not positive draws nothing, which is not
    refused here: awtrix-linux gave no error for it, but it is not drawn
    wrong either. Of a very large rectangle only the part inside the drawn area
    shows, and the largest sizes kept the clock busy beyond the 6 to 10 seconds
    that were waited, as they did with a filled one.
    """

    _NAME: ClassVar[str] = "rect"


class DrawRectFill(_Box):
    """A filled rectangle, with the same position and size as ``DrawRect``.

    A size that is not positive draws nothing. A very large one kept
    awtrix-linux busy for as long as it took to go over every pixel of it,
    which was 11 seconds for 100000 by 100000. For the largest numbers it did
    not end within the 6 to 10 seconds that were waited. No other request was
    answered meanwhile. This is not checked here, as nothing is drawn wrong,
    but a size beyond the area only costs time.
    """

    _NAME: ClassVar[str] = "rectFill"


class _Round(DrawCommand):
    """A command for a circle round ``cx``, ``cy`` with the radius ``r``."""

    cx: _Int32
    cy: _Int32
    r: _Int32
    color: ColorValue | None = None

    def _wire(self) -> list[Any]:
        return [self._NAME, self.cx, self.cy, self.r, *_color_part(self.color)]


class DrawCircle(_Round):
    """The outline of a circle, one pixel wide.

    ``cx`` and ``cy`` are the pixel in the middle and ``r`` is the radius in
    pixels. A radius of 0 draws the middle pixel alone, and a negative one draws
    nothing. Neither is refused here, as they are not drawn wrong, and a radius
    of 1 gave an outline of four pixels on awtrix-linux.
    """

    _NAME: ClassVar[str] = "circle"


class DrawCircleFill(_Round):
    """A filled circle, with the same position and radius as ``DrawCircle``.

    A very large radius kept awtrix-linux busy for a long time (4 seconds for
    30000, and no answer within 6 seconds for 100000), as with a large
    ``DrawRectFill``. Nothing is checked here.
    """

    _NAME: ClassVar[str] = "circleFill"


class DrawText(DrawCommand):
    """A text with its upper left corner at ``x``, ``y``.

    It uses the ``font`` of the payload, and the text may hold any character,
    sent as UTF-8. A text that reaches beyond the edge is cut off, and it does
    not scroll or wrap: awtrix-linux drew a newline as a character of its own
    and not as the start of a line.

    On awtrix-linux, ``text_case`` and the setting of the clock for upper case
    did not change this text, which is drawn as it is given. Taken from the
    upstream documentation and not observed on awtrix-linux: ``text_blink_ms``,
    ``text_fade_ms``, ``text_align`` and a palette do not apply to it either. A
    ``text_color`` of ``"palette"`` drew a command that has no color in white.
    With the setting ``enlargeApps`` on, a ``y`` of 1 put a capital on the same
    rows as the ``text`` of the payload. Without it, the text of the payload
    was centered, so the rows differ.
    """

    _NAME: ClassVar[str] = "text"

    x: _Int32
    y: _Int32
    text: str
    color: ColorValue | None = None

    def _wire(self) -> list[Any]:
        return [self._NAME, self.x, self.y, self.text, *_color_part(self.color)]
