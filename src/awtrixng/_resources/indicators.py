"""The ``indicators`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.indicators import clear_indicator

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


class IndicatorsResource:
    """The three indicators of the clock. Use it as ``client.indicators``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def clear(self, indicator: int) -> None:
        """Return an indicator to its blank state: dark, black and without effects.

        ``indicator`` is 1, 2 or 3. Any other value raises ``ValueError``.
        """
        self._client._send(clear_indicator(indicator))


class AsyncIndicatorsResource:
    """The three indicators of the clock. Use it as ``client.indicators``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def clear(self, indicator: int) -> None:
        """Return an indicator to its blank state: dark, black and without effects.

        ``indicator`` is 1, 2 or 3. Any other value raises ``ValueError``.
        """
        await self._client._send(clear_indicator(indicator))
