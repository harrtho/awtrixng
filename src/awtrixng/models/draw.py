"""Drawing commands in requests."""

import base64
from collections.abc import Iterable, Iterator, Sequence
from typing import Annotated, Any, ClassVar, Self, TypeAlias, final

from pydantic import (
    ConfigDict,
    Field,
    PlainSerializer,
    PlainValidator,
    model_validator,
)

from awtrixng.models.base import _NULLABLE, RequestModel
from awtrixng.models.colors import (
    Color,
    ColorValue,
    Hsv,
    _color_to_wire,
    _is_whole_number,
    _parse_color_value,
)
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

    The area depends on the clock and on its settings. On awtrix-linux with the
    setting ``enlargeApps`` on, which it had by default, a drawing was made on
    a grid of 26 by 8, and each step of a position was a block of 2 by 2 pixels
    of the display of 52 by 16. With it off, a step was one pixel. What lay
    beyond the grid was cut off at its edge. A TC002 that was read had the
    setting on, and the upstream documentation gives the same grid for it; that
    was not observed on the clock itself. The grid of another size is not known
    here. A drawing is not tied to a clock, so none of this is checked.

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


def _parse_bitmap_data(value: object) -> bytes | tuple[Color | Hsv, ...]:
    # A subclass of bytes may write itself differently, so its buffer is copied.
    if isinstance(value, bytes):
        return bytes(memoryview(value))
    if isinstance(value, list | tuple):
        return tuple(_parse_color_value(item) for item in value)
    raise ValueError("the data of a bitmap must be bytes, or a list or tuple of colors")


# The size of a bitmap, which must be at least 1, as it is the number of pixels
# that the data has to fill.
_BitmapSize = Annotated[int, Field(ge=1, le=_INT32_MAX)]

# The data of a bitmap. It is bytes of three values for each pixel, which are red,
# green and blue, or a list or tuple of colors. The static type is wide, so that a
# list of any color form is accepted by the type checker. A str is refused when
# it is validated, as it could stand for a color or for base64.
_BitmapData = Annotated[
    bytes | Sequence[ColorValue],
    PlainValidator(_parse_bitmap_data),
]


class DrawBitmap(DrawCommand):
    """An image of ``w`` by ``h`` pixels with its upper left corner at ``x``, ``y``.

    ``data`` is either ``bytes`` with the red, green and blue value of each
    pixel, row by row from the upper left, or a list or tuple of colors of any form
    that ``ColorValue`` takes, in the same order. The bytes are sent as base64,
    which is much shorter than a list of colors. A ``str``, a ``bytearray`` and
    a ``memoryview`` are refused, as is a color that cannot be read. There is
    no color to give, as the pixels bring their own.

    The data must be ``w * h * 3`` bytes, or ``w * h`` colors, and ``w`` and
    ``h`` must be at least 1. On awtrix-linux, data that was too short left
    the pixels that it did not reach unlit and data that was too long was
    dropped at the end, both without an error. A size that was not positive
    drew nothing. These are all refused here, as they are silent. A pixel of
    black did not light the pixel. A bitmap that is partly or wholly beyond the
    area was cut off, and one that was wider than the display was drawn as far
    as the display goes.

    Not observed on awtrix-linux, and taken from the upstream release notes: a
    large bitmap could restart a clock when its memory was short. How large a
    request a clock takes is not checked here.
    """

    _NAME: ClassVar[str] = "bitmap"

    x: _Int32
    y: _Int32
    w: _BitmapSize
    h: _BitmapSize
    data: _BitmapData

    @model_validator(mode="after")
    def _check_the_length(self) -> Self:
        pixels = self.w * self.h
        if isinstance(self.data, bytes):
            if len(self.data) != pixels * 3:
                raise ValueError(
                    f"a bitmap of {self.w} by {self.h} needs {pixels * 3} bytes of "
                    f"data, not {len(self.data)}"
                )
        elif len(self.data) != pixels:
            raise ValueError(
                f"a bitmap of {self.w} by {self.h} needs {pixels} colors, "
                f"not {len(self.data)}"
            )
        return self

    def _wire(self) -> list[Any]:
        data: str | list[Any]
        if isinstance(self.data, bytes):
            data = base64.b64encode(self.data).decode("ascii")
        else:
            data = [_color_to_wire(color) for color in self.data]
        return [self._NAME, self.x, self.y, self.w, self.h, data]


def _color_argument(color: ColorValue | None) -> dict[str, ColorValue]:
    # A command is given no color at all to leave it out, as None is refused.
    return {} if color is None else {"color": color}


