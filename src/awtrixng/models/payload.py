"""The payload of an app or a notification."""

from collections.abc import Sequence
from typing import Annotated, Literal, TypeAlias

from pydantic import AfterValidator

from awtrixng.models.base import RequestModel
from awtrixng.models.colors import ColorValue
from awtrixng.models.icons import IconMode, PlacedIcon
from awtrixng.models.text import Scroll, ScrollMode, TextAlign, TextCase, TextFragment
from awtrixng.models.types import _INT32_MAX, DurationValue, _Offset


def _check_period(milliseconds: int) -> int:
    if not 0 <= milliseconds <= _INT32_MAX:
        raise ValueError(f"a period must be from 0 to {_INT32_MAX} ms")
    return milliseconds


# The period of blinking or fading. On awtrix-linux, a negative period turned
# the effect off, and one above 2147483647 wrapped around: 4294967896 acted as
# 600.
_Period: TypeAlias = Annotated[DurationValue, AfterValidator(_check_period)]


class Payload(RequestModel):
    """The content of a pushed app or of a notification.

    This is the base of the notification and of the pushed app, and it is not
    sent on its own. A field that was left alone is not sent, and the clock
    falls back to its own settings.

    Text:

    ``text`` is a plain string, or a list of ``TextFragment`` that have a color
    each. The clock draws an emoji, and any other character that it has no
    letter for, as a question mark. ``font`` is not checked here: the names that
    a clock knows are in its capabilities.

    The color of a plain text comes from the first of these that applies: the
    colors of a palette (``text_color`` set to ``"palette"`` and a palette in the
    payload, which switches blinking and fading off), the fade, the blinking,
    ``text_color``, and last the text color of the clock. So a fade beats
    blinking. With fragments, each one has its color, white if it has none, and
    ``text_color`` has no effect unless it is ``"palette"``. The palette itself
    arrives with a later field.

    ``text_offset_x`` moves the text sideways after it has been placed, to the
    right if it is positive. The periods are from 0 to 2147483647 ms and the
    offset from -2147483648 to 2147483647, as awtrix-linux wraps other values
    around or turns the effect off.

    Scrolling:

    ``scroll`` is a mode word, which equals ``Scroll(mode=...)``, or a
    ``Scroll`` for more settings. The clock supplies whatever is left out from
    its own scroll setting.

    ``model_copy()`` without ``update`` is shallow, so the copy shares the list
    of fragments; ``model_copy(deep=True)`` copies it.
    """

    text: str | Sequence[TextFragment] | None = None
    text_case: TextCase | None = None
    font: str | None = None
    text_color: ColorValue | Literal["palette"] | None = None
    text_blink_ms: _Period | None = None
    text_fade_ms: _Period | None = None
    text_align: TextAlign | None = None
    text_offset_x: _Offset | None = None
    text_in_front: bool | None = None
    scroll: ScrollMode | Scroll | None = None
    icon: str | None = None
    icon_mode: IconMode | None = None
    icon_offset_x: _Offset | None = None
    icon_gap: int | None = None
    icons: Sequence[PlacedIcon] | None = None
