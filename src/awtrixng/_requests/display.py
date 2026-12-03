"""Requests about the display of the clock."""

from typing import Annotated, Final, TypeAlias

from pydantic import Field

from awtrixng._requests.base import Operation, model_parser, parse_ok
from awtrixng.models.base import _NULLABLE, UNSET, RequestModel, Unset, _wire_dump
from awtrixng.models.colors import ColorValue
from awtrixng.models.display import DisplayState
from awtrixng.models.palette import PaletteValue
from awtrixng.models.screen import Screen
from awtrixng.models.types import _SpeedFactor

_PATH: Final = "/api/v1/display"
_MOODLIGHT_PATH: Final = "/api/v1/display/moodlight"
_SCREEN_PATH: Final = "/api/v1/display/screen"

# awtrix-linux does not refuse a brightness outside the range, but stores another
# one, such as 0 for 256 and 255 for -1.
_MoodlightBrightness: TypeAlias = Annotated[int, Field(ge=0, le=255)]
# A color temperature in kelvin. awtrix-linux does not refuse one outside the
# range, but silently uses one of its two ends instead.
_Kelvin: TypeAlias = Annotated[int, Field(ge=1000, le=40000)]


class _OverlaySettingsUpdate(RequestModel):
    speed: _SpeedFactor | None = None
    palette: Annotated[PaletteValue | None, _NULLABLE] = None
    blend: bool | None = None


class _DisplayUpdate(RequestModel):
    power: bool | None = None
    overlay: Annotated[str | None, _NULLABLE] = None
    overlay_settings: _OverlaySettingsUpdate | None = None


class _MoodlightUpdate(RequestModel):
    color: ColorValue | None = None
    kelvin: _Kelvin | None = None
    brightness: _MoodlightBrightness | None = None


def get_display() -> Operation[DisplayState]:
    """Read the state of the display."""
    return Operation(method="GET", path=_PATH, parse=model_parser(DisplayState))


def update_power(power: bool) -> Operation[None]:
    """Switch the display on or off."""
    update = _DisplayUpdate.model_validate({"power": power})
    return Operation(
        method="PATCH", path=_PATH, json_body=_wire_dump(update), parse=parse_ok
    )


def update_overlay(
    overlay: str | Unset | None = UNSET,
    *,
    speed: float | Unset = UNSET,
    palette: PaletteValue | Unset | None = UNSET,
    blend: bool | Unset = UNSET,
) -> Operation[None]:
    """Set or remove the global overlay and replace its settings.

    Only the arguments that are not ``UNSET`` are sent, and there must be one.
    ``None`` and ``""`` remove the overlay. ``overlaySettings`` is only sent if
    a setting is given.
    """
    arguments = {"speed": speed, "palette": palette, "blend": blend}
    settings = {name: value for name, value in arguments.items() if value is not UNSET}
    given: dict[str, object] = {}
    if overlay is not UNSET:
        given["overlay"] = overlay
    if settings:
        given["overlay_settings"] = settings
    if not given:
        raise ValueError("give at least one of overlay, speed, palette and blend")
    update = _DisplayUpdate.model_validate(given)
    return Operation(
        method="PATCH", path=_PATH, json_body=_wire_dump(update), parse=parse_ok
    )


def update_moodlight(
    *,
    color: ColorValue | None = None,
    kelvin: int | None = None,
    brightness: int | None = None,
) -> Operation[None]:
    """Switch the mood light on or change it.

    Only the arguments that are not ``None`` are sent, and there must be one.
    ``color`` and ``kelvin`` cannot be given together.
    """
    arguments = {"color": color, "kelvin": kelvin, "brightness": brightness}
    given = {name: value for name, value in arguments.items() if value is not None}
    if not given:
        raise ValueError("give at least one of color, kelvin and brightness")
    if "color" in given and "kelvin" in given:
        raise ValueError(
            "give color or kelvin, not both: the clock would ignore the color"
        )
    update = _MoodlightUpdate.model_validate(given)
    return Operation(
        method="PUT",
        path=_MOODLIGHT_PATH,
        json_body=_wire_dump(update),
        parse=parse_ok,
    )


def delete_moodlight() -> Operation[None]:
    """Switch the mood light off."""
    return Operation(method="DELETE", path=_MOODLIGHT_PATH, parse=parse_ok)


def get_screen() -> Operation[Screen]:
    """Read the picture on the display."""
    return Operation(method="GET", path=_SCREEN_PATH, parse=model_parser(Screen))
