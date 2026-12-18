"""The payload of an app or a notification."""

from collections.abc import Sequence, Sized
from typing import Annotated, Final, Literal, Self, TypeAlias

from pydantic import AfterValidator, Field, model_validator

from awtrixng.models.base import _NULLABLE, RequestModel
from awtrixng.models.colors import ColorValue
from awtrixng.models.draw import DrawValue
from awtrixng.models.icons import IconMode, PlacedIcon
from awtrixng.models.layout import Layout
from awtrixng.models.palette import PaletteValue
from awtrixng.models.text import Scroll, ScrollMode, TextAlign, TextCase, TextFragment
from awtrixng.models.types import (
    _INT32_MAX,
    _INT32_MIN,
    DurationValue,
    _Int32,
    _Offset,
    _PaletteSpan,
    _PaletteSpeed,
    _SpeedFactor,
)


def _check_period(milliseconds: int) -> int:
    if not 0 <= milliseconds <= _INT32_MAX:
        raise ValueError(f"a period must be from 0 to {_INT32_MAX} ms")
    return milliseconds


# The period of blinking or fading. On awtrix-linux, a negative period turned
# the effect off, and one above 2147483647 wrapped around: 4294967896 acted as
# 600.
_Period: TypeAlias = Annotated[DurationValue, AfterValidator(_check_period)]


def _check_duration(milliseconds: int) -> int:
    if milliseconds < 0:
        raise ValueError("a duration must not be negative")
    return milliseconds


# How long a notification stays. On awtrix-linux, a negative duration was
# replaced by the usual one without an error, 0 acted as the usual one too, and
# a number that is not whole or not a number was cut or ignored. A duration
# beyond 32 bits did not wrap around: 4294968796 stayed for more than 15
# seconds, and so did 9223372036854775807. No upper limit was seen up to
# 2**63-1, so none is set here. The ESP32 and TC002 builds of the upstream
# firmware keep the duration in 32 bits, by their source, so the request
# builders refuse a duration above 2147483647 for the platforms esp32, esp32s3
# and tc002, see LONG_DURATIONS. The model cannot know the platform.
_Duration: TypeAlias = Annotated[DurationValue, AfterValidator(_check_duration)]

# How often scrolling text runs. On awtrix-linux, a negative number gave
# varying durations, none of them an off switch, and one above 2147483647
# wrapped around: 4294967298 acted as 2.
_Repeat: TypeAlias = Annotated[int, Field(ge=0, le=_INT32_MAX)]

# The most values that a chart draws.
_CHART_MAX = 16


def _check_chart(values: Sequence[_Int32]) -> Sequence[_Int32]:
    if len(values) > _CHART_MAX:
        raise ValueError(f"a chart takes at most {_CHART_MAX} values")
    return values


# The values of a bar or line chart. On awtrix-linux, the values after the 16th
# were dropped without an error.
_Chart: TypeAlias = Annotated[Sequence[_Int32], AfterValidator(_check_chart)]

# The progress bar. On awtrix-linux, a value above 100 was drawn as 100, a value
# below 0 switched the bar off, and one beyond 32 bits wrapped around:
# 4294967346 acted as 50.
_Progress: TypeAlias = Annotated[int, Field(ge=_INT32_MIN, le=100)]


# The fields of a payload that the clock took beside a layout, in the order of
# the error message: those of every payload, those of a pushed app and those of
# a notification. It refused the others with 422.
_BESIDE_LAYOUT: Final = (
    "layout",
    "duration_ms",
    "repeat",
    "lifetime_ms",
    "lifetime_expiry",
    "name",
    "hold",
    "stack",
    "wakeup",
    "sound",
)


