"""Requests about the audio of the clock."""

from typing import Final

from awtrixng._requests.base import Operation, model_parser
from awtrixng.models.audio import AudioState

_PATH: Final = "/api/v1/audio"


def get_audio_state() -> Operation[AudioState]:
    """Read the audio state: the radio, the apps, the alerts and the stations."""
    return Operation(method="GET", path=_PATH, parse=model_parser(AudioState))
