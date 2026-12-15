"""Requests about the audio of the clock."""

from collections.abc import Mapping
from typing import Final, Literal

from awtrixng._requests.base import (
    BodyLimit,
    FilePart,
    Operation,
    RawContent,
    Requirement,
    model_parser,
    parse_ok,
    quote_segment,
)
from awtrixng._requests.limits import LARGE_LIMIT
from awtrixng.exceptions import AwtrixError, InvalidResponseError
from awtrixng.models.audio import AudioState, MelodyList, Mp3List, RadioStation
from awtrixng.models.base import ResponseModel
from awtrixng.models.names import _check_melody_name, _check_mp3_name
from awtrixng.models.sound import SoundInput, _sound_to_wire

_PATH: Final = "/api/v1/audio"
_PLAY_PATH: Final = "/api/v1/audio/play"
_STOP_PATH: Final = "/api/v1/audio/stop"
_STOP_GROUPS: Final = ("alert", "app", "radio")
_STATIONS_PATH: Final = "/api/v1/audio/stations"
_MELODIES_PATH: Final = "/api/v1/audio/melodies"
_MP3_PATH: Final = "/api/v1/audio/mp3"
_MP3_RENAME_PATH: Final = "/api/v1/audio/mp3/rename"
_MP3_FIELD: Final = "file"
_MP3_CONTENT_TYPE: Final = "audio/mpeg"
_CLIP_PATH: Final = "/api/v1/audio/clip"
_WAV_TYPE: Final = "audio/wav"
_UNKNOWN_TYPE: Final = "application/octet-stream"
# A new melody is answered with 201 and a replaced one with 200.
_SAVED_NEW: Final = 201
_SAVED_REPLACED: Final = 200

# The station routes need the platform esp32s3, tc002 or linux; the esp32 (TC001)
# lacks them. A radio is not needed for them (upstream documentation). That tc002
# and linux belong to the list rests on a decision of the owner and on a probe of
# awtrix-linux. This is a platform rule only, as the clock offers no flag for it.
_STATIONS: Final = Requirement(
    "the radio station list", platforms=frozenset({"esp32s3", "tc002", "linux"})
)

# The clip route needs the capability flag audio.clip, which the clock reports;
# no platform is named, as the flag says whether the clock can play a clip.
_CLIP: Final = Requirement("an audio clip", flags=frozenset({"audio.clip"}))


class _StationsAnswer(ResponseModel):
    # Required, so that an unrelated answer never reads as an empty list.
    stations: list[RadioStation]


def detect_clip_type(data: bytes | bytearray | memoryview) -> str:
    """Return the content type that the first bytes of a clip stand for.

    A WAV file starts with ``RIFF``, four bytes of size and ``WAVE``. An MP3 file
    starts with an ID3 tag (``ID3``) or with the sync of a frame: a byte of 0xFF
    and a second one with its top three bits set. Anything else is
    ``application/octet-stream``, and the clock decides what to do with it. Only
    the first 12 bytes are inspected (``data`` is a bytes-like object of single
    byte items), and nothing else about the data is checked.
    """
    head = bytes(data[:12])
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return _WAV_TYPE
    if head[:3] == b"ID3" or (
        len(head) >= 2 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0
    ):
        return _MP3_CONTENT_TYPE
    return _UNKNOWN_TYPE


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


def play_sound(sound: SoundInput) -> Operation[None]:
    """Play ``sound`` as an alert. This makes a noise on a real clock.

    ``sound`` is the name of a stored sound, a ``Sound`` or a list of one to four
    of them, as for the sound of a notification. ``None``, an empty text and
    anything that is no sound are refused with ``ValueError``, as the clock
    answers them with 422 and a play of nothing is a mistake. The list is checked
    again, and copied, when the request is built. The messages never hold the
    value. Everything else is left to the clock.
    """
    if sound is None or (isinstance(sound, str) and not sound):
        raise ValueError("a sound to play is needed")
    return Operation(
        method="POST",
        path=_PLAY_PATH,
        json_body=_sound_to_wire(sound),
        parse=parse_ok,
    )


