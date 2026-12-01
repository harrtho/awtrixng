"""The ``device`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.device import get_state, get_version
from awtrixng.models.capabilities import Capabilities
from awtrixng.models.state import DeviceState

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


class DeviceResource:
    """The clock itself. Use it as ``client.device``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def state(self) -> DeviceState:
        """Return the state and the statistics of the clock."""
        return self._client._send(get_state())

    def version(self) -> str:
        """Return the version of the firmware."""
        return self._client._send(get_version())

    def capabilities(self, *, refresh: bool = False) -> Capabilities:
        """Return what the clock offers.

        The client reads this once and keeps it. With ``refresh=True`` it is read
        again.
        """
        # A copy, so that changes to it do not reach the cache of the client.
        return self._client._capabilities(refresh=refresh).model_copy(deep=True)


class AsyncDeviceResource:
    """The clock itself. Use it as ``client.device``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def state(self) -> DeviceState:
        """Return the state and the statistics of the clock."""
        return await self._client._send(get_state())

    async def version(self) -> str:
        """Return the version of the firmware."""
        return await self._client._send(get_version())

    async def capabilities(self, *, refresh: bool = False) -> Capabilities:
        """Return what the clock offers.

        The client reads this once and keeps it. With ``refresh=True`` it is read
        again.
        """
        capabilities = await self._client._capabilities(refresh=refresh)
        # A copy, so that changes to it do not reach the cache of the client.
        return capabilities.model_copy(deep=True)
