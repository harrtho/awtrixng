"""Value types shared by several models."""

from datetime import timedelta
from typing import Annotated, Final, TypeAlias

from pydantic import Field, PlainSerializer, PlainValidator

_MILLISECOND = timedelta(milliseconds=1)

# The clock reads some numbers of a payload as signed 32-bit integers, and a
# larger one wraps around: 4294967296 reads as 0.
_INT32_MAX: Final = 2**31 - 1
_INT32_MIN: Final = -(2**31)

# A request field for a number that the clock reads as a signed 32-bit integer.
# On awtrix-linux, a value outside the range wrapped around: 4294967299 acted as
# 3.
_Int32: TypeAlias = Annotated[int, Field(ge=_INT32_MIN, le=_INT32_MAX)]

# A request field for a pixel offset.
_Offset: TypeAlias = _Int32  # noqa: PYI047


def _parse_duration(value: object) -> int:
    if isinstance(value, timedelta):
        milliseconds, rest = divmod(value, _MILLISECOND)
        if rest:
            raise ValueError("a duration must be whole milliseconds")
        return milliseconds
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    raise ValueError("a duration must be int milliseconds or a timedelta")


# A request field for a duration. It accepts milliseconds or a timedelta and
# holds milliseconds. The clock checks the range.
DurationValue: TypeAlias = Annotated[
    int | timedelta,
    PlainValidator(_parse_duration),
    # A list that was changed in place can hold a timedelta.
    PlainSerializer(_parse_duration),
]

# A request field for the speed of an overlay or effect, as a factor of its usual
# speed. The clock silently takes a speed of 0 or below as 0.1, and by its
# documentation a speed above 10 as 10.
# Only request builders use it, which ruff does not see.
_SpeedFactor: TypeAlias = Annotated[float, Field(ge=0.1, le=10, allow_inf_nan=False)]  # noqa: PYI047

# A request field for how fast a palette moves, where 0 is still. On
# awtrix-linux, a negative speed left the palette still, as 0 does. The upstream
# documentation gives a range of 0 to 10 and does not say what happens above it.
# That was not observed on awtrix-linux either: the changes of 10, 20 and 100
# looked alike, but the sampling was too coarse to be sure. A speed above 10 is
# refused here because it is outside the documented range.
# Only request builders use it, which ruff does not see.
_PaletteSpeed: TypeAlias = Annotated[float, Field(ge=0, le=10, allow_inf_nan=False)]  # noqa: PYI047

# The largest span of a palette. The firmware keeps the span in 16 bits and
# silently takes a larger one as 65535 (upstream PayloadParser.cpp).
_PALETTE_SPAN_MAX: Final = 65535

# A request field for the pixels that a palette spans, where 0 stretches it over
# the text. On awtrix-linux, a negative number acted as 0. A span above
# _PALETTE_SPAN_MAX is refused here because the firmware clamps it.
# Only request builders use it, which ruff does not see.
_PaletteSpan: TypeAlias = Annotated[int, Field(ge=0, le=_PALETTE_SPAN_MAX)]  # noqa: PYI047
