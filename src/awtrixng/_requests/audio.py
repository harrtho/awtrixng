"""Requests about the audio of the clock."""

from collections.abc import Mapping
from typing import Final

from awtrixng._requests.base import Operation, Requirement, model_parser, parse_ok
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


def _text_of(station: RadioStation, index: int, field: str) -> str:
    """Return the name or the URL of a station, or raise ``ValueError``.

    The messages name the index and the field, never the value, as a URL can
    hold a token.
    """
    value = getattr(station, field)
    if not isinstance(value, str):
        raise ValueError(f"stations[{index}].{field} must be text")  # noqa: TRY004
    # awtrix-linux accepts a control character and then answers with it unescaped,
    # which is no JSON, so the list could not be read until it was replaced.
    if any(ord(char) < 0x20 for char in value):
        raise ValueError(f"stations[{index}].{field} holds a control character")
    try:
        value.encode()
    except UnicodeEncodeError:
        # A lone surrogate cannot be written as UTF-8.
        raise ValueError(f"stations[{index}].{field} is not valid text") from None
    return value


def replace_stations(
    stations: list[RadioStation] | tuple[RadioStation, ...],
) -> Operation[None]:
    """Replace the WHOLE list of radio stations with ``stations``.

    ``stations`` is a list or a tuple of ``RadioStation``, and an empty one
    clears the list. Only the name and the URL are sent; unknown fields of a
    station are dropped.

    ``ValueError`` is raised for ``stations`` that is no list or tuple (a text,
    bytes and a mapping are refused), for an entry that is no ``RadioStation``,
    for a name or URL that is not text, and for one with a control character,
    which the clock would store and then answer with in a form that is not JSON.
    The messages name the index and the field, never the value. Everything else
    is left to the clock, which refuses it with ``InvalidValueError``: more than
    32 stations, a name of more than 24 characters or a URL of more than 255,
    a URL that is not ``http://`` or ``https://``, and a name that is used twice.
    """
    if not isinstance(stations, list | tuple):
        raise ValueError("stations must be a list or a tuple of RadioStation")  # noqa: TRY004
    entries: list[dict[str, str]] = []
    for index, station in enumerate(stations):
        if not isinstance(station, RadioStation):
            raise ValueError(f"stations[{index}] must be a RadioStation")  # noqa: TRY004
        entries.append(
            {
                "name": _text_of(station, index, "name"),
                "url": _text_of(station, index, "url"),
            }
        )
    return Operation(
        method="PUT",
        path=_STATIONS_PATH,
        json_body={"stations": entries},
        parse=parse_ok,
        requires=_STATIONS,
    )
