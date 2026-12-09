"""The data that changes the settings of the clock."""

from collections.abc import Sequence
from typing import Annotated, Final, Literal, TypeAlias

from pydantic import AfterValidator, BeforeValidator, Field

from awtrixng.models.base import _NULLABLE, RequestModel
from awtrixng.models.colors import ColorValue
from awtrixng.models.text import Scroll, ScrollMode
from awtrixng.models.types import DurationValue

TransitionDirection: TypeAlias = Literal["normal", "reverse"]
TimeSeparatorMode: TypeAlias = Literal["steady", "blink", "pulse"]
DateOrder: TypeAlias = Literal["dayMonthYear", "monthDayYear", "yearMonthDay"]
DateSeparator: TypeAlias = Literal["dot", "slash", "dash"]
DateYearMode: TypeAlias = Literal["none", "twoDigit", "fourDigit"]
ClockFace: TypeAlias = Literal["sheet", "ring", "flap", "month", "big"]
MusicSource: TypeAlias = Literal["auto", "playback", "microphone"]
WeekendDay: TypeAlias = Literal[
    "sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"
]

# The number from which awtrix-linux read a gamma back as null. It is the next
# double above the largest 32-bit float, 3.4028234663852886e38, where a 64-bit
# number no longer rounds to a 32-bit one.
_GAMMA_LIMIT: Final = 3.4028235677973366e38
# The largest number that awtrix-linux held as a duration of the apps.
_INT64_MAX: Final = 2**63 - 1


def _check_app_duration(milliseconds: int) -> int:
    if milliseconds > _INT64_MAX:
        raise ValueError(f"a time must be at most {_INT64_MAX} ms")
    return milliseconds


def _check_gamma(value: object) -> object:
    # An int is compared as an int, so no number is too large for the check.
    if (
        isinstance(value, int | float)
        and not isinstance(value, bool)
        and value >= _GAMMA_LIMIT
    ):
        raise ValueError(f"a gamma must be below {_GAMMA_LIMIT}")
    return value


# The upstream documentation gives no upper limit for the duration. On
# awtrix-linux, a duration of 9223372036854775807 was kept and a larger one was
# taken without an error and read back as 9223372036854775807. The bound comes
# from that behaviour only, and a hardware clock can behave differently, which
# was not seen. A negative number is not checked here, as the clock refuses it.
_AppDuration: TypeAlias = Annotated[DurationValue, AfterValidator(_check_app_duration)]
# The upstream documentation gives no upper limit for the gamma. On
# awtrix-linux, 3.40282356e38 was kept as the largest 32-bit float, while
# 3.4028235677973366e38 and larger numbers were taken without an error and read
# back as null. The bound comes from that behaviour only, and a hardware clock
# can behave differently, which was not seen. Zero and a negative number are not
# checked here, as the clock refuses them.
_Gamma: TypeAlias = Annotated[
    float, BeforeValidator(_check_gamma), Field(allow_inf_nan=False)
]
_NullableColor: TypeAlias = Annotated[ColorValue | None, _NULLABLE]


class WeekdayBarUpdate(RequestModel):
    """The changes of a row of weekday segments, for ``SettingsUpdate``.

    A member that is left out is not sent, so the clock keeps it. None of the
    members can be ``None``. ``weekend_days`` is a list or tuple of lowercase
    English day names in any order, and an empty one means that no day is a
    weekend day. A bare ``"sunday"`` is refused. For mypy, the type is a
    sequence of the literal day names, so a list that is a variable of type
    ``list[str]`` is refused by the static check, although it is valid at run
    time if it holds day names. The colors take everything that ``ColorValue``
    takes.
    """

    show: bool | None = None
    start_on_monday: bool | None = None
    weekend_days: Sequence[WeekendDay] | None = None
    active_color: ColorValue | None = None
    inactive_color: ColorValue | None = None
    weekend_active_color: ColorValue | None = None
    weekend_inactive_color: ColorValue | None = None


