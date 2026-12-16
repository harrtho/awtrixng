"""The ``voice`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.voice import get_voice
from awtrixng.models.voice import VoiceState

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


class VoiceResource:
    """The voice assistant of the clock. Use it as ``client.voice``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def state(self) -> VoiceState:
        """Read the state of the voice assistant of the clock.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        were not seen on a TC002, and may still change.

        The answer is a ``VoiceState``: ``config`` holds the settings, and
        ``state``, ``error``, ``last_error``, the two flags of the wake word, the
        installed apps that can answer and the pipelines of Home Assistant tell
        whether the assistant is ready. The access token is never part of it,
        only ``config.token_set``. The settings name a home and its services,
        so an answer that cannot be read raises ``InvalidResponseError`` with a
        message that shows no value, and ``repr`` of the answer leaves the
        address, the pipeline, the device, the assistant, the apps and the
        pipelines out.

        The clock must report the capability flag ``voice``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. The capabilities are read once and cached.
        ``AuthenticationError`` is raised for a wrong login, and a busy clock
        (503) is asked again. This is the one route of the assistant that
        needs no ``allow_web_ui_routes``.

        Seen on awtrix-linux 1.3.0 in a plain container: the capabilities had
        no flag ``voice``, and a request to the route was answered with 404 and
        the code ``notFound``. The state, the settings and the codes of the
        errors are the upstream description and were not seen. Nothing was seen
        on a TC002.
        """
        return self._client._send(get_voice())


class AsyncVoiceResource:
    """The voice assistant of the clock. Use it as ``client.voice``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def state(self) -> VoiceState:
        """Read the state of the voice assistant of the clock.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        were not seen on a TC002, and may still change.

        The answer is a ``VoiceState``: ``config`` holds the settings, and
        ``state``, ``error``, ``last_error``, the two flags of the wake word, the
        installed apps that can answer and the pipelines of Home Assistant tell
        whether the assistant is ready. The access token is never part of it,
        only ``config.token_set``. The settings name a home and its services,
        so an answer that cannot be read raises ``InvalidResponseError`` with a
        message that shows no value, and ``repr`` of the answer leaves the
        address, the pipeline, the device, the assistant, the apps and the
        pipelines out.

        The clock must report the capability flag ``voice``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. The capabilities are read once and cached.
        ``AuthenticationError`` is raised for a wrong login, and a busy clock
        (503) is asked again. This is the one route of the assistant that
        needs no ``allow_web_ui_routes``.

        Seen on awtrix-linux 1.3.0 in a plain container: the capabilities had
        no flag ``voice``, and a request to the route was answered with 404 and
        the code ``notFound``. The state, the settings and the codes of the
        errors are the upstream description and were not seen. Nothing was seen
        on a TC002.
        """
        return await self._client._send(get_voice())