def play_clip(data: bytes | bytearray | memoryview) -> Operation[None]:
    """Play ``data``, a WAV or MP3 recording, once as an alert on the clock.

    This makes a noise on a real clock. The body is the recording itself, sent
    as ``audio/wav`` or ``audio/mpeg`` by its first bytes, see
    ``detect_clip_type``, and as ``application/octet-stream`` if they are neither;
    the clock then decides, and answers 422 for what it cannot play. Nothing else
    about the content is checked here. A body of more than 2 MiB is refused before
    it is sent, and a clock that has no clip playback needs the flag
    ``audio.clip``. ``ValueError`` is raised for ``data`` that is no ``bytes``,
    ``bytearray`` or ``memoryview`` and for empty data; the messages never hold
    the data.
    """
    if not isinstance(data, bytes | bytearray | memoryview):
        raise ValueError(  # noqa: TRY004
            f"data must be bytes, not {type(data).__name__}"
        )
    if not len(data):
        raise ValueError("a clip needs data")
    return Operation(
        method="POST",
        path=_CLIP_PATH,
        content=RawContent(bytes(data), detect_clip_type(data)),
        parse=parse_ok,
        requires=_CLIP,
        body_limit=LARGE_LIMIT,
    )


def stop_audio(
    group: Literal["alert", "app", "radio"] | None = None,
) -> Operation[None]:
    """Stop what is playing: one ``group``, or everything if it is ``None``.

    ``ValueError`` is raised for any other ``group``. The body is always a JSON
    object, ``{}`` for everything, never an empty body.
    """
    if group is None:
        body: dict[str, str] = {}
    elif isinstance(group, str) and group in _STOP_GROUPS:
        body = {"group": group}
    else:
        raise ValueError("group must be 'alert', 'app', 'radio' or None")
    return Operation(method="POST", path=_STOP_PATH, json_body=body, parse=parse_ok)


def list_melodies() -> Operation[MelodyList]:
    """Read the stored melodies, with their text, and the storage that is used.

    The answer must hold a list of melodies, otherwise ``InvalidResponseError``
    is raised. Nothing is played.
    """
    return Operation(method="GET", path=_MELODIES_PATH, parse=model_parser(MelodyList))


def _melody_path(name: str) -> str:
    """Return the path of a melody, after its name has been checked.

    The message of ``ValueError`` never holds the name.
    """
    # Every builder raises ValueError for a refused argument.
    if not isinstance(name, str):
        raise ValueError(  # noqa: TRY004
            f"a name must be a str, not {type(name).__name__}"
        )
    return f"{_MELODIES_PATH}/{quote_segment(_check_melody_name(name))}"


def _parse_saved(status: int, headers: Mapping[str, str], content: bytes) -> bool:
    """Return whether a melody is new, after the answer was checked for ``ok``."""
    parse_ok(status, headers, content)
    return status == _SAVED_NEW


def _refuse_other_success(
    status: int, headers: Mapping[str, str], content: bytes
) -> AwtrixError | None:
    """Report a 2xx status other than 200 and 201 as an answer that is not valid."""
    if 200 <= status < 300:
        return InvalidResponseError(
            f"the answer to saving a melody has the status {status}, "
            f"which is neither {_SAVED_REPLACED} nor {_SAVED_NEW}"
        )
    return None


def save_melody(name: str, rtttl: str) -> Operation[bool]:
    """Save the melody ``name`` with the RTTTL text ``rtttl``.

    The operation returns ``True`` if the clock stored a new melody (201) and
    ``False`` if it replaced one (200). Any other success status, and an answer
    in which ``ok`` is not true, raise ``InvalidResponseError``.

    ``ValueError`` is raised for a ``name`` that is no text or does not match
    ``[A-Za-z0-9_-]{1,24}``, and for an ``rtttl`` that is no text or cannot be
    written as UTF-8, such as one with a lone surrogate. The messages never hold
    the values. An empty text, a text of more than 512 characters and one that
    cannot be read as RTTTL are left to the clock, which refuses them with
    ``InvalidValueError``. The body is always exactly ``{"rtttl": text}``.
    """
    path = _melody_path(name)
    if not isinstance(rtttl, str):
        raise ValueError(  # noqa: TRY004
            f"rtttl must be a str, not {type(rtttl).__name__}"
        )
    try:
        rtttl.encode()
    except UnicodeEncodeError:
        # A lone surrogate cannot be written as UTF-8.
        raise ValueError("rtttl is not valid text") from None
    return Operation(
        method="PUT",
        path=path,
        json_body={"rtttl": rtttl},
        parse=_parse_saved,
        success=frozenset({_SAVED_REPLACED, _SAVED_NEW}),
        map_error=_refuse_other_success,
    )


