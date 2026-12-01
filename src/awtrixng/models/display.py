"""The state of the display."""

from typing import Any

from awtrixng.models.base import ResponseModel
from awtrixng.models.colors import Color


class OverlaySettings(ResponseModel):
    """The speed, the colors and the blend switch of the global overlay.

    ``speed`` is a factor of the usual speed of an overlay. ``palette`` is
    ``None`` while no palette is set. ``awtrix-linux`` reports a palette as a
    list of 16 hex colors, also if it was set by its name. ``blend`` is the
    switch for smooth changes between the colors of a palette.
    """

    speed: float | None = None
    palette: str | list[Any] | None = None
    blend: bool | None = None


class MoodlightState(ResponseModel):
    """The color and the brightness of the mood light.

    ``awtrix-linux`` reports the color as RGB, also if it was set as an HSV color
    or as a color temperature, which it does not report. While the light was on,
    ``DisplayState.brightness`` was the brightness of the light.
    """

    color: Color | None = None
    brightness: int | None = None


class DisplayState(ResponseModel):
    """Whether the display is on, and what is shown on it for all apps.

    ``power`` is the on and off switch of the display, and ``brightness`` the
    brightness in use, which can differ from the setting. ``overlay`` names the
    global weather overlay and is ``None`` without one. ``overlay_settings`` hold
    the speed, the palette and the blend switch for it; they are reported even
    without an overlay. ``moodlight`` is ``None`` while the mood light is off.
    """

    # Required, so that an unrelated answer never reads as a display that is off.
    power: bool
    brightness: int | None = None
    overlay: str | None = None
    overlay_settings: OverlaySettings | None = None
    moodlight: MoodlightState | None = None
