"""Requests about the indicators of the clock."""

from typing import Final

from awtrixng._requests.base import Operation, parse_ok

# The numbers of the indicators, counted from the top.
_INDICATORS: Final = range(1, 4)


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


def clear_indicator(indicator: int) -> Operation[None]:
    """Return an indicator to its blank state: dark, black and without effects."""
    return Operation(method="DELETE", path=_path(indicator), parse=parse_ok)
