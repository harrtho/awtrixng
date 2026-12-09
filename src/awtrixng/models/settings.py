"""The settings of the clock."""

from typing import Any, Final

from pydantic import BaseModel, Field

from awtrixng.models.base import _NULLABLE, ResponseModel
from awtrixng.models.colors import Color
from awtrixng.models.settings_update import SettingsUpdate

# The fields that SettingsUpdate can set to None, which are sent as null.
_NULLABLE_FIELDS: Final = frozenset(
    name
    for name, field in SettingsUpdate.model_fields.items()
    if _NULLABLE in field.metadata
)


def _received(model: BaseModel, parent: str | None = None) -> dict[str, Any]:
    """Return the known fields that the clock sent, by name.

    ``ValueError`` names the field of a ``null`` that is not a color that can be
    cleared, and never shows a value.
    """
    values: dict[str, Any] = {}
    for name in type(model).model_fields:
        if name not in model.model_fields_set:
            continue
        value = getattr(model, name)
        if value is None and (parent is not None or name not in _NULLABLE_FIELDS):
            path = name if parent is None else f"{parent}.{name}"
            raise ValueError(f"{path} was null and cannot be sent as null")
        values[name] = value
    return values


class ScrollSettings(ResponseModel):
    """How long texts scroll, as the settings of the clock hold it.

    ``mode``, ``direction``, ``entry`` and ``when_fits`` are the words of the
    clock, kept as ``str``. ``speed`` is a percentage and ``gap`` is in pixels.
    ``hold_ms`` is in milliseconds. A key that the clock did not send is
    ``None``. ``awtrix-linux`` sent every key.
    """

    mode: str | None = None
    direction: str | None = None
    entry: str | None = None
    when_fits: str | None = None
    speed: int | None = None
    gap: int | None = None
    hold_ms: int | None = None


class WeekdayBar(ResponseModel):
    """The row of weekday segments of the Time app or of the Date app.

    ``weekend_days`` holds lowercase English day names. ``awtrix-linux`` listed
    them in the order of the week from Sunday on, also where a change had named
    them in another order.
    The colors are ``Color`` values. A key that the clock did not send is
    ``None``. ``awtrix-linux`` sent every key.
    """

    show: bool | None = None
    start_on_monday: bool | None = None
    weekend_days: list[str] | None = None
    active_color: Color | None = None
    inactive_color: Color | None = None
    weekend_active_color: Color | None = None
    weekend_inactive_color: Color | None = None