@final
class Drawing:
    """A list of drawing commands that is built one call after the other.

    Each method of the builder returns a new ``Drawing`` with one command more,
    and the one it was called on stays as it was, so a part can be shared and
    extended in different ways::

        frame = Drawing().rect_fill(0, 0, 8, 8, "#102030").text(1, 1, "Hi")

    The commands are drawn in the order that they were added, and a later one
    covers an earlier one. The methods take their values by position, in the
    order of the fields of the command, and the color of a command is the last
    one. A color of ``None`` leaves it out, so that the text color is used.
    A command that was made by hand is added with ``add()``, and ``Drawing`` can
    be given a list of commands.

    A call checks only the command that it adds, so a long chain is not checked
    again at each call. Each call copies the commands, though, so building a very
    long drawing call by call takes quadratic time (30000 calls of ``pixel()``
    took about 2 seconds). Give such a drawing as a list of commands to
    ``Drawing(...)`` instead. ``len()`` and iteration give the commands, and
    ``commands`` is the tuple of them. Two drawings are equal if their commands
    are, and a drawing is not equal to a list or tuple of commands. A drawing can
    be used in a set or as a key. The request that a drawing is sent in must
    stay within the size that the clock takes, which is not checked here.

    The positions are those of ``DrawCommand``. A drawing is not tied to a clock,
    so it does not know the size of the area that it is drawn on.
    """

    __slots__ = ("_commands",)

    _commands: tuple[DrawCommand, ...]

    def __init__(self, commands: Iterable[DrawCommand] = ()) -> None:
        items = tuple(commands)
        for item in items:
            if not isinstance(item, DrawCommand):
                raise TypeError(f"a drawing holds commands, not {type(item).__name__}")
        self._commands = items

    @property
    def commands(self) -> tuple[DrawCommand, ...]:
        """The commands, in the order that they are drawn."""
        return self._commands

    def add(self, command: DrawCommand) -> "Drawing":
        """Return a drawing with ``command`` after the commands of this one."""
        if not isinstance(command, DrawCommand):
            raise TypeError(f"a drawing holds commands, not {type(command).__name__}")
        drawing = object.__new__(Drawing)
        drawing._commands = (*self._commands, command)
        return drawing

    def pixel(self, x: int, y: int, color: ColorValue | None = None) -> "Drawing":
        """Add a ``DrawPixel``."""
        return self.add(DrawPixel(x=x, y=y, **_color_argument(color)))

    def pixels(
        self, color: ColorValue | None, points: Sequence[Sequence[int]]
    ) -> "Drawing":
        """Add a ``DrawPixels``, whose color is given first and may be ``None``."""
        return self.add(DrawPixels(color=color, points=points))

    def line(
        self, x1: int, y1: int, x2: int, y2: int, color: ColorValue | None = None
    ) -> "Drawing":
        """Add a ``DrawLine``."""
        return self.add(DrawLine(x1=x1, y1=y1, x2=x2, y2=y2, **_color_argument(color)))

    def rect(
        self, x: int, y: int, w: int, h: int, color: ColorValue | None = None
    ) -> "Drawing":
        """Add a ``DrawRect``."""
        return self.add(DrawRect(x=x, y=y, w=w, h=h, **_color_argument(color)))

    def rect_fill(
        self, x: int, y: int, w: int, h: int, color: ColorValue | None = None
    ) -> "Drawing":
        """Add a ``DrawRectFill``."""
        return self.add(DrawRectFill(x=x, y=y, w=w, h=h, **_color_argument(color)))

    def circle(
        self, cx: int, cy: int, r: int, color: ColorValue | None = None
    ) -> "Drawing":
        """Add a ``DrawCircle``."""
        return self.add(DrawCircle(cx=cx, cy=cy, r=r, **_color_argument(color)))

    def circle_fill(
        self, cx: int, cy: int, r: int, color: ColorValue | None = None
    ) -> "Drawing":
        """Add a ``DrawCircleFill``."""
        return self.add(DrawCircleFill(cx=cx, cy=cy, r=r, **_color_argument(color)))

    def text(
        self, x: int, y: int, text: str, color: ColorValue | None = None
    ) -> "Drawing":
        """Add a ``DrawText``."""
        return self.add(DrawText(x=x, y=y, text=text, **_color_argument(color)))

    def bitmap(
        self, x: int, y: int, w: int, h: int, data: bytes | Sequence[ColorValue]
    ) -> "Drawing":
        """Add a ``DrawBitmap``."""
        return self.add(DrawBitmap(x=x, y=y, w=w, h=h, data=data))

    def __iter__(self) -> Iterator[DrawCommand]:
        return iter(self._commands)

    def __len__(self) -> int:
        return len(self._commands)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Drawing):
            return self._commands == other._commands
        return NotImplemented

    def __hash__(self) -> int:
        return hash(self._commands)

    def __repr__(self) -> str:
        return f"Drawing({list(self._commands)!r})"


def _parse_draw(value: object) -> tuple[DrawCommand, ...]:
    if isinstance(value, Drawing):
        return value.commands
    if isinstance(value, list | tuple) and all(
        isinstance(item, DrawCommand) for item in value
    ):
        return tuple(value)
    raise ValueError(
        "a drawing must be a Drawing, or a list or tuple of drawing commands"
    )


def _draw_to_wire(value: object) -> list[list[Any]]:
    # A list that was changed in place can hold anything.
    return [command._wire() for command in _parse_draw(value)]


# A request field for a drawing. It accepts a Drawing, or a list or tuple of
# drawing commands, and holds a tuple of commands, so a list is copied and the
# commands, which are immutable, are shared with the caller. An empty drawing is
# valid. A dict, a str and a list that holds anything else are refused. Wherever
# the field sits, the commands are checked again when the request is built.
DrawValue: TypeAlias = Annotated[
    Drawing | Sequence[DrawCommand],
    PlainValidator(_parse_draw),
    PlainSerializer(_draw_to_wire),
]
