"""Layouts in the payload of an app or a notification."""

from collections.abc import Sequence
from typing import Annotated, Literal, Self, TypeAlias

from pydantic import Field, model_serializer, model_validator

from awtrixng.models.base import RequestModel

# The largest number that awtrix-linux took in a chart, as a value and as a
# limit of the range. A larger one, a fraction, a ``str`` and a ``bool`` were
# answered with 422.
_CHART_LIMIT = 10**9
# The most values of a chart.
_CHART_MAX_VALUES = 128
# The largest number of a position or a size in a box. The clock decides what
# lies outside of its display.
_BOX_LIMIT = 32767

_ChartNumber: TypeAlias = Annotated[int, Field(ge=-_CHART_LIMIT, le=_CHART_LIMIT)]
_Position: TypeAlias = Annotated[int, Field(ge=0, le=_BOX_LIMIT)]
_Size: TypeAlias = Annotated[int, Field(ge=1, le=_BOX_LIMIT)]


class LayoutBox(RequestModel):
    """The rectangle of a region, in pixels of the display.

    ``x`` and ``y`` are the distance of the upper left corner from the upper
    left corner of the display, which is (0, 0), and ``width`` and ``height``
    are the size. On the wire a box is a list of these four numbers.

    Only the form is checked here: ``x`` and ``y`` are whole numbers from 0 to
    32767 and ``width`` and ``height`` from 1 to 32767, as awtrix-linux answered
    other numbers with 422. Whether the box lies inside the display is left to
    the clock, which answers a box that does not with 422. The display of a
    TC001 or TC002 is 52 pixels wide and 16 high. A layout is not drawn on the
    grid of 26 by 8 that the commands of a drawing use, so its boxes count real
    pixels.
    """

    x: _Position
    y: _Position
    width: _Size
    height: _Size

    @model_serializer
    def _wire(self) -> list[int]:
        return [self.x, self.y, self.width, self.height]


class LayoutChart(RequestModel):
    """The values of a chart in a region, and how they are drawn.

    ``values`` holds 1 to 128 whole numbers from -1000000000 to 1000000000.
    ``type`` is ``"line"``, which the clock uses if it is left out, or
    ``"bar"``. ``min`` and ``max`` fix the range that the values are drawn in:
    both are given or neither, and ``min`` is below ``max``. Without them the
    range follows the values.
    """

    values: Annotated[
        Sequence[_ChartNumber],
        Field(min_length=1, max_length=_CHART_MAX_VALUES),
    ]
    type: Literal["line", "bar"] | None = None
    min: _ChartNumber | None = None
    max: _ChartNumber | None = None

    @model_validator(mode="after")
    def _check_range(self) -> Self:
        if (self.min is None) != (self.max is None):
            raise ValueError("min and max must be given together or not at all")
        if self.min is not None and self.max is not None and self.min >= self.max:
            raise ValueError("min must be below max")
        return self
