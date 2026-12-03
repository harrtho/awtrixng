"""The ``display`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.display import (
    delete_moodlight,
    get_display,
    get_screen,
    update_moodlight,
    update_overlay,
    update_power,
)
from awtrixng.models.base import UNSET, Unset
from awtrixng.models.colors import ColorValue
from awtrixng.models.display import DisplayState
from awtrixng.models.palette import PaletteValue
from awtrixng.models.screen import Screen

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


class DisplayResource:
    """The display of the clock. Use it as ``client.display``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def state(self) -> DisplayState:
        """Return the state of the display.

        It holds the power switch, the brightness in use, the global overlay with
        its settings and the mood light.
        """
        return self._client._send(get_display())

    def on(self) -> None:
        """Switch the display on."""
        self._client._send(update_power(True))

    def off(self) -> None:
        """Switch the display off.

        The clock still takes requests while its display is off.
        """
        self._client._send(update_power(False))

    def set_overlay(
        self,
        overlay: str | Unset | None = UNSET,
        *,
        speed: float | Unset = UNSET,
        palette: PaletteValue | Unset | None = UNSET,
        blend: bool | Unset = UNSET,
    ) -> None:
        """Set or remove the global weather overlay, which all apps share.

        What you leave out is not sent. At least one of ``overlay``, ``speed``,
        ``palette`` and ``blend`` is required.

        ``overlay`` is a name from ``device.capabilities().overlays``, also with
        capital letters. The clock checks it and raises ``InvalidValueError``,
        with the field ``overlay``, for a name that it does not know. ``None``
        and ``""`` remove the overlay.

        ``speed``, ``palette`` and ``blend`` are the settings of the overlay,
        and a call that passes any of them replaces them all: omitted values go
        back to their defaults, which are a speed of 1, no palette and ``blend``
        on. A call with only an overlay name keeps the settings, also for
        another overlay. A call that removes the overlay without passing a
        setting resets them. Settings can also be passed while removing the
        overlay, or while there is none; the clock keeps them for the next one.

        The behavior of the settings in the paragraph above was observed on
        ``awtrix-linux``; no other platform has been checked.

        ``speed`` is a factor from 0.1 to 10 of the usual speed of an overlay.
        Other values are refused here, as the clock would silently change them to
        0.1 or 10. ``blend`` is about smooth changes between the colors of a
        palette, and is not refused without one.

        ``palette`` takes a name, either one from
        ``device.capabilities().palettes`` or that of a file that was uploaded as
        a palette, or a list or tuple of colors in the forms that a color
        argument takes, or of ``PaletteStop``, which put each color at a
        position from 0 to 100. Every str is a name, also ``"fff"``, and each
        item is one color: ``(255, 0, 0)`` stands for three packed colors, while
        ``[(255, 0, 0)]`` is red. ``None`` and ``""`` leave the overlay without a
        palette. The clock refuses an unknown name with ``InvalidValueError`` and
        the field ``overlaySettings.palette``. ``awtrix-linux`` refused an empty
        list and more than 16 colors in the same way; no other platform has been
        checked. A palette that ``awtrix-linux`` reports in ``state()`` can be
        passed back.

        ``ValueError`` is raised, and nothing is sent, for a call with none of
        the four, an ``overlay`` of another type than str or ``None``, a
        ``speed`` other than a number from 0.1 to 10, a ``blend`` other than a
        bool, and a ``palette`` other than ``None``, a str or a list or tuple of
        valid colors or of ``PaletteStop``, and for a list that holds both.
        """
        self._client._send(
            update_overlay(overlay, speed=speed, palette=palette, blend=blend)
        )

    def set_moodlight(
        self,
        *,
        color: ColorValue | None = None,
        kelvin: int | None = None,
        brightness: int | None = None,
    ) -> None:
        """Switch the mood light on, or change it while it is on.

        The mood light makes the display a lamp: every pixel has the same color,
        and neither apps nor notifications nor indicators are seen. The light
        does not stop the time of a notification: one whose duration ends while
        the light is on is not shown afterwards. ``color``, ``kelvin`` and
        ``brightness`` describe the light, and at least one of them is required.
        Each of them is ``None`` by default, which means that it is not sent:
        unlike in ``set_overlay`` and ``indicators.set``, ``None`` removes
        nothing.

        The clock remembers the color and the brightness, so what you do not pass
        is taken from last time, also after ``clear_moodlight()``. A color that
        was never given is white, and a brightness that was never given is 120. A
        restart of the program switched the light off and brought back these two
        defaults.

        ``color`` takes the forms that a color argument can have. ``state()``
        reports it as RGB, also if it was given as an HSV color. Black is a color
        like the others: it does not switch the light off.

        ``kelvin`` is a color temperature, an int from 1000 to 40000. The clock
        turns it into a color, which takes the place of the earlier one and is
        what ``state()`` reports: reddish at the low end and bluish at the high
        end. Other numbers are refused here, as the clock would silently use a
        different temperature: the nearest end of the range, or the low one for
        a number beyond signed 32 bits. Pass ``color`` or ``kelvin``, not both:
        the clock would ignore the color.

        ``brightness`` is an int from 0 to 255. Other numbers are refused here,
        as the clock would not refuse them but store a different one, such as 0
        for 256 and 255 for -1. A brightness of 0 does not switch the light off.

        The call changes neither the power switch nor the global overlay. While
        the display is off, the clock takes the call, and the light is seen once
        ``on()`` switches the display on. Switching the display off and on keeps
        the light. The overlay can be changed while the light is on, but it was
        not drawn over the light.

        What is said here about the clock was observed on ``awtrix-linux``; no
        other platform has been checked.

        ``ValueError`` is raised, and nothing is sent, for a call with none of
        the three, ``color`` together with ``kelvin``, an invalid color, a
        ``kelvin`` other than an int from 1000 to 40000 and a ``brightness``
        other than an int from 0 to 255.
        """
        self._client._send(
            update_moodlight(color=color, kelvin=kelvin, brightness=brightness)
        )

    def clear_moodlight(self) -> None:
        """Switch the mood light off.

        The call also succeeds while the light is off. It does not reset the color
        and the brightness of the light: switched on again, the light takes them
        for whatever is not given. This was observed on ``awtrix-linux``; no
        other platform has been checked.
        """
        self._client._send(delete_moodlight())

    def screen(self) -> Screen:
        """Return the picture that the display shows now.

        The answer is a ``Screen``: the width and the height of the display and
        one packed ``0xRRGGBB`` number for each pixel. The top row comes first and
        each row runs from left to right, so that the pixel in column ``x`` of
        row ``y`` is at index ``y * width + x``. ``Screen.pixel()``, ``rows()``
        and ``to_png()`` turn them into colors and an image file. Black is 0.

        The call only reads, as far as was checked: on ``awtrix-linux``, a TC001
        and a TC002. The picture is whatever the clock
        is drawing at that moment, so two captures can differ.

        What was observed, on ``awtrix-linux`` unless another clock is named. The
        numbers do not depend on the brightness: full white was read while the
        brightness was below 255 on a TC001 and a TC002, both with firmware
        1.3.0, and a mood light kept its color at every brightness. While the
        display is off, the picture is answered but turns black after a
        moment, and takes a moment to come back after ``on()``. While the mood
        light is on, every pixel has its color, and neither overlay nor indicators
        nor notifications are seen. Width, height and count agreed with the
        capabilities there and on both clocks.

        ``InvalidResponseError`` is raised for an answer that lacks a field, whose
        pixel count is not ``width * height``, or that holds a pixel that is not
        an int from 0 to 0xFFFFFF. Nothing is repaired.
        """
        return self._client._send(get_screen())


