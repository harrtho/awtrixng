"""The ``voice`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.voice import get_voice, start_voice, update_voice
from awtrixng.models.voice import VoiceState, VoiceUpdate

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

    def update(self, update: VoiceUpdate) -> None:
        """Change the settings of the voice assistant of the clock.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        were not seen on a TC002, and may still change.

        ``update`` sets the fields to change, and the clock keeps the others.
        Nothing is returned: call ``state()`` afterwards to read what the clock
        holds. ``ValueError`` is raised before anything is sent for an
        ``update`` that is no ``VoiceUpdate``, that sets nothing, or that holds
        an invalid value; the messages name fields and types and show no value.
        The token of ``update`` is sent as text and is never part of an
        exception, a log or a representation. A body of more than 8192 bytes
        raises ``PayloadTooLargeError`` before it is sent.

        The route acts like the web UI of the clock, by the upstream description.
        The client must have been created with ``allow_web_ui_routes=True``,
        otherwise ``WebUiRoutesDisabledError`` is raised before anything is
        sent, also before the capabilities are read. The client then sends the
        marker header ``X-Awtrix-Voice`` with the value ``1`` and an ``Origin``
        header that names the clock, and only on this route and on ``start()``.
        The clock must report the capability flag ``voice``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. ``ForbiddenError`` with the code ``forbiddenOrigin``
        is raised if the clock does not take the headers, ``InvalidValueError``
        with the name of the field for a value that it refuses, and a busy clock
        (``serviceBusy``) is asked again.

        By the upstream description a new ``url`` that differs from the stored one
        in host, port or scheme needs the ``token`` in the same update, otherwise
        the clock answers 422 for the field ``token`` and saves nothing, and
        ``enabled`` and ``assistant`` can be set together, in which case
        ``assistant`` counts. A ``token`` cannot be empty here, as the clock would
        delete it: use ``clear_token=True``. The limits and the answers are the
        upstream description and were not seen. A plain awtrix-linux container
        did not report the flag ``voice``, and a request that was built by hand
        for the route, with the headers, was answered with 404 and the code
        ``notFound``. Nothing was seen on a TC002.
        """
        return self._client._send(update_voice(update))

    def start(self) -> None:
        """Start the voice assistant, as if the knob of the clock were held.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        were not seen on a TC002, and may still change.

        By the upstream description this starts Home Assistant Voice, or opens
        the app that ``assistant`` names, which hears ``on_assistant`` with the
        source ``"api"``. The call has effects on the clock: it can open the
        microphone and play sound. Nothing is returned. A ``ConflictError`` with
        the code ``voiceUnavailable`` is raised when nothing was started, such as
        while the assistant is off, not connected or busy, while an app records
        or plays, while the clock shows its start animation, installs an update
        or is in setup mode. It is not asked again.

        The route acts like the web UI of the clock, by the upstream description.
        The client must have been created with ``allow_web_ui_routes=True``,
        otherwise ``WebUiRoutesDisabledError`` is raised before anything is
        sent, also before the capabilities are read. The client then sends the
        marker header ``X-Awtrix-Voice`` with the value ``1`` and an ``Origin``
        header that names the clock, and only on this route and on ``update()``.
        The clock must report the capability flag ``voice``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. ``ForbiddenError`` with the code ``forbiddenOrigin``
        is raised if the clock does not take the headers, and a busy clock
        (``serviceBusy``) is asked again.

        The answers are the upstream description and were not seen. A plain
        awtrix-linux container did not report the flag ``voice``, and a request
        that was built by hand for the route, with the headers, was answered with
        404 and the code ``notFound``. Nothing was seen on a TC002.
        """
        return self._client._send(start_voice())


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

    async def update(self, update: VoiceUpdate) -> None:
        """Change the settings of the voice assistant of the clock.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        were not seen on a TC002, and may still change.

        ``update`` sets the fields to change, and the clock keeps the others.
        Nothing is returned: call ``state()`` afterwards to read what the clock
        holds. ``ValueError`` is raised before anything is sent for an
        ``update`` that is no ``VoiceUpdate``, that sets nothing, or that holds
        an invalid value; the messages name fields and types and show no value.
        The token of ``update`` is sent as text and is never part of an
        exception, a log or a representation. A body of more than 8192 bytes
        raises ``PayloadTooLargeError`` before it is sent.

        The route acts like the web UI of the clock, by the upstream description.
        The client must have been created with ``allow_web_ui_routes=True``,
        otherwise ``WebUiRoutesDisabledError`` is raised before anything is
        sent, also before the capabilities are read. The client then sends the
        marker header ``X-Awtrix-Voice`` with the value ``1`` and an ``Origin``
        header that names the clock, and only on this route and on ``start()``.
        The clock must report the capability flag ``voice``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. ``ForbiddenError`` with the code ``forbiddenOrigin``
        is raised if the clock does not take the headers, ``InvalidValueError``
        with the name of the field for a value that it refuses, and a busy clock
        (``serviceBusy``) is asked again.

        By the upstream description a new ``url`` that differs from the stored one
        in host, port or scheme needs the ``token`` in the same update, otherwise
        the clock answers 422 for the field ``token`` and saves nothing, and
        ``enabled`` and ``assistant`` can be set together, in which case
        ``assistant`` counts. A ``token`` cannot be empty here, as the clock would
        delete it: use ``clear_token=True``. The limits and the answers are the
        upstream description and were not seen. A plain awtrix-linux container
        did not report the flag ``voice``, and a request that was built by hand
        for the route, with the headers, was answered with 404 and the code
        ``notFound``. Nothing was seen on a TC002.
        """
        return await self._client._send(update_voice(update))

    async def start(self) -> None:
        """Start the voice assistant, as if the knob of the clock were held.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        were not seen on a TC002, and may still change.

        By the upstream description this starts Home Assistant Voice, or opens
        the app that ``assistant`` names, which hears ``on_assistant`` with the
        source ``"api"``. The call has effects on the clock: it can open the
        microphone and play sound. Nothing is returned. A ``ConflictError`` with
        the code ``voiceUnavailable`` is raised when nothing was started, such as
        while the assistant is off, not connected or busy, while an app records
        or plays, while the clock shows its start animation, installs an update
        or is in setup mode. It is not asked again.

        The route acts like the web UI of the clock, by the upstream description.
        The client must have been created with ``allow_web_ui_routes=True``,
        otherwise ``WebUiRoutesDisabledError`` is raised before anything is
        sent, also before the capabilities are read. The client then sends the
        marker header ``X-Awtrix-Voice`` with the value ``1`` and an ``Origin``
        header that names the clock, and only on this route and on ``update()``.
        The clock must report the capability flag ``voice``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent. No
        platform is named. ``ForbiddenError`` with the code ``forbiddenOrigin``
        is raised if the clock does not take the headers, and a busy clock
        (``serviceBusy``) is asked again.

        The answers are the upstream description and were not seen. A plain
        awtrix-linux container did not report the flag ``voice``, and a request
        that was built by hand for the route, with the headers, was answered with
        404 and the code ``notFound``. Nothing was seen on a TC002.
        """
        return await self._client._send(start_voice())
