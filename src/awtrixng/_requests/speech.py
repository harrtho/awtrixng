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
