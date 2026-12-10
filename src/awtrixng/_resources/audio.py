"""The ``audio`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.audio import get_audio_state, get_stations
from awtrixng.models.audio import AudioState, RadioStation

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


class AudioStationsResource:
    """The radio stations of the clock. Use it as ``client.audio.stations``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def get(self) -> list[RadioStation]:
        """Return the radio stations of the clock, in the order that it lists them.

        The clock lists them in alphabetical order, whatever order they were set
        in (upstream documentation; also seen on ``awtrix-linux``). This needs
        the platform ``esp32s3``, ``tc002`` or ``linux``: an ``esp32`` (TC001)
        lacks the route, and ``UnsupportedFeatureError`` is raised before the
        request is sent. A radio is not needed (upstream documentation). That
        ``tc002`` and ``linux`` are on the list rests on a decision of the owner
        and on a probe of ``awtrix-linux``. The answer must hold a list of
        stations, otherwise ``InvalidResponseError`` is raised.
        """
        return self._client._send(get_stations())


class AudioResource:
    """The audio of the clock. Use it as ``client.audio``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client
        self.stations = AudioStationsResource(client)

    def state(self) -> AudioState:
        """Return the audio state: the radio, the apps, the alerts and the stations.

        This only reads. It is silent and plays nothing. It needs no feature of
        the clock. The upstream documentation says that it works on every
        platform and that an ESP32 reports zeros and an empty list of stations.
        Only ``awtrix-linux`` was seen answering it, and no ESP32 was.
        """
        return self._client._send(get_audio_state())


class AsyncAudioStationsResource:
    """The radio stations of the clock. Use it as ``client.audio.stations``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def get(self) -> list[RadioStation]:
        """Return the radio stations of the clock, in the order that it lists them.

        The clock lists them in alphabetical order, whatever order they were set
        in (upstream documentation; also seen on ``awtrix-linux``). This needs
        the platform ``esp32s3``, ``tc002`` or ``linux``: an ``esp32`` (TC001)
        lacks the route, and ``UnsupportedFeatureError`` is raised before the
        request is sent. A radio is not needed (upstream documentation). That
        ``tc002`` and ``linux`` are on the list rests on a decision of the owner
        and on a probe of ``awtrix-linux``. The answer must hold a list of
        stations, otherwise ``InvalidResponseError`` is raised.
        """
        return await self._client._send(get_stations())


class AsyncAudioResource:
    """The audio of the clock. Use it as ``client.audio``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client
        self.stations = AsyncAudioStationsResource(client)

    async def state(self) -> AudioState:
        """Return the audio state: the radio, the apps, the alerts and the stations.

        This only reads. It is silent and plays nothing. It needs no feature of
        the clock. The upstream documentation says that it works on every
        platform and that an ESP32 reports zeros and an empty list of stations.
        Only ``awtrix-linux`` was seen answering it, and no ESP32 was.
        """
        return await self._client._send(get_audio_state())