class AsyncDisplayResource:
    """The display of the clock. Use it as ``client.display``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def state(self) -> DisplayState:
        """Return the state of the display.

        It holds the power switch, the brightness in use, the global overlay with
        its settings and the mood light.
        """
        return await self._client._send(get_display())

    async def on(self) -> None:
        """Switch the display on."""
        await self._client._send(update_power(True))

    async def off(self) -> None:
        """Switch the display off.

        The clock still takes requests while its display is off.
        """
        await self._client._send(update_power(False))

    async def set_overlay(
        self,
        overlay: str | Unset | None = UNSET,
        *,
        speed: float | Unset = UNSET,
        palette: PaletteValue | Unset | None = UNSET,
        blend: bool | Unset = UNSET,
    ) -> None:
        """Set or remove the global weather overlay, which all apps share.

        What you leave out is not sent. At least one of ``overlay``, ``speed``,
        ``palette`` and ``blend`` is required.

        ``overlay`` is a name from ``device.capabilities().overlays``, also with
        capital letters. The clock checks it and raises ``InvalidValueError``,
        with the field ``overlay``, for a name that it does not know. ``None``
        and ``""`` remove the overlay.

        ``speed``, ``palette`` and ``blend`` are the settings of the overlay,
        and a call that passes any of them replaces them all: omitted values go
        back to their defaults, which are a speed of 1, no palette and ``blend``
        on. A call with only an overlay name keeps the settings, also for
        another overlay. A call that removes the overlay without passing a
        setting resets them. Settings can also be passed while removing the
        overlay, or while there is none; the clock keeps them for the next one.

        The behavior of the settings in the paragraph above was observed on
        ``awtrix-linux``; no other platform has been checked.

        ``speed`` is a factor from 0.1 to 10 of the usual speed of an overlay.
        Other values are refused here, as the clock would silently change them to
        0.1 or 10. ``blend`` is about smooth changes between the colors of a
        palette, and is not refused without one.

        ``palette`` takes a name, either one from
        ``device.capabilities().palettes`` or that of a file that was uploaded as
        a palette, or a list or tuple of colors in the forms that a color
        argument takes, or of ``PaletteStop``, which put each color at a
        position from 0 to 100. Every str is a name, also ``"fff"``, and each
        item is one color: ``(255, 0, 0)`` stands for three packed colors, while
        ``[(255, 0, 0)]`` is red. ``None`` and ``""`` leave the overlay without a
        palette. The clock refuses an unknown name with ``InvalidValueError`` and
        the field ``overlaySettings.palette``. ``awtrix-linux`` refused an empty
        list and more than 16 colors in the same way; no other platform has been
        checked. A palette that ``awtrix-linux`` reports in ``state()`` can be
        passed back.

        ``ValueError`` is raised, and nothing is sent, for a call with none of
        the four, an ``overlay`` of another type than str or ``None``, a
        ``speed`` other than a number from 0.1 to 10, a ``blend`` other than a
        bool, and a ``palette`` other than ``None``, a str or a list or tuple of
        valid colors or of ``PaletteStop``, and for a list that holds both.
        """
        await self._client._send(
            update_overlay(overlay, speed=speed, palette=palette, blend=blend)
        )

    async def set_moodlight(
        self,
        *,
        color: ColorValue | None = None,
        kelvin: int | None = None,
        brightness: int | None = None,
    ) -> None:
        """Switch the mood light on, or change it while it is on.

        The mood light makes the display a lamp: every pixel has the same color,
        and neither apps nor notifications nor indicators are seen. The light
        does not stop the time of a notification: one whose duration ends while
        the light is on is not shown afterwards. ``color``, ``kelvin`` and
        ``brightness`` describe the light, and at least one of them is required.
        Each of them is ``None`` by default, which means that it is not sent:
        unlike in ``set_overlay`` and ``indicators.set``, ``None`` removes
        nothing.

        The clock remembers the color and the brightness, so what you do not pass
        is taken from last time, also after ``clear_moodlight()``. A color that
        was never given is white, and a brightness that was never given is 120. A
        restart of the program switched the light off and brought back these two
        defaults.

        ``color`` takes the forms that a color argument can have. ``state()``
        reports it as RGB, also if it was given as an HSV color. Black is a color
        like the others: it does not switch the light off.

        ``kelvin`` is a color temperature, an int from 1000 to 40000. The clock
        turns it into a color, which takes the place of the earlier one and is
        what ``state()`` reports: reddish at the low end and bluish at the high
        end. Other numbers are refused here, as the clock would silently use a
        different temperature: the nearest end of the range, or the low one for
        a number beyond signed 32 bits. Pass ``color`` or ``kelvin``, not both:
        the clock would ignore the color.

        ``brightness`` is an int from 0 to 255. Other numbers are refused here,
        as the clock would not refuse them but store a different one, such as 0
        for 256 and 255 for -1. A brightness of 0 does not switch the light off.

        The call changes neither the power switch nor the global overlay. While
        the display is off, the clock takes the call, and the light is seen once
        ``on()`` switches the display on. Switching the display off and on keeps
        the light. The overlay can be changed while the light is on, but it was
        not drawn over the light.

        What is said here about the clock was observed on ``awtrix-linux``; no
        other platform has been checked.

        ``ValueError`` is raised, and nothing is sent, for a call with none of
        the three, ``color`` together with ``kelvin``, an invalid color, a
        ``kelvin`` other than an int from 1000 to 40000 and a ``brightness``
        other than an int from 0 to 255.
        """
        await self._client._send(
            update_moodlight(color=color, kelvin=kelvin, brightness=brightness)
        )

    async def clear_moodlight(self) -> None:
        """Switch the mood light off.

        The call also succeeds while the light is off. It does not reset the color
        and the brightness of the light: switched on again, the light takes them
        for whatever is not given. This was observed on ``awtrix-linux``; no
        other platform has been checked.
        """
        await self._client._send(delete_moodlight())

    async def screen(self) -> Screen:
        """Return the picture that the display shows now.

        The answer is a ``Screen``: the width and the height of the display and
        one packed ``0xRRGGBB`` number for each pixel. The top row comes first and
        each row runs from left to right, so that the pixel in column ``x`` of
        row ``y`` is at index ``y * width + x``. ``Screen.pixel()``, ``rows()``
        and ``to_png()`` turn them into colors and an image file. Black is 0.

        The call only reads, as far as was checked: on ``awtrix-linux``, a TC001
        and a TC002. The picture is whatever the clock
        is drawing at that moment, so two captures can differ. The numbers are
        the colors before the brightness is applied: pixels of full white were
        read at a brightness below 255 on two clocks, a TC001 and a TC002, both on
        firmware 1.3.0. Once the display has been switched off the picture turns
        black after a moment, and is still answered; it takes a moment to return
        after ``on()``. While the mood light is on, every pixel has its color,
        whatever its brightness, and neither overlay nor indicators nor
        notifications show. The count of the pixels and the size matched the
        capabilities on ``awtrix-linux`` and on both clocks.

        ``InvalidResponseError`` is raised for an answer that lacks a field, whose
        pixel count is not ``width * height``, or that holds a pixel that is not
        an int from 0 to 0xFFFFFF. Nothing is repaired.
        """
        return await self._client._send(get_screen())
