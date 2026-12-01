"""The ``display`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.display import (
    delete_moodlight,
    get_display,
    update_overlay,
    update_power,
)
from awtrixng.models.base import UNSET, Unset
from awtrixng.models.display import DisplayState
from awtrixng.models.palette import PaletteValue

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
        argument takes. Every str is a name, also ``"fff"``, and each item is one
        color: ``(255, 0, 0)`` stands for three packed colors, while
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
        valid colors.
        """
        self._client._send(
            update_overlay(overlay, speed=speed, palette=palette, blend=blend)
        )

    def clear_moodlight(self) -> None:
        """Switch the mood light off.

        The call also succeeds while the light is off. It does not reset the color
        and the brightness of the light: switched on again, the light takes them
        for whatever is not given. This was observed on ``awtrix-linux``; no
        other platform has been checked.
        """
        self._client._send(delete_moodlight())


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
        argument takes. Every str is a name, also ``"fff"``, and each item is one
        color: ``(255, 0, 0)`` stands for three packed colors, while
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
        valid colors.
        """
        await self._client._send(
            update_overlay(overlay, speed=speed, palette=palette, blend=blend)
        )

    async def clear_moodlight(self) -> None:
        """Switch the mood light off.

        The call also succeeds while the light is off. It does not reset the color
        and the brightness of the light: switched on again, the light takes them
        for whatever is not given. This was observed on ``awtrix-linux``; no
        other platform has been checked.
        """
        await self._client._send(delete_moodlight())
