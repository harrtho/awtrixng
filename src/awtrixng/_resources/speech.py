"""The ``speech`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.speech import delete_speech_voice, get_speech_voice
from awtrixng.models.speech import SpeechVoice

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


class SpeechResource:
    """The speech voice of the clock. Use it as ``client.speech``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def voice(self) -> SpeechVoice:
        """Read the voice pack that the clock speaks with.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        were not seen on a TC002, and may still change.

        The answer is a ``SpeechVoice``: ``name`` is the name of the pack, or
        ``None`` if the clock has none, in which case only ``max_bytes`` is
        given by the upstream description, and ``max_bytes`` is the largest pack
        that the clock takes. ``language``, ``version``, ``size_bytes`` and
        ``uploaded`` tell about the pack. Nothing is changed and nothing is
        spoken.

        The platform of the clock must be ``tc002``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent, and a
        platform that is not known sends the request. No capability flag is
        asked for. The cached capabilities are used while they meet this, and
        are read again otherwise. By the upstream description the route exists
        only on a clock with a speaker, and the clock answers 404 without one,
        which raises ``NotFoundError``. A busy clock (503) is asked again.

        Seen on awtrix-linux in a plain container: the capabilities had no flag
        for the route, and a request to it was answered with 404 and the code
        ``notFound``. The answer is the upstream description and was not seen.
        Nothing was seen on a TC002.
        """
        return self._client._send(get_speech_voice())

    def delete_voice(self) -> SpeechVoice:
        """Remove the uploaded voice pack, so that the built-in one is used again.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        were not seen on a TC002, and may still change.

        The answer is the ``SpeechVoice`` that is in use after the delete. By
        the upstream description the clock removes the file of the uploaded
        pack and loads the built-in one, which speaks from the next speech
        on, and it answers 200 also when no pack was uploaded, so that the call
        can be repeated. The call speaks nothing. No confirmation is asked
        for. A clock that answers 500 (``ApiError``) could not remove the file.

        The platform of the clock must be ``tc002``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent, and a
        platform that is not known sends the request. The cached capabilities
        are used while they meet this, and are read again otherwise. By the
        upstream description the route exists only on a clock with a speaker,
        and the clock answers 404 without one, which raises ``NotFoundError``.
        A busy clock (503) is asked again.

        A plain awtrix-linux container answered 404 with the code ``notFound``
        to the route. The answer and the effects are the upstream description
        and were not seen. Nothing was seen on a TC002.
        """
        return self._client._send(delete_speech_voice())


class AsyncSpeechResource:
    """The speech voice of the clock. Use it as ``client.speech``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def voice(self) -> SpeechVoice:
        """Read the voice pack that the clock speaks with.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        were not seen on a TC002, and may still change.

        The answer is a ``SpeechVoice``: ``name`` is the name of the pack, or
        ``None`` if the clock has none, in which case only ``max_bytes`` is
        given by the upstream description, and ``max_bytes`` is the largest pack
        that the clock takes. ``language``, ``version``, ``size_bytes`` and
        ``uploaded`` tell about the pack. Nothing is changed and nothing is
        spoken.

        The platform of the clock must be ``tc002``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent, and a
        platform that is not known sends the request. No capability flag is
        asked for. The cached capabilities are used while they meet this, and
        are read again otherwise. By the upstream description the route exists
        only on a clock with a speaker, and the clock answers 404 without one,
        which raises ``NotFoundError``. A busy clock (503) is asked again.

        Seen on awtrix-linux in a plain container: the capabilities had no flag
        for the route, and a request to it was answered with 404 and the code
        ``notFound``. The answer is the upstream description and was not seen.
        Nothing was seen on a TC002.
        """
        return await self._client._send(get_speech_voice())

    async def delete_voice(self) -> SpeechVoice:
        """Remove the uploaded voice pack, so that the built-in one is used again.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        were not seen on a TC002, and may still change.

        The answer is the ``SpeechVoice`` that is in use after the delete. By
        the upstream description the clock removes the file of the uploaded
        pack and loads the built-in one, which speaks from the next speech
        on, and it answers 200 also when no pack was uploaded, so that the call
        can be repeated. The call speaks nothing. No confirmation is asked
        for. A clock that answers 500 (``ApiError``) could not remove the file.

        The platform of the clock must be ``tc002``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent, and a
        platform that is not known sends the request. The cached capabilities
        are used while they meet this, and are read again otherwise. By the
        upstream description the route exists only on a clock with a speaker,
        and the clock answers 404 without one, which raises ``NotFoundError``.
        A busy clock (503) is asked again.

        A plain awtrix-linux container answered 404 with the code ``notFound``
        to the route. The answer and the effects are the upstream description
        and were not seen. Nothing was seen on a TC002.
        """
        return await self._client._send(delete_speech_voice())
