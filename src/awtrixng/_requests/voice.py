"""Requests about the voice assistant of the clock."""

from typing import Final

from awtrixng._requests.base import Operation, Requirement, model_parser
from awtrixng.models.voice import VoiceState

_PATH: Final = "/api/v1/voice"
# The route exists only where the capability flag voice is true, and no platform
# is named, as the flag tells whether the clock has it. By the upstream
# description the routes are those of the tc002, and awtrix-linux reports the flag
# only where it can listen and speak.
_STATE: Final = Requirement("the voice assistant state", flags=frozenset({"voice"}))


def get_voice() -> Operation[VoiceState]:
    """Read the state of the voice assistant of the clock.

    The request is a ``GET`` without a body, a query or a header of its own: by
    the upstream description it is the one route of the assistant that does not
    act like the web UI. The answer is read as a ``VoiceState``, whose errors
    show no value, as the settings name a home and its services. The clock must
    report the capability flag ``voice``, and no platform is named.
    """
    return Operation(
        method="GET",
        path=_PATH,
        parse=model_parser(VoiceState),
        requires=_STATE,
    )
