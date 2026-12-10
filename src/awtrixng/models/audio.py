"""The audio state of the clock and its radio stations."""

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
