"""Requests about the speech voice of the clock."""

from typing import Final

from awtrixng._requests.base import Operation, Requirement, model_parser
from awtrixng.models.speech import SpeechVoice

_PATH: Final = "/api/v1/speech/voice"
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