def _check_payload(payload: "Payload") -> None:
    """Raise ``ValueError`` for a combination of fields that the clock mishandles.

    This runs as a validator of the model, so when a payload is built, copied
    with ``model_copy(update=...)`` or assigned to. The payload is validated
    again when the body of a request is made, by a copy without changes, as an
    assignment that failed can leave the payload changed. This function does
    not look at what a payload must contain, which depends on the request.
    """
    if payload.text_blink_ms is not None and payload.text_fade_ms is not None:
        raise ValueError(
            "text_blink_ms and text_fade_ms cannot be set together: by the "
            "upstream documentation (not observed on a clock) the fade beats "
            "the blinking; this library refuses setting both"
        )
    if payload.layout is not None:
        beside = [
            name
            for name in payload.model_fields_set
            if name in Payload.model_fields and name not in _BESIDE_LAYOUT
        ]
        if beside:
            allowed = [
                name
                for name in _BESIDE_LAYOUT
                if name != "layout" and name in type(payload).model_fields
            ]
            raise ValueError(
                "layout cannot be set together with "
                f"{', '.join(sorted(beside))}: the clock refused every field of "
                f"a payload beside a layout except {', '.join(allowed)}"
            )
    text = payload.text
    # An empty list of fragments has nothing that the color could not reach.
    if (
        text
        and not isinstance(text, str)
        and payload.text_color is not None
        and payload.text_color != "palette"
    ):
        raise ValueError(
            "text_color has no effect on text that is a list of fragments: "
            'give each fragment a color, or set text_color to "palette"'
        )
    # An empty name is no effect.
    if payload.background_color is not None and payload.effect not in (None, ""):
        raise ValueError(
            "background_color cannot be set together with an effect: "
            "the clock draws the effect and not the color"
        )


# The fields that show something by themselves. The others only say how the
# payload is shown, such as ``duration_ms``, or hold a setting for another one.
_CONTENT_FIELDS: Final = (
    "text",
    "icon",
    "icons",
    "bar_chart",
    "line_chart",
    "progress",
    "draw",
    "background_color",
    "effect",
    "overlay",
    "layout",
)


def _filled_fields(model: RequestModel, names: Sequence[str]) -> list[str]:
    """Return those of the named fields that hold a value, in the order given.

    ``None``, an empty text and an empty list or drawing hold none. A number
    does, also 0, except a negative ``progress``, which the clock draws as
    nothing. A color does, also black. A request builder uses this to tell
    whether a payload holds anything to show, as awtrix-linux took an empty one
    and showed a blank screen for it.
    """
    filled = []
    for name in names:
        value = getattr(model, name, None)
        if value is None or (isinstance(value, Sized) and len(value) == 0):
            continue
        if name == "progress" and isinstance(value, int) and value < 0:
            continue
        filled.append(name)
    return filled


