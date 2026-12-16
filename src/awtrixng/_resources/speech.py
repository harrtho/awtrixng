"""The ``speech`` methods of the clients."""

import os
from typing import TYPE_CHECKING, TypeAlias

from awtrixng._requests.speech import (
    delete_speech_voice,
    get_speech_voice,
    upload_speech_voice,
)
from awtrixng._resources.audio import _read_clip, _read_clip_async
from awtrixng.models.speech import SpeechVoice

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


# A str is always a path, never the content of a file.
SpeechSource: TypeAlias = str | os.PathLike[str] | bytes | bytearray | memoryview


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

    def upload_voice(self, source: SpeechSource) -> SpeechVoice:
        """Upload a voice pack, which the clock speaks with from the next speech on.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        were not seen on a TC002, and may still change.

        ``source`` is a path (``str`` or ``os.PathLike``) or the pack itself as
        ``bytes``, ``bytearray`` or ``memoryview``. A ``str`` is always a path,
        never the content. The answer is the ``SpeechVoice`` that describes
        the new pack. No confirmation is asked for: by the upstream description
        the pack replaces an uploaded one, and ``delete_voice`` brings the
        built-in one back. Nothing is spoken.

        ``ValueError`` is raised, before anything is sent, for a source of
        another type and for empty data. The messages never hold the path or the
        data. A file that is missing raises ``FileNotFoundError``, a directory
        ``IsADirectoryError``, and other problems of reading the file ``OSError``.
        A file is read for at most one byte more than 2 MiB, so a larger one is
        never read completely. The request body is built from the data in
        memory, so a pack read from a path or ``bytes`` is held twice, and a
        ``bytearray`` or ``memoryview`` three times, which is up to about 2 MiB
        in each copy. Nothing about the content is checked here. A body of more
        than 2 MiB, counted with its framing, raises ``PayloadTooLargeError``
        before it is sent; by the upstream description the clock takes at most
        ``max_bytes`` (2000000) bytes of a pack and answers 413 above the limit
        of a request of 2 MiB.

        By the upstream description the clock answers 400 with the code
        ``validationFailed`` and a message that says why, such as a pack that
        cannot be read or has no name or language, which raises
        ``BadRequestError``, 413 (``PayloadTooLargeError``) for a body that is too
        large, and 507 (``InsufficientStorageError``) when the pack does not fit
        in the storage of the clock. 500 (``ApiError``) means that the clock could
        not store it. A busy clock (503) is retried with the same bytes, and
        ``DeviceBusyError`` is raised if it stays so.

        A request that times out is never retried, and the pack may have been
        stored all the same: ``RequestTimeout`` can be raised for an upload that
        succeeded. The longer ``upload_timeout`` of the client applies.

        The platform of the clock must be ``tc002``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent, and a
        platform that is not known sends the request. The cached capabilities
        are used while they meet this, and are read again otherwise. By the
        upstream description the route exists only on a clock with a speaker,
        and the clock answers 404 without one, which raises ``NotFoundError``.

        A plain awtrix-linux container answered 404 with the code ``notFound`` to
        the route, also to a multipart request with a field ``voice``. The
        answers and the limits are the upstream description and were not seen.
        Nothing was seen on a TC002.
        """
        return self._client._send(upload_speech_voice(_read_clip(source)))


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

    async def upload_voice(self, source: SpeechSource) -> SpeechVoice:
        """Upload a voice pack, which the clock speaks with from the next speech on.

        EXPERIMENTAL: the route and its answer follow the upstream description,
        were not seen on a TC002, and may still change.

        ``source`` is a path (``str`` or ``os.PathLike``) or the pack itself as
        ``bytes``, ``bytearray`` or ``memoryview``. A ``str`` is always a path,
        never the content. The answer is the ``SpeechVoice`` that describes
        the new pack. No confirmation is asked for: by the upstream description
        the pack replaces an uploaded one, and ``delete_voice`` brings the
        built-in one back. Nothing is spoken.

        ``ValueError`` is raised, before anything is sent, for a source of
        another type and for empty data. The messages never hold the path or the
        data. A file that is missing raises ``FileNotFoundError``, a directory
        ``IsADirectoryError``, and other problems of reading the file ``OSError``.
        A file is read for at most one byte more than 2 MiB, so a larger one is
        never read completely. The request body is built from the data in
        memory, so a pack read from a path or ``bytes`` is held twice, and a
        ``bytearray`` or ``memoryview`` three times, which is up to about 2 MiB
        in each copy. Nothing about the content is checked here. A body of more
        than 2 MiB, counted with its framing, raises ``PayloadTooLargeError``
        before it is sent; by the upstream description the clock takes at most
        ``max_bytes`` (2000000) bytes of a pack and answers 413 above the limit
        of a request of 2 MiB.

        By the upstream description the clock answers 400 with the code
        ``validationFailed`` and a message that says why, such as a pack that
        cannot be read or has no name or language, which raises
        ``BadRequestError``, 413 (``PayloadTooLargeError``) for a body that is too
        large, and 507 (``InsufficientStorageError``) when the pack does not fit
        in the storage of the clock. 500 (``ApiError``) means that the clock could
        not store it. A busy clock (503) is retried with the same bytes, and
        ``DeviceBusyError`` is raised if it stays so.

        A request that times out is never retried, and the pack may have been
        stored all the same: ``RequestTimeout`` can be raised for an upload that
        succeeded. The longer ``upload_timeout`` of the client applies.

        The platform of the clock must be ``tc002``, otherwise
        ``UnsupportedFeatureError`` is raised before the request is sent, and a
        platform that is not known sends the request. The cached capabilities
        are used while they meet this, and are read again otherwise. By the
        upstream description the route exists only on a clock with a speaker,
        and the clock answers 404 without one, which raises ``NotFoundError``.

        A plain awtrix-linux container answered 404 with the code ``notFound`` to
        the route, also to a multipart request with a field ``voice``. The
        answers and the limits are the upstream description and were not seen.
        Nothing was seen on a TC002.
        """
        return await self._client._send(
            upload_speech_voice(await _read_clip_async(source))
        )
