"""The ``display`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.display import get_display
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