def _content_names(names: Sequence[str]) -> str:
    """Return the named content fields as a list for an error message.

    ``progress`` is named with its range, as a negative one does not count.
    """
    return ", ".join("progress (0 or more)" if n == "progress" else n for n in names)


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
    colors of a palette (``text_color`` set to ``"palette"`` and a palette in
    the payload, which switches blinking and fading off), the fade, the
    blinking, ``text_color``, and last the text color of the clock. By the
    upstream documentation, and not observed on a clock, the fade beats the
    blinking; this library refuses setting both ``text_blink_ms`` and
    ``text_fade_ms``. With fragments, each one has its color, white if it has
    none, and a ``text_color`` other than ``"palette"`` was ignored, so that is
    refused here too. An empty list of fragments has no color to miss, and
    ``text_color`` is allowed with it. The palette is one of the fields
    described below.

    ``text_offset_x`` moves the text sideways after it has been placed, to the
    right if it is positive. The periods are from 0 to 2147483647 ms and the
    offset from -2147483648 to 2147483647, as awtrix-linux wraps other values
    around or turns the effect off.

    Scrolling:

    ``scroll`` is a mode word, which equals ``Scroll(mode=...)``, or a
    ``Scroll`` for more settings. The clock supplies whatever is left out from
    its own scroll setting.

    Icons:

    ``icon`` is an icon ID, a data URL or a web address. An ID names a file in
    the folder of icons of the clock. ``icon_data_url()`` makes a data URL from
    the bytes or the file of an image. Only GIF and JPEG are supported, and PNG
    is not. An ID that no file has leaves out the icon, and the text is then
    laid out without it. The clock reads a JPEG as 8 by 8 pixels and drops the
    rest of a larger one. A value that is not a string is refused here, and the
    clock would ignore it.

    Not observed on awtrix-linux, and taken from the upstream documentation: a
    GIF wins over a JPEG with the same ID, and a web address works on a TC002
    only and shows nothing on the other clocks. A GIF that is as wide as the
    display replaced the background color and any effect, as is described below.

    The text and the charts start after the icon, and ``icon_gap`` is the number
    of empty columns between them. ``icon_offset_x`` moves the icon alone. It is
    refused outside -2147483648 to 2147483647, as awtrix-linux wraps other
    values around. ``icon_mode`` says what scrolling text does to the icon:
    ``"fixed"`` leaves it, ``"pushOnce"`` lets the text push it out for good,
    and ``"push"`` pushes it out on each run of the scroll. Without an ``icon``,
    these three settings do nothing, and they are sent all the same. The clock
    refuses an ``icon_gap`` outside 0 to 128 and does not convert one, so there
    is no check of it here. With the setting ``enlargeApps`` on, as on a TC002,
    a step of an offset or a gap is two pixels of the display.

    ``icons`` lists extra icons, each as a ``PlacedIcon`` with a position. The
    clock refuses more than four of them. According to the upstream
    documentation, and not observed on awtrix-linux, the extra icons take no
    space for the text, and an empty list removes the extra icons of an app.

    Charts:

    ``bar_chart`` and ``line_chart`` take up to 16 whole numbers from
    -2147483648 to 2147483647. awtrix-linux drops the values after the 16th
    without an error, so more are refused here. It also wraps a larger number
    around, cuts a fraction to a whole number, and counts a ``str``, a ``bool``,
    ``None`` and a list as 0, so these are refused too. An empty list draws
    nothing, and so does a ``line_chart`` of one value, which is sent all the
    same. The chart starts after the icon and its gap. The drawn numbers beyond
    134217727 and below -134217728 were wrong on a display of 16 rows, probably
    because the clock scales them with 32 bits. The limit probably depends on
    the number of rows, so it is not checked here.

    With ``chart_autoscale`` on, which is the default, the range follows the
    values and can go below 0. With it off, a bar on 16 rows was twice its
    value in pixels tall, a full bar from the value 8 on, and a negative value
    drew nothing. The clock takes any other type as on, so only a ``bool`` is
    accepted. ``chart_color`` is a color for all values, or ``"palette"`` for
    the colors of a palette that is in the payload. Without a palette, the
    clock drew a ``"palette"`` chart in white, which is not checked here.

    Progress:

    ``progress`` draws a bar along the bottom row. awtrix-linux filled
    ``progress`` percent of the width: 0 left the whole row in the track color,
    and a negative number switched the bar off. It drew a number above 100 as
    100, wrapped one beyond 32 bits around, cut a fraction to a whole number,
    and took a ``str``, a ``bool`` and ``None`` as off. So a number above 100,
    one below -2147483648 and a type other than ``int`` are refused here. With
    an icon, the bar started right after the icon, and ``icon_gap`` did not
    move it. As a negative number draws nothing, it does not count as something
    to show in a notification or a pushed app, while 0 does.

    ``progress_color`` is the color of the filled part, or ``"palette"`` for the
    colors of a palette in the payload, and ``progress_track_color`` is the color
    of the rest of the row. The track takes no palette, and the clock answers it
    with an error.

    Background, effects and overlay:

    ``background_color`` fills the display behind the text. awtrix-linux drew
    no background when an ``effect`` was set, as the effect took its place, so
    the two are refused together here. An empty ``effect`` is no effect and goes
    with a background color. awtrix-linux also drew no effect and no
    background either when the icon was as wide as the display: the rows
    outside the icon kept what was on the display before. The clock refuses
    ``None`` and ``"palette"`` as a background color.

    ``effect`` is the name of an animated background, and ``""`` means none.
    The clock reads the case of a name freely and answers an unknown name with
    an error, and it takes a value that is not a ``str`` as no effect, which
    is refused here. The names that a clock has are in ``effects`` and
    ``palette_effects`` of its capabilities, and they are not checked here.
    The text was drawn over an effect.

    ``effect_speed`` is a factor from 0.1 to 10 of the usual speed. The clock
    took a speed of 0 or below as 0.1, which was seen in the pace of an
    effect, and one that is not a number as 1. Taken from the upstream
    documentation, and not observed on awtrix-linux: a speed above 10 counts
    as 10, and the speed also applies to an overlay in the same payload. An
    ``int`` is sent as a ``float``.

    ``overlay`` is the name of a weather overlay for this payload, one of the
    ``overlays`` of the capabilities, and ``""`` uses the overlay of the whole
    display. The clock reads the case freely, answers an unknown name with an
    error and takes a value that is not a ``str`` as no overlay, which is
    refused here. The overlay of a payload differed on the display from that
    of the whole display.

    Timing:

    ``duration_ms`` is how long a notification stays, in milliseconds or as a
    ``timedelta`` of whole milliseconds. A missing value, and 0, leave it to
    the usual duration of the clock. A negative number was replaced by the
    usual duration without an error on awtrix-linux, so it is refused here, and
    a fraction was cut to a whole number, so a ``float`` is refused too.
    Nothing wrapped around there, and a duration of 2147483648 or larger kept
    the notification for more than 12 seconds. No upper limit was seen up to
    9223372036854775807 (2**63-1), so the model sets none. The ESP32 and TC002
    builds of the upstream firmware keep the duration in 32 bits, by their
    source: a larger one is cut to 32 bits, so it can turn negative (a
    notification falls back to its default duration) or small (it ends
    early). This was not tried on a clock. So a duration above 2147483647 is
    refused with ``UnsupportedFeatureError`` for a clock of the platform
    ``esp32``, ``esp32s3`` or ``tc002``, after the platform has been read, and
    nothing is sent. A clock of the platform ``linux``, and one whose platform
    is not known, gets it; a ``linux`` clock on a 32-bit host is not
    protected. A duration up to 2147483647 does not by itself make the client
    read the platform. By the upstream documentation, which was not checked on
    a clock, a notification that is held ignores the duration.

    ``repeat`` is how often scrolling text runs. 0, or leaving it out, applies
    the settings of the clock. By the upstream documentation, and not observed
    on a clock, a text that fits has nothing to scroll, and the duration
    decides there. A ``repeat`` of 2 made a scrolling notification last longer
    than one run on awtrix-linux, and 4294967298 acted as 2, so a number
    outside 0 to 2147483647 is refused. A negative number gave varying times,
    and none of them switched the repeat off. ``repeat`` is a field of its own
    and is not part of ``scroll``, which the clock refuses with an error. The
    clock took a ``str``, a ``bool`` and ``None`` for either field as unset,
    which is refused here.

    A combination of fields that is refused is checked when a payload is
    built, copied with ``model_copy(update=...)`` or assigned to. A failed
    assignment can leave the changed value in the object, and the request then
    fails when it is built.

    Palette:

    ``palette`` is the name of a palette, a list or tuple of colors, or a list
    or tuple of ``PaletteStop``, which put each color at a position. A stop that
    is a ``dict`` is refused, and so is a list that holds both colors and stops.
    Every ``str`` is a name, also ``"fff"``, and each item of a list is one
    color, so ``(255, 0, 0)`` is three colors. A list is copied, but the
    ``PaletteStop`` objects in it are shared with the caller and are checked
    again when the request is built. ``None`` is sent as ``null``,
    which removed the palette on ``awtrix-linux``, and so did ``""``. A palette
    only shows where something asks for it: ``text_color``, ``chart_color`` or
    ``progress_color`` set to ``"palette"``. By the upstream documentation an
    effect from ``palette_effects`` uses it too, which was not observed. On
    ``awtrix-linux`` a text without ``"palette"`` as its color was drawn as
    without a palette, and a ``text_color`` of its own beat the palette.

    The clock answers an unknown name, an empty list and more than 16 colors
    with an error, for a pushed app and for a notification, and a position
    outside 0 to 100 as well. These are not silent, so they are left to the
    clock. It read the case of a name freely. Taken from the upstream
    documentation, and not observed on awtrix-linux: a file in the folder of
    palettes wins over a built-in palette of the same name. The upstream
    documentation does not agree with itself on the count, as one page says that
    the colors after the 16th are dropped; awtrix-linux refused them.

    ``palette_blend`` is ``True`` by default. With ``False`` the colors of the
    palette change in steps and are not mixed. ``palette_span`` is the number of
    pixels that the palette is spread over, and ``0`` stretches it over the text.
    A negative span acted as 0 on ``awtrix-linux`` and a fraction was cut to a
    whole number, so a negative number and a ``float`` are refused here. A span
    above 65535 is refused too, as the clock takes it as 65535 (upstream source).
    ``palette_speed`` is how fast the colors move, and ``0``, which is the same
    as leaving it out, keeps them still. A negative speed kept them still too, so
    it is refused here, and so is a speed above 10, which is outside the range
    of 0 to 10 that the upstream documentation gives. It does not say what happens
    above it, and that was not observed on awtrix-linux: the pictures of 10, 20
    and 100 looked alike, but the reads were too coarse to be sure. An ``int`` is
    sent as a ``float``. The clock ignored ``None``, a ``str`` and a ``bool`` for the
    three settings, and a number for the blend, without an error. So ``None`` and
    any other type are refused here. The three settings do nothing without a
    palette, and they are sent all the same.

    Drawing:

    ``draw`` is a ``Drawing``, or a list or tuple of drawing commands, such as
    ``DrawRectFill`` and ``DrawText``. It is held as a tuple of the commands, so
    a list that is changed later is not seen, and it reads back as that tuple
    and not as the ``Drawing`` that was given. The commands are immutable
    models, and building the request checks each of them again. An empty drawing
    is sent as ``[]``. The clock answered ``null`` with an error, so ``None`` is
    refused here, and a ``str``, a ``dict`` and any list that holds another
    thing than commands are refused too.

    The commands are drawn in order, and a later one covers an earlier one. On
    awtrix-linux, the drawing lay under the icon, the progress bar and the
    charts, which covered it, and under the text unless ``text_in_front`` was
    set. It lay over the background color and an effect, which a drawing as
    large as the display hid. An overlay of the clock was drawn over it. A
    command that has no color is drawn in the text color, as the commands say.
    The positions are those of the area that is drawn on, which for a payload is
    the display. With the setting ``enlargeApps`` on, its grid is 26 by 8, as
    ``DrawCommand`` says. A very large filled shape or a long line can keep a
    clock busy and unresponsive, as it did on awtrix-linux. Drawings were not
    tried on hardware, where a watchdog reset is possible.

    Layout:

    ``layout`` is a ``Layout``, a picture that is put together from regions. It
    replaces everything else that a payload shows: with a layout set, no other
    field can be set except ``duration_ms`` and ``repeat``, the ``lifetime_ms``
    and ``lifetime_expiry`` of a ``PushedApp`` and the ``name``, ``hold``,
    ``stack``, ``wakeup`` and ``sound`` of a ``Notification``. The clock refused
    any other one with 422, so it is refused here; a ``sound`` beside a layout
    was not tried. A ``Layout`` counts as content, as the text does. The rules
    of a layout are described at ``Layout``.

    A pushed app that was sent again without ``draw`` lost its drawing. The
    client refuses a request of more than 8192 bytes on an ESP32, and one of more
    than 2 MiB on any platform but ``linux``, before sending it. These caps are
    the client's, after the upstream documentation, which gives these sizes for
    the whole request; the clock decides how large a request it takes, and the
    client checks only its own limits. That was not observed on those clocks.
    awtrix-linux took 100000 commands in one request of 2.8 MB, and the client
    sends a request of that size to it. What a clock can draw in time is not
    checked.

    ``model_copy()`` without ``update`` is shallow, so the copy shares the list
    of fragments and of icons; ``model_copy(deep=True)`` copies them.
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
    duration_ms: _Duration | None = None
    repeat: _Repeat | None = None
    bar_chart: _Chart | None = None
    line_chart: _Chart | None = None
    chart_autoscale: bool | None = None
    chart_color: ColorValue | Literal["palette"] | None = None
    progress: _Progress | None = None
    progress_color: ColorValue | Literal["palette"] | None = None
    progress_track_color: ColorValue | None = None
    background_color: ColorValue | None = None
    effect: str | None = None
    effect_speed: _SpeedFactor | None = None
    overlay: str | None = None
    palette: Annotated[PaletteValue | None, _NULLABLE] = None
    palette_blend: bool | None = None
    palette_span: _PaletteSpan | None = None
    palette_speed: _PaletteSpeed | None = None
    draw: DrawValue | None = None
    layout: Layout | None = None

    @model_validator(mode="after")
    def _check_fields_together(self) -> Self:
        _check_payload(self)
        return self
