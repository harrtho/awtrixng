"""HSV hues at the ends of the accepted range, and the forms that hold one."""

from collections.abc import Callable
from typing import Final

import pytest

from awtrixng import ColorValue, Hsv

LOWEST_HUE: Final = -2147483648
HIGHEST_HUE: Final = 2147483647
# The last hues that are accepted, and the first ones that are not.
BOUNDS: Final = (LOWEST_HUE, HIGHEST_HUE)
BEYOND_BOUNDS: Final = (LOWEST_HUE - 1, HIGHEST_HUE + 1)
# Accepted hues that are no angle from 0 to 359: the ends of the range and their
# neighbors, two small ones, and two next to 2**24, beyond which a 32-bit float
# does not hold every whole number.
HUES_IN_RANGE: Final = (
    LOWEST_HUE,
    LOWEST_HUE + 1,
    -(2**24) - 1,
    -30,
    720,
    2**24 + 1,
    HIGHEST_HUE - 1,
    HIGHEST_HUE,
)
# A hue beyond the range, and the one whose color awtrix-linux shows for it.
HUES_TAKEN_FOR_OTHERS: Final = (
    (LOWEST_HUE - 1, HIGHEST_HUE),
    (HIGHEST_HUE + 1, LOWEST_HUE),
)
# The message of the error for a hue that is refused.
HUE_ERROR: Final = "h must be an int from -2147483648 to 2147483647"

# Makes an HSV color of one form with a hue, and full saturation and value.
HsvForm = Callable[[int], ColorValue]


def _object(hue: int) -> ColorValue:
    return Hsv(hue, 100, 100)


def _list(hue: int) -> ColorValue:
    return ["HSV", hue, 100, 100]


# Every form of an HSV color that a request takes.
HSV_FORMS: Final = (pytest.param(_object, id="Hsv"), pytest.param(_list, id="list"))
