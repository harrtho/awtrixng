"""Requests about the audio of the clock."""

from collections.abc import Mapping
from typing import Final

from awtrixng._requests.base import Operation, Requirement, model_parser
from awtrixng.models.audio import AudioState, RadioStation
from awtrixng.models.base import ResponseModel

_PATH: Final = "/api/v1/audio"
_STATIONS_PATH: Final = "/api/v1/audio/stations"

# The station routes need the platform esp32s3, tc002 or linux; the esp32 (TC001)
# lacks them. A radio is not needed for them (upstream documentation). That tc002
# and linux belong to the list rests on a decision of the owner and on a probe of
# awtrix-linux. This is a platform rule only, as the clock offers no flag for it.
_STATIONS: Final = Requirement(
    "the radio station list", platforms=frozenset({"esp32s3", "tc002", "linux"})
)


class _StationsAnswer(ResponseModel):
    # Required, so that an unrelated answer never reads as an empty list.
    stations: list[RadioStation]


def get_audio_state() -> Operation[AudioState]:
    """Read the audio state: the radio, the apps, the alerts and the stations."""
    return Operation(method="GET", path=_PATH, parse=model_parser(AudioState))


def _parse_stations(
    status: int, headers: Mapping[str, str], content: bytes
) -> list[RadioStation]:
    return _StationsAnswer.model_validate_json(content).stations


def get_stations() -> Operation[list[RadioStation]]:
    """Read the radio stations, in the order that the clock lists them.

    The upstream documentation says that this is alphabetical order, which was
    also seen on awtrix-linux.
    """
    return Operation(
        method="GET",
        path=_STATIONS_PATH,
        parse=_parse_stations,
        requires=_STATIONS,
    )
