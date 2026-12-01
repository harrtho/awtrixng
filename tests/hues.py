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
