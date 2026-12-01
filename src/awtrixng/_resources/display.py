"""The ``display`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.display import get_display, update_power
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