class SettingsUpdate(RequestModel):
    """Changes of the settings of the clock, for ``settings.update``.

    The fields are those of ``Settings``, with the same names. A field that is
    left out is not sent, so the clock keeps that setting, and an update has to
    set at least one field. Only the colors ``time_color``, ``date_color``,
    ``temperature_color``, ``humidity_color``, ``battery_color``,
    ``color_correction`` and ``color_tint`` can be set to ``None``, which is
    sent as ``null`` and clears the color. No other field can be ``None``: leave
    it out instead.

    The library checks the types and the words of the fields that name one. It
    does not check ranges such as that of ``brightness``: the clock answers 422
    with the name of the field and changes nothing. Two numbers are checked,
    because awtrix-linux took them without an error and kept another value: an
    ``app_duration_ms`` above 9223372036854775807, which it read back as
    9223372036854775807, and a ``gamma`` of 3.4028235677973366e38 or more, which
    it read back as null. The upstream documentation gives no upper limit for
    either. The two bounds come from awtrix-linux only, and a hardware clock can
    behave differently, which was not seen. The words have to be written as
    in the literal types of this module. awtrix-linux took any case for the
    transition direction, the time separator, the date order, the date
    separator, the year mode, ``clock_face`` and ``music_source`` and answered
    with the canonical spelling, but it refused another case for the words of
    ``scroll``. ``transition_effect`` is a ``str`` of the transitions in the
    capabilities, and the clock refuses a name that it does not know.

    The upstream documentation lists some keys for some platforms only, such as
    ``clock_face`` and ``music_source`` for the TC002, and a clock answers 422
    for a key that it does not have. That was not seen on a hardware clock.
    ``weekday_bar`` sets the bar of the Time app. On awtrix-linux, it changed
    the bar of the Date app as well, the members that it set, while
    ``date_weekday_bar`` changed its own bar only. When both were set in one
    update, ``date_weekday_bar`` kept its own values, whichever key came first.
    The upstream documentation gives the same side effect for the esp32 and
    esp32-s3 platforms, which was not seen on a hardware clock.

    ``enlarge_apps`` is documented upstream for the TC002, where it is on by
    default. By that documentation, pushed apps and notifications are drawn at
    double size with it on, as if the display were 26 by 8 pixels, while apps and
    notifications with a layout, scripts and the built-in apps keep their size.
    The coordinates of ``draw`` refer to that grid. With it off, the grid is the
    display of 52 by 16 pixels. awtrix-linux had the setting on by default and
    drew a pushed app in the new way, also one that was pushed before the change.
    Scripts and built-in apps were not looked at.
    """

    # Brightness and color
    auto_brightness: bool | None = None
    brightness: int | None = None
    saturation: int | None = None
    gamma: _Gamma | None = None
    color_correction: _NullableColor = None
    color_tint: _NullableColor = None

    # Text
    text_color: ColorValue | None = None
    uppercase: bool | None = None
    scroll: ScrollMode | Scroll | None = None
    # TC002, on by default upstream: draws pushed apps at double size on a grid
    # of 26 by 8, so that the coordinates of a drawing refer to that grid (Q17).
    enlarge_apps: bool | None = None

    # Rotation of the apps
    auto_transition: bool | None = None
    app_duration_ms: _AppDuration | None = None
    transition_effect: str | None = None
    transition_direction: TransitionDirection | None = None
    transition_duration_ms: DurationValue | None = None

    # Time and calendar
    time_mode: int | None = None
    clock_face: ClockFace | None = None
    time_color: _NullableColor = None
    calendar_header_color: ColorValue | None = None
    calendar_text_color: ColorValue | None = None
    calendar_body_color: ColorValue | None = None
    calendar_animation: bool | None = None
    time_24h: bool | None = Field(
        default=None, validation_alias="time24h", serialization_alias="time24h"
    )
    time_leading_zero: bool | None = None
    time_show_seconds: bool | None = None
    time_show_am_pm: bool | None = None
    time_separator_mode: TimeSeparatorMode | None = None

    # Date
    date_order: DateOrder | None = None
    date_separator: DateSeparator | None = None
    date_year_mode: DateYearMode | None = None
    date_show_weekday: bool | None = None
    date_month_names: bool | None = None
    date_color: _NullableColor = None
    weekday_bar: WeekdayBarUpdate | None = None
    date_weekday_bar: WeekdayBarUpdate | None = None

    # Sensors
    use_celsius: bool | None = None
    temperature_color: _NullableColor = None
    humidity_color: _NullableColor = None
    battery_color: _NullableColor = None

    # Sound and buttons
    volume: int | None = None
    radio_volume: int | None = None
    app_volume: int | None = None
    alert_volume: int | None = None
    boot_sound: bool | None = None
    music_source: MusicSource | None = None
    block_navigation: bool | None = None
