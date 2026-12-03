"""The payload of an app or a notification."""

from collections.abc import Sequence
from typing import Literal

from awtrixng.models.base import RequestModel
from awtrixng.models.colors import ColorValue
from awtrixng.models.text import Scroll, ScrollMode, TextAlign, TextCase, TextFragment
from awtrixng.models.types import DurationValue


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
    right if it is positive.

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
    text_blink_ms: DurationValue | None = None
    text_fade_ms: DurationValue | None = None
    text_align: TextAlign | None = None
    text_offset_x: int | None = None
    text_in_front: bool | None = None
    scroll: ScrollMode | Scroll | None = None
