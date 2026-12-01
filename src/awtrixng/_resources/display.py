"""The ``display`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.display import get_display, update_overlay, update_power
from awtrixng.models.base import UNSET, Unset
from awtrixng.models.display import DisplayState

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

    def set_overlay(self, overlay: str | Unset | None = UNSET) -> None:
        """Set or remove the global weather overlay, which all apps share.

        ``overlay`` is a name from ``device.capabilities().overlays``, also with
        capital letters. The clock checks it and raises ``InvalidValueError``,
        with the field ``overlay``, for a name that it does not know. Another
        overlay takes over the speed and the colors that are set. ``None`` and
        ``""`` remove the overlay and set both back to their defaults.

        ``ValueError`` is raised, and nothing is sent, for a call without an
        overlay and for a value that is neither a str nor ``None``.
        """
        self._client._send(update_overlay(overlay))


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

    async def set_overlay(self, overlay: str | Unset | None = UNSET) -> None:
        """Set or remove the global weather overlay, which all apps share.

        ``overlay`` is a name from ``device.capabilities().overlays``, also with
        capital letters. The clock checks it and raises ``InvalidValueError``,
        with the field ``overlay``, for a name that it does not know. Another
        overlay takes over the speed and the colors that are set. ``None`` and
        ``""`` remove the overlay and set both back to their defaults.

        ``ValueError`` is raised, and nothing is sent, for a call without an
        overlay and for a value that is neither a str nor ``None``.
        """
        await self._client._send(update_overlay(overlay))
