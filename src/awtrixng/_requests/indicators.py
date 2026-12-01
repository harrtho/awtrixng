"""Requests about the indicators of the clock."""

from typing import Annotated, Final, TypeAlias

from pydantic import AfterValidator

from awtrixng._requests.base import Operation, parse_ok
from awtrixng.models.base import _NULLABLE, UNSET, RequestModel, Unset, _wire_dump
from awtrixng.models.colors import ColorValue
from awtrixng.models.types import DurationValue

# The numbers of the indicators, counted from the top.
_INDICATORS: Final = range(1, 4)
# The clock stores a longer or a negative time as 0.
_LONGEST_TIME_MS: Final = 65535


def _check_time(milliseconds: int) -> int:
    if not 0 <= milliseconds <= _LONGEST_TIME_MS:
        raise ValueError(f"a time must be from 0 to {_LONGEST_TIME_MS} ms")
    return milliseconds


# The time of one blink or fade. The check gets the converted milliseconds.
_Time: TypeAlias = Annotated[DurationValue, AfterValidator(_check_time)]


class _IndicatorUpdate(RequestModel):
    color: Annotated[ColorValue | None, _NULLABLE] = None
    blink_ms: _Time | None = None
    fade_ms: _Time | None = None


def _path(indicator: int) -> str:
    """Return the path of an indicator, or raise ``ValueError``."""
    # bool is a subclass of int, but True is not meant as a number here.
    if (
        isinstance(indicator, bool)
        or not isinstance(indicator, int)
        or indicator not in _INDICATORS
    ):
        raise ValueError("an indicator must be the int 1, 2 or 3")
    # A subclass of int, such as an IntEnum, can be written as something else.
    return f"/api/v1/indicators/{int(indicator)}"


def set_indicator(
    indicator: int,
    *,
    color: ColorValue | Unset | None = UNSET,
    blink_ms: DurationValue | Unset = UNSET,
    fade_ms: DurationValue | Unset = UNSET,
) -> Operation[None]:
    """Change the color, the blinking and the fading of an indicator.

    Only the arguments that are not ``UNSET`` are sent, and there must be one.
    """
    path = _path(indicator)
    arguments = {"color": color, "blink_ms": blink_ms, "fade_ms": fade_ms}
    given = {name: value for name, value in arguments.items() if value is not UNSET}
    if not given:
        raise ValueError("give at least one of color, blink_ms and fade_ms")
    update = _IndicatorUpdate.model_validate(given)
    return Operation(
        method="PUT", path=path, json_body=_wire_dump(update), parse=parse_ok
    )


def clear_indicator(indicator: int) -> Operation[None]:
    """Return an indicator to its blank state: dark, black and without effects."""
    return Operation(method="DELETE", path=_path(indicator), parse=parse_ok)
