"""Requests about the speech voice of the clock."""

from typing import Final

from awtrixng._requests.base import FilePart, Operation, Requirement, model_parser
from awtrixng._requests.limits import LARGE_LIMIT
from awtrixng.models.speech import SpeechVoice

_PATH: Final = "/api/v1/speech/voice"
# The field and the file name that the clock is sent. By the upstream description
# the handler takes the first part of the form whose file name is not empty, so
# the name of the field does not matter to it; the name of the file is a label.
_FIELD: Final = "voice"
_FILENAME: Final = "voice.atts"
_CONTENT_TYPE: Final = "application/octet-stream"
# By the upstream description the route belongs to the tc002 only, and it exists
# only on a clock with a speaker, which the capabilities do not tell: the clock
# answers 404 without one. No flag is named, as the clock reports none for it. A
# platform that is not known sends the request.
_VOICE: Final = Requirement("a speech voice", platforms=frozenset({"tc002"}))


def get_speech_voice() -> Operation[SpeechVoice]:
    """Read the voice pack that the clock speaks with.

    The request is a ``GET`` without a body or a query. The answer is read as a
    ``SpeechVoice``. By the upstream description the clock answers it only if it
    has a speaker, otherwise 404, and the platform must be ``tc002``: no other
    platform sends the request.
    """
    return Operation(
        method="GET",
        path=_PATH,
        parse=model_parser(SpeechVoice),
        requires=_VOICE,
    )


def upload_speech_voice(data: bytes | bytearray | memoryview) -> Operation[SpeechVoice]:
    """Upload ``data`` as the voice pack that the clock speaks with.

    The body is multipart, with one file in the field ``voice`` that is called
    ``voice.atts`` and has the type ``application/octet-stream``, built in memory:
    while it is sent, ``bytes`` are held twice and ``bytearray`` and ``memoryview``
    data three times, as they are copied first. By the upstream description the
    clock takes the body as multipart or raw. The answer is read as the
    ``SpeechVoice`` that describes the new pack.

    ``ValueError`` is raised for ``data`` that is no ``bytes``, ``bytearray`` or
    ``memoryview``, for a ``memoryview`` that is not one-dimensional and for empty
    data; the messages never hold the data. Nothing
    about the content is checked here, and the size is not checked against the
    limit that the clock reports (``max_bytes``): the clock refuses a pack that
    it cannot read with 400, and one that is too large with 413. A body of more
    than 2 MiB, counted with its framing, is refused before it is sent, as the
    upstream description gives that as the limit of a request. The platform must
    be ``tc002``, as for ``get_speech_voice``.
    """
    if not isinstance(data, bytes | bytearray | memoryview):
        raise ValueError(  # noqa: TRY004
            f"data must be bytes, not {type(data).__name__}"
        )
    if isinstance(data, memoryview) and data.ndim != 1:
        raise ValueError("data must be a one-dimensional buffer")
    if not len(data):
        raise ValueError("a voice pack needs data")
    return Operation(
        method="POST",
        path=_PATH,
        files=(FilePart(_FIELD, _FILENAME, bytes(data), _CONTENT_TYPE),),
        parse=model_parser(SpeechVoice),
        requires=_VOICE,
        body_limit=LARGE_LIMIT,
    )


def delete_speech_voice() -> Operation[SpeechVoice]:
    """Remove the uploaded voice pack, so that the built-in one is used again.

    The request is a ``DELETE`` without a body or a query, and the answer is
    read as a ``SpeechVoice`` that describes the voice that is in use after
    the delete. By the upstream description the clock removes the file of the
    uploaded pack, loads the built-in pack, and also answers 200 if no pack was
    uploaded, so that the request can be repeated. The platform must be
    ``tc002``, as for ``get_speech_voice``.
    """
    return Operation(
        method="DELETE",
        path=_PATH,
        parse=model_parser(SpeechVoice),
        requires=_VOICE,
    )
