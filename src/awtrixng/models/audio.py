"""The audio state of the clock, its radio stations, melodies and MP3 files."""

from pydantic import Field

from awtrixng.models.base import ResponseModel


class RadioStation(ResponseModel):
    """A radio station of the clock, with a name and the URL of its stream.

    The URL stays out of ``repr`` as a precaution, as a stream address could hold
    a token. A missing key and ``null`` both give ``None``; ``model_fields_set``
    tells them apart.
    """

    name: str | None = None
    url: str | None = Field(default=None, repr=False)


class RadioState(ResponseModel):
    """What the radio of the clock does.

    ``station`` and ``title`` are the station and the title of the radio, and
    ``error`` is the last error. A clock that never played anything reported
    empty texts and zeros on ``awtrix-linux``; whether they are cleared after a
    stop was not seen. ``underruns``, ``decode_us``, ``starved_ms`` and
    ``buffer_bytes`` are counters and sizes of the audio pipeline. A missing key
    and ``null`` both give ``None``; ``model_fields_set`` tells them apart.
    """

    playing: bool | None = None
    station: str | None = None
    title: str | None = None
    error: str | None = None
    underruns: int | None = None
    decode_us: int | None = None
    starved_ms: int | None = None
    buffer_bytes: int | None = None


class AudioGroupState(ResponseModel):
    """What the audio of the apps, or of the alerts, does.

    ``name`` is the name of the last sound, empty if none was played (this is
    the wording of the upstream documentation; the probe only saw a clock that
    never played). ``error`` is the last error. A missing key and ``null`` both
    give ``None``; ``model_fields_set`` tells them apart.
    """

    playing: bool | None = None
    name: str | None = None
    error: str | None = None


class AudioState(ResponseModel):
    """The state of the audio of the clock.

    ``radio`` is the state of the radio, ``app`` and ``alert`` are the state of
    the audio of the apps and of the alerts, and ``stations`` is the list of
    radio stations. A key that the clock does not report, and a ``null``, are
    ``None``; ``model_fields_set`` tells them apart.
    """

    radio: RadioState | None = None
    app: AudioGroupState | None = None
    alert: AudioGroupState | None = None
    stations: list[RadioStation] | None = None


class Melody(ResponseModel):
    """A melody that is stored on the clock, as the list of melodies reports it.

    ``rtttl`` is the stored text, ``size_bytes`` its size (``bytes`` on the
    wire), ``notes`` the number of notes and ``duration_ms`` the length. ``valid``
    tells whether the clock can read the melody. For one that it cannot, the
    clock gives the reason in ``error`` and the position in ``index``, according
    to the upstream documentation; no such melody was seen on ``awtrix-linux``,
    as it refuses an unreadable text when it is saved. A missing key and
    ``null`` both give ``None``; ``model_fields_set`` tells them apart.
    """

    name: str | None = None
    rtttl: str | None = None
    size_bytes: int | None = Field(default=None, alias="bytes")
    notes: int | None = None
    duration_ms: int | None = None
    valid: bool | None = None
    error: str | None = None
    index: int | None = None


class MelodyList(ResponseModel):
    """The melodies of the clock and the storage that they share.

    ``used_bytes`` and ``total_bytes`` count the whole storage of the clock, not
    only the melodies. ``melodies`` is required, so that an unrelated answer
    never reads as an empty list. A missing key and ``null`` both give ``None``
    for the other fields; ``model_fields_set`` tells them apart.
    """

    melodies: list[Melody]
    used_bytes: int | None = None
    total_bytes: int | None = None


class Mp3File(ResponseModel):
    """An MP3 file that is stored on the clock, as the list of MP3 files reports it.

    ``name`` is the name as the clock lists it, so it ends with ``.mp3``, unlike
    the name that ``delete`` and ``rename`` take. ``size`` is the size in bytes.
    A missing key and ``null`` both give ``None``; ``model_fields_set`` tells
    them apart.
    """

    name: str | None = None
    size: int | None = None


class Mp3Script(ResponseModel):
    """The sounds of one installed script, as the list of MP3 files reports them.

    ``name`` is the name of the script and ``title`` its ``@name`` header, or the
    script name if it has none. ``orphan`` is true for sounds whose script was
    deleted. These are the meanings that the upstream documentation gives; all
    three were seen on ``awtrix-linux``. A missing key and ``null`` both give
    ``None``; ``model_fields_set`` tells them apart.
    """

    name: str | None = None
    title: str | None = None
    orphan: bool | None = None
    files: list[Mp3File] | None = None


class Mp3List(ResponseModel):
    """The MP3 files of the clock and the storage that they share.

    ``files`` are the MP3 files that were uploaded to the clock, ``scripts`` the
    sounds in the folders of the installed scripts. ``used_bytes`` and
    ``total_bytes`` count the whole storage of the clock, not only the MP3 files.
    ``files`` is required, so that an unrelated answer never reads as an empty
    list. ``awtrix-linux`` always reported ``scripts``, also as an empty list; a
    clock that leaves it out gives ``None``. A missing key and ``null`` both give
    ``None`` for the other fields; ``model_fields_set`` tells them apart.
    """

    files: list[Mp3File]
    scripts: list[Mp3Script] | None = None
    used_bytes: int | None = None
    total_bytes: int | None = None


class ScriptSound(ResponseModel):
    """A sound that is stored in the folder of a script, as the list of its sounds reports it.

    ``name`` is the name as the clock lists it, so it ends with ``.mp3``, unlike
    the name that ``delete`` takes. ``size`` is the size in bytes and ``sha256``
    the SHA-256 of the stored bytes as 64 lower case hexadecimal digits (seen on
    ``awtrix-linux``, where it matched the hash of the bytes that were sent). It
    stays a plain ``str``. A missing key and ``null`` both give ``None``;
    ``model_fields_set`` tells them apart.
    """

    name: str | None = None
    size: int | None = None
    sha256: str | None = None


class ScriptSoundList(ResponseModel):
    """The sounds of one script and the storage that they share with everything else.

    ``files`` are the sounds, in the order that the clock lists them. It is
    required, so that an unrelated answer never reads as an empty list; a script
    without sounds gives an empty list. ``used_bytes`` and ``total_bytes`` count
    the whole storage of the clock, not only the sounds of this script. A missing
    key and ``null`` both give ``None`` for the other fields; ``model_fields_set``
    tells them apart.
    """

    files: list[ScriptSound]
    used_bytes: int | None = None
    total_bytes: int | None = None