def delete_melody(name: str) -> Operation[None]:
    """Delete the melody ``name``.

    ``ValueError`` is raised for a ``name`` that is no text or does not match
    ``[A-Za-z0-9_-]{1,24}``; the message never holds the name. A name that the
    clock does not know is answered with 404 and raised as ``NotFoundError``.
    """
    return Operation(method="DELETE", path=_melody_path(name), parse=parse_ok)


def list_mp3s() -> Operation[Mp3List]:
    """Read the MP3 files of the clock and the sounds of its scripts.

    The answer must hold a list of files, otherwise ``InvalidResponseError`` is
    raised. Nothing is played.
    """
    return Operation(method="GET", path=_MP3_PATH, parse=model_parser(Mp3List))


def check_mp3_name(name: str) -> str:
    """Return the name of an MP3 file, after it has been checked.

    The message of ``ValueError`` never holds the name.
    """
    if not isinstance(name, str):
        raise ValueError(  # noqa: TRY004
            f"a name must be a str, not {type(name).__name__}"
        )
    if name.lower().endswith(".mp3"):
        raise ValueError("a name has no .mp3 ending, the clock adds it")
    return _check_mp3_name(name)


def upload_mp3(data: bytes | bytearray | memoryview, name: str) -> Operation[None]:
    """Upload ``data`` as the MP3 file ``name``, which replaces one of that name.

    ``name`` is without ``.mp3``. The body is multipart, with one file in the
    field ``file`` that is called ``<name>.mp3`` and has the type ``audio/mpeg``.
    It is built in memory: while it is sent, ``bytes`` are held twice and
    ``bytearray`` and ``memoryview`` data three times, as they are copied first.

    ``ValueError`` is raised for a ``name`` that is no text, ends with ``.mp3`` or
    does not match ``[A-Za-z0-9_-]{1,32}``, and for ``data`` that is no ``bytes``,
    ``bytearray`` or ``memoryview``. The messages never hold the values. Nothing
    about the content is checked here, and the size is not limited: the clock
    refuses what is not an MP3 with 415, and a body that is too large with 413.
    An MP3 and a melody never share a name, so the clock
    answers 409 if a melody has that name.
    """
    checked = check_mp3_name(name)
    if not isinstance(data, bytes | bytearray | memoryview):
        raise ValueError(  # noqa: TRY004
            f"data must be bytes, not {type(data).__name__}"
        )
    return Operation(
        method="POST",
        path=_MP3_PATH,
        files=(FilePart(_MP3_FIELD, f"{checked}.mp3", bytes(data), _MP3_CONTENT_TYPE),),
        parse=parse_ok,
        body_limit=BodyLimit.NONE,
    )


def delete_mp3(name: str) -> Operation[None]:
    """Delete the MP3 file ``name``, which is given without ``.mp3``.

    ``ValueError`` is raised for a ``name`` that is no text, ends with ``.mp3`` or
    does not match ``[A-Za-z0-9_-]{1,32}``; the message never holds the name. A
    name that the clock does not know is answered with 404 and raised as
    ``NotFoundError``.
    """
    return Operation(
        method="DELETE",
        path=f"{_MP3_PATH}/{quote_segment(check_mp3_name(name))}",
        parse=parse_ok,
    )


def rename_mp3(old: str, new: str) -> Operation[None]:
    """Rename the MP3 file ``old`` to ``new``, both given without ``.mp3``.

    ``ValueError`` is raised for a name that is no text, ends with ``.mp3`` or
    does not match ``[A-Za-z0-9_-]{1,32}``; the messages never hold the names.
    The body is ``{"from": old, "to": new}``. Everything else is left to the
    clock, which answers 404 for an unknown file and 409 if an MP3 file or a
    melody has the new name.
    """
    return Operation(
        method="POST",
        path=_MP3_RENAME_PATH,
        json_body={"from": check_mp3_name(old), "to": check_mp3_name(new)},
        parse=parse_ok,
    )
