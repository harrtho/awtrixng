"""Text and scrolling in the payload of an app or a notification."""

from typing import Annotated, Literal, TypeAlias

from pydantic import AfterValidator, Field

from awtrixng.models.base import RequestModel
from awtrixng.models.colors import ColorValue
from awtrixng.models.types import _INT32_MAX, DurationValue

TextCase: TypeAlias = Literal["inherit", "upper", "asTyped"]
TextAlign: TypeAlias = Literal["start", "center", "end"]
ScrollMode: TypeAlias = Literal["static", "wrap", "loop", "bounce"]
ScrollDirection: TypeAlias = Literal["left", "right"]
ScrollEntry: TypeAlias = Literal["inline", "offscreen"]
ScrollWhenFits: TypeAlias = Literal["static", "scroll"]


def _check_hold(milliseconds: int) -> int:
    if milliseconds > _INT32_MAX:
        raise ValueError(f"a time must be at most {_INT32_MAX} ms")
    return milliseconds


# The clock reads these numbers as signed 32-bit integers. On awtrix-linux, a
# larger value wrapped: a gap of 4294967306 acted as 10, and a speed of
# 4294967296 as 0. A negative value is not checked here, as the clock refuses it.
_ScrollNumber: TypeAlias = Annotated[int, Field(le=_INT32_MAX)]
_Hold: TypeAlias = Annotated[DurationValue, AfterValidator(_check_hold)]


class TextFragment(RequestModel):
    """A piece of text with a color of its own.

    A list of these can stand in for the plain text of a payload, and the clock
    draws them in a row from left to right. Without a color, a fragment is
    white. ``"palette"`` is no color of a fragment: it is a value of the text
    color of the payload.
    """

    text: str
    color: ColorValue | None = None


class Scroll(RequestModel):
    """How text moves, with up to seven settings.

    Each setting that is left out is taken from the scroll setting of the clock
    on its own, so ``Scroll(mode="bounce")`` bounces at the speed that the clock
    has set. A payload takes a lone mode word as well, instead of a ``Scroll``.

    ``speed`` is relative to the normal speed, in percent. ``gap`` counts pixels
    between two repeats and matters for ``loop`` only. ``hold_ms`` is a wait
    before the first move, and at every turn of ``bounce``. The clock refuses a
    negative number, so there is no check here. A number above 2147483647 is
    refused, because awtrix-linux wraps it around.
    """

    mode: ScrollMode | None = None
    direction: ScrollDirection | None = None
    entry: ScrollEntry | None = None
    when_fits: ScrollWhenFits | None = None
    speed: _ScrollNumber | None = None
    gap: _ScrollNumber | None = None
    hold_ms: _Hold | None = None
