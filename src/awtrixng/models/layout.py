"""Layouts in the payload of an app or a notification."""

from collections.abc import Sequence
from typing import Annotated, Any, Literal, Self, TypeAlias

from pydantic import (
    AfterValidator,
    BeforeValidator,
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from awtrixng.models.base import RequestModel
from awtrixng.models.colors import ColorValue
from awtrixng.models.draw import DrawValue
from awtrixng.models.palette import PaletteValue
from awtrixng.models.text import Scroll, ScrollMode, TextAlign, TextCase, TextFragment
from awtrixng.models.types import DurationValue, _PaletteSpeed, _SpeedFactor

# The largest number that awtrix-linux took in a chart, as a value and as a
# limit of the range. A larger one, a fraction, a ``str`` and a ``bool`` were
# answered with 422.
_CHART_LIMIT = 10**9
# The most values of a chart.
_CHART_MAX_VALUES = 128
# The largest number of a position or a size in a box. The clock decides what
# lies outside of its display.
_BOX_LIMIT = 32767

# The largest period of blinking or fading, and the largest repeat count that
# awtrix-linux took in a region. Larger numbers and negative ones were answered
# with 422.
_PERIOD_MAX = 1_000_000
# The largest span of a palette that awtrix-linux took: 65536 was answered with
# 422.
_SPAN_MAX = 65535
# The most that a progress bar can hold.
_PROGRESS_MAX = 100

_ChartNumber: TypeAlias = Annotated[int, Field(ge=-_CHART_LIMIT, le=_CHART_LIMIT)]
_Position: TypeAlias = Annotated[int, Field(ge=0, le=_BOX_LIMIT)]
_Size: TypeAlias = Annotated[int, Field(ge=1, le=_BOX_LIMIT)]
_Count: TypeAlias = Annotated[int, Field(ge=0, le=_PERIOD_MAX)]
_Span: TypeAlias = Annotated[int, Field(ge=0, le=_SPAN_MAX)]
_Progress: TypeAlias = Annotated[int, Field(ge=0, le=_PROGRESS_MAX)]


def _check_region_period(milliseconds: int) -> int:
    if not 0 <= milliseconds <= _PERIOD_MAX:
        raise ValueError(f"a period must be from 0 to {_PERIOD_MAX} ms")
    return milliseconds


# The period of blinking or fading of a region, in milliseconds or as a
# timedelta.
_Period: TypeAlias = Annotated[DurationValue, AfterValidator(_check_region_period)]


class LayoutBox(RequestModel):
    """The rectangle of a region, in pixels of the display.

    ``x`` and ``y`` are the distance of the upper left corner from the upper
    left corner of the display, which is (0, 0), and ``width`` and ``height``
    are the size. On the wire a box is a list of these four numbers.

    Only the form is checked here: ``x`` and ``y`` are whole numbers from 0 to
    32767 and ``width`` and ``height`` from 1 to 32767, as awtrix-linux answered
    other numbers with 422. Whether the box lies inside the display is left to
    the clock, which answers a box that does not with 422. The display of a
    TC002 is 52 by 16 pixels; on awtrix-linux it is set by ``--width`` and
    ``--height``, and layouts were seen only at its default of 52 by 16. A
    layout is not drawn on the grid of 26 by 8 that the commands of a drawing
    use, so its boxes count real pixels.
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


# The fields that give the content of a region. Exactly one is set.
_REGION_CONTENT = ("text", "icon", "chart", "progress", "draw")
# The fields that only text has.
_TEXT_OPTIONS = ("text_case", "text_blink_ms", "text_fade_ms", "scroll", "repeat")
_PALETTE_FIELDS = ("palette", "palette_blend", "palette_span", "palette_speed")
_PALETTE_TUNING = ("palette_blend", "palette_span", "palette_speed")


class LayoutRegion(RequestModel):
    """A rectangle of a layout that shows one thing.

    A region has an ``id``, which is unique within its layout, a ``box`` and
    exactly one of ``text``, ``icon``, ``chart``, ``progress`` and ``draw``.
    A field that is not set is not sent, and the clock falls back to the
    setting of the layout, or to its own. The rules below are checked when a
    region is built, copied with ``model_copy(update=...)`` or assigned to, and
    again when the request is built. The messages name the ``id`` of the region
    and never its content. The clock answered each of the rules in this first
    list with 422 and refused the whole layout, keeping the earlier content, so
    nothing is lost by checking them here.

    - Exactly one content field is set. A field that is set counts, also an
      empty ``text``, which the clock took.
    - ``text`` is a plain string or a non-empty list of ``TextFragment``.
      ``text_case``, ``text_blink_ms``, ``text_fade_ms``, ``scroll`` and
      ``repeat`` belong to text and are refused with any other content.
    - ``font`` belongs to text and to a drawing.
    - ``track_color`` belongs to a progress bar.
    - ``palette``, ``palette_blend``, ``palette_span``, ``palette_speed`` and a
      ``color`` of ``"palette"`` are refused on an icon and on a drawing.
    - ``palette_blend``, ``palette_span`` and ``palette_speed`` need the
      ``palette`` of the same region. A ``color`` of ``"palette"`` needs a
      palette in the region or in the layout, which is left to the clock.
    - ``draw`` holds at least one command, and ``chart.values`` at least one
      value.

    Some settings were accepted by awtrix-linux and made no difference on the
    screen, which is why this library refuses them:

    - ``align`` and ``valign`` on a chart, a progress bar and a drawing: the
      screen was the same with start, center, end and without, also for a
      drawing that held a ``text`` command. They did move text and an icon.
    - ``color`` on an icon: the screen was the same with and without it, for
      icons of 4 by 4, 8 by 8 and 16 by 16 pixels in several colors. The same
      ``color`` changed the pixels of a text, a chart, a progress bar and the
      commands of a drawing that have no color of their own.
    - ``text_blink_ms`` together with ``text_fade_ms``: the brightness sampled
      every 50 ms changed smoothly, as with the fade alone, and showed no
      on and off steps of the blinking. The upstream description says that the
      fade wins.

    ``color`` is the one color slot of a region, which the clock also knew as
    ``textColor``; the two together were answered with 422, so only ``color`` is
    offered. ``"palette"`` takes the colors of a palette. ``scroll`` is a mode
    word or a ``Scroll``, and it cannot be ``None``: leave it out to take the
    setting of the layout or of the clock. ``text_blink_ms`` and
    ``text_fade_ms`` are in milliseconds or a ``timedelta`` of whole
    milliseconds, and ``repeat`` is an ``int`` count of runs; all three go from
    0 to 1000000. A ``float`` is refused.

    What lies outside the display or depends on the clock is not checked: the
    box, the names of fonts and palettes, the icon, the length of the text, the
    count of scrolling texts and icons, the memory of the layout and the longest
    ``id``, which the clock limits to 64 bytes. The clock answers them with
    422. An empty ``id`` is refused here.
    """

    id: Annotated[str, Field(min_length=1)]
    box: LayoutBox
    text: str | Sequence[TextFragment] | None = None
    icon: str | None = None
    chart: LayoutChart | None = None
    progress: _Progress | None = None
    draw: DrawValue | None = None
    text_case: TextCase | None = None
    text_blink_ms: _Period | None = None
    text_fade_ms: _Period | None = None
    font: str | None = None
    color: ColorValue | Literal["palette"] | None = None
    palette: PaletteValue | None = None
    palette_blend: bool | None = None
    palette_span: _Span | None = None
    palette_speed: _PaletteSpeed | None = None
    track_color: ColorValue | None = None
    align: TextAlign | None = None
    valign: TextAlign | None = None
    scroll: ScrollMode | Scroll | None = None
    repeat: _Count | None = None

    @model_validator(mode="after")
    def _check_fields_together(self) -> Self:
        content = [name for name in _REGION_CONTENT if getattr(self, name) is not None]
        if len(content) != 1:
            raise ValueError(
                f"region {self.id!r} must hold exactly one of "
                f"{', '.join(_REGION_CONTENT)}"
            )
        self._check_content(content[0])
        self._check_text_fields(content[0])
        self._check_palette_fields(content[0])
        self._check_ineffective(content[0])
        return self

    def _refuse(self, message: str) -> ValueError:
        return ValueError(f"region {self.id!r}: {message}")

    def _check_content(self, content: str) -> None:
        if (
            content == "text"
            and not isinstance(self.text, str)
            and self.text is not None
            and len(self.text) == 0
        ):
            raise self._refuse("text must not be an empty list of fragments")
        if content == "draw" and self.draw is not None and len(self.draw) == 0:
            raise self._refuse("draw must hold at least one command")

    def _check_text_fields(self, content: str) -> None:
        if content != "text":
            for name in _TEXT_OPTIONS:
                if getattr(self, name) is not None:
                    raise self._refuse(f"{name} belongs to text")
        if self.font is not None and content not in ("text", "draw"):
            raise self._refuse("font belongs to text and to a drawing")
        if self.track_color is not None and content != "progress":
            raise self._refuse("track_color belongs to a progress bar")
        if self.text_blink_ms is not None and self.text_fade_ms is not None:
            raise self._refuse(
                "text_blink_ms and text_fade_ms cannot be set together: "
                "the fade won and the text did not blink on awtrix-linux"
            )

    def _check_palette_fields(self, content: str) -> None:
        if content in ("icon", "draw"):
            for name in _PALETTE_FIELDS:
                if getattr(self, name) is not None:
                    raise self._refuse(f"{name} cannot be set on {content}")
            if self.color == "palette":
                raise self._refuse(f'color cannot be "palette" on {content}')
        if self.palette is None:
            for name in _PALETTE_TUNING:
                if getattr(self, name) is not None:
                    raise self._refuse(f"{name} needs a palette in the region")

    def _check_ineffective(self, content: str) -> None:
        if content in ("chart", "progress", "draw"):
            for name in ("align", "valign"):
                if getattr(self, name) is not None:
                    raise self._refuse(
                        f"{name} has no effect on {content}: awtrix-linux "
                        "drew the same picture for every value"
                    )
        if content == "icon" and self.color is not None:
            raise self._refuse(
                "color has no effect on an icon: awtrix-linux drew the same "
                "picture for every color"
            )


# The most regions of a layout. The clock tells its own limit in the capabilities.
_MAX_REGIONS = 16


def _reject_bool(value: object) -> object:
    # True and 1.0 equal 1 as a literal, and the clock refused both as a version.
    if type(value) is not int:
        raise ValueError("the version must be the number 1")
    return value


class Layout(RequestModel):
    """A picture that is put together from regions, for a pushed app or a notification.

    ``regions`` holds 1 to 16 ``LayoutRegion`` with ids that differ. The other
    fields are settings for the whole layout, which the regions can override
    where they have a field of their own: ``background_color`` fills the
    display, ``effect`` and ``effect_speed`` run an animated background,
    ``overlay`` is a weather overlay, and ``palette``, ``palette_blend``,
    ``palette_span`` and ``palette_speed`` are the palette that a region takes
    with the color ``"palette"``. The format version is always sent as 1, and
    ``version`` can be left out. A field that is not set is not sent.

    The rules below are checked when a layout is built, copied with
    ``model_copy(update=...)``, assigned to, and again when the request is
    built. The clock answered each of them with 422:

    - ``regions`` holds 1 to 16 entries, and no two have the same ``id``.
    - ``palette_blend``, ``palette_span`` and ``palette_speed`` need a
      ``palette``.
    - ``effect_speed`` needs an ``effect``.
    - ``background_color`` cannot be set together with an ``effect``.

    Everything that depends on the clock is left to it and answered with 422,
    and a layout that was refused leaves the earlier content in place: the
    size of the display, the names of fonts, effects, overlays and palettes,
    the icons, the count of scrolling texts and icons, the length of the text
    and the memory of the layout. The display of a TC002 is 52 by 16 pixels
    with (0, 0) at the top left; on awtrix-linux it is set by ``--width`` and
    ``--height``, and layouts were seen only at its default of 52 by 16. The
    limits of a clock are in ``capabilities.layouts.limits``. A layout is drawn
    on real pixels, not on the grid of 26 by 8 that a drawing uses. ``palette``
    cannot be ``None``; leave it out instead.
    """

    version: Annotated[Literal[1], BeforeValidator(_reject_bool)] = 1
    regions: Annotated[
        Sequence[LayoutRegion], Field(min_length=1, max_length=_MAX_REGIONS)
    ]
    background_color: ColorValue | None = None
    effect: str | None = None
    effect_speed: _SpeedFactor | None = None
    overlay: str | None = None
    palette: PaletteValue | None = None
    palette_blend: bool | None = None
    palette_span: _Span | None = None
    palette_speed: _PaletteSpeed | None = None

    @model_serializer(mode="wrap")
    def _with_version(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        # The version is sent first and always, also when it was left at its
        # default, which a dump of the set fields would leave out.
        body: dict[str, Any] = handler(self)
        body.pop("version", None)
        return {"version": self.version, **body}

    @model_validator(mode="after")
    def _check_fields_together(self) -> Self:
        ids = [region.id for region in self.regions]
        if len(set(ids)) != len(ids):
            raise ValueError("the ids of the regions must differ")
        if self.palette is None:
            for name in ("palette_blend", "palette_span", "palette_speed"):
                if getattr(self, name) is not None:
                    raise ValueError(f"{name} needs a palette in the layout")
        if self.effect_speed is not None and self.effect is None:
            raise ValueError("effect_speed needs an effect")
        if self.background_color is not None and self.effect is not None:
            raise ValueError(
                "background_color cannot be set together with an effect: "
                "the clock refused both"
            )
        return self