class Settings(ResponseModel):
    """The settings of the clock.

    A clock sends only the settings that it has, so every field is ``None`` when
    the key was not sent. ``model_fields_set`` tells these apart from a ``null``
    that was sent: the colors ``time_color``, ``date_color``, ``color_correction``
    and the like use ``null`` as a value, which ``awtrix-linux`` sent for them
    as long as they were not set. Test a switch with ``is True`` or ``is False``,
    as ``None`` is neither, and never with ``not settings.auto_transition``.

    ``brightness`` is the setting, not the brightness in use that
    ``DeviceState.brightness`` holds. ``auto_transition`` is ``ATRANS`` of
    AWTRIX 3. It turns the automatic change from app to app on or off. The upstream
    documentation adds that the apps rotate only with two or more in the loop,
    which ``awtrix-linux`` did as well: with ``auto_transition`` on, the app
    changed by itself after ``app_duration_ms`` when two apps were in the loop and
    did not change with one, and it did not change with the setting off. Enum-like
    fields such as ``transition_effect`` hold ``str``. ``awtrix-linux`` read
    ``transition_effect`` in the spelling of the transitions in the capabilities.
    ``gamma`` is a float, also if the clock sent a whole number. A value that
    cannot be read as the type of its field raises ``ValidationError``, but the
    parsing is lax and converts some values: a switch sent as ``"yes"`` or ``1``
    reads ``True``.

    The keys of the Time app, the Date app and their weekday bars are the same
    that ``update_builtin_config`` changes: ``weekday_bar`` belongs to the Time
    app and ``date_weekday_bar`` to the Date app. Keys that the upstream
    documentation lists for one platform only, such as ``clock_face``,
    ``calendar_animation``, ``enlarge_apps``, ``boot_sound``, ``music_source`` and
    ``radio_volume``, were not seen on a hardware clock. ``awtrix-linux`` sent all
    keys of this model. ``enlarge_apps`` is documented upstream to draw pushed
    apps at double size, as if the display were 26 by 8 pixels. Unknown keys
    stay in ``model_extra``.
    """

    # Brightness and color
    auto_brightness: bool | None = None
    brightness: int | None = None
    saturation: int | None = None
    gamma: float | None = None
    color_correction: Color | None = None
    color_tint: Color | None = None

    # Text
    text_color: Color | None = None
    uppercase: bool | None = None
    scroll: ScrollSettings | None = None
    enlarge_apps: bool | None = None

    # Rotation of the apps
    auto_transition: bool | None = None
    app_duration_ms: int | None = None
    transition_effect: str | None = None
    transition_direction: str | None = None
    transition_duration_ms: int | None = None

    # Time and calendar
    time_mode: int | None = None
    clock_face: str | None = None
    time_color: Color | None = None
    calendar_header_color: Color | None = None
    calendar_text_color: Color | None = None
    calendar_body_color: Color | None = None
    calendar_animation: bool | None = None
    time_24h: bool | None = Field(
        default=None, validation_alias="time24h", serialization_alias="time24h"
    )
    time_leading_zero: bool | None = None
    time_show_seconds: bool | None = None
    time_show_am_pm: bool | None = None
    time_separator_mode: str | None = None

    # Date
    date_order: str | None = None
    date_separator: str | None = None
    date_year_mode: str | None = None
    date_show_weekday: bool | None = None
    date_month_names: bool | None = None
    date_color: Color | None = None
    weekday_bar: WeekdayBar | None = None
    date_weekday_bar: WeekdayBar | None = None

    # Sensors
    use_celsius: bool | None = None
    temperature_color: Color | None = None
    humidity_color: Color | None = None
    battery_color: Color | None = None

    # Sound and buttons
    volume: int | None = None
    radio_volume: int | None = None
    app_volume: int | None = None
    alert_volume: int | None = None
    boot_sound: bool | None = None
    music_source: str | None = None
    block_navigation: bool | None = None

    def to_update(self) -> SettingsUpdate:
        """Return an update that sets what the clock sent, to change it later.

        The idiom is ``settings = client.settings.get()``, a change of the
        update that this returns, and ``client.settings.update(update)``. The
        update sets exactly the known keys that the clock sent, also at the two
        levels of ``scroll`` and the weekday bars. Keys that the clock did not
        send stay unset, so a change leaves them alone, and unknown keys are
        dropped. A color that was sent as ``null`` is set to ``None``, which
        clears it again. A nested object that has no known member is left out.
        The update does not share its nested objects with this model, and this
        model is not changed.

        ``ValueError`` names the field that was sent as ``null`` although
        ``SettingsUpdate`` cannot set it to ``None``, and ``ValidationError``
        names a field whose value ``SettingsUpdate`` refuses, such as a word
        that a newer firmware added. Neither shows the value.

        The clock can answer 422 for the update if it is for another platform,
        as keys that a platform lacks are not accepted by it. ``gamma`` is a
        float32 on the clock, so a gamma that was sent back differs a little from
        the one that was read: compare it with ``pytest.approx``. Nothing here
        was seen on a hardware clock.
        """
        values = _received(self)
        for name in ("scroll", "weekday_bar", "date_weekday_bar"):
            nested = values.get(name)
            if nested is None:
                continue
            members = _received(nested, name)
            if members:
                values[name] = {
                    key: list(member) if isinstance(member, list) else member
                    for key, member in members.items()
                }
            else:
                del values[name]
        return SettingsUpdate(**values)
