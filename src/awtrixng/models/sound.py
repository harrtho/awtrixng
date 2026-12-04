"""Sounds in requests."""

from collections.abc import Sequence
from typing import Annotated, Any, Literal, Self, TypeAlias

from pydantic import (
    ConfigDict,
    PlainSerializer,
    PlainValidator,
    model_serializer,
    model_validator,
)

from awtrixng.models.base import RequestModel

SoundKind: TypeAlias = Literal["file", "rtttl", "song", "speech", "track", "station"]


class Sound(RequestModel):
    """One sound that a clock is asked to play, and where it comes from.

    ``kind`` says what ``value`` is, and the class methods build the sound for
    each kind, which is the way to make one:

    - ``Sound.file(name)``: a stored sound, by its name.
    - ``Sound.rtttl(text)``: a melody in the RTTTL notation.
    - ``Sound.song(text)``: the text of a song for the synthesizer.
    - ``Sound.speech(text)``: a text that is spoken.
    - ``Sound.track(number)``: a track of a DFPlayer, by its number.
    - ``Sound.station(name_or_position)``: a radio station, by its name or its
      position in the list of stations.

    All but ``station`` take ``loop``. It is sent only if it is set, so a clock
    uses its own default otherwise. ``Sound.station`` has no ``loop``:
    awtrix-linux refused ``loop`` with a ``station``, and answered ``not with
    station``. The constructor does not check that combination, and neither
    does ``model_copy(update={"loop": True})`` on a station, as the answer of a
    clock is not silent.

    The sound is immutable, so it can be shared and used as a key. What the
    clock checks is left to it, as its answers name the field and are not
    silent. On awtrix-linux this holds for the name of a file, the length of a
    melody, a text that is spoken and a station, and for a ``track`` outside 1
    to 2999. A larger number did not wrap around there, but was refused too.
    Only the type of the value is checked here: a ``track`` is a whole number
    and the others are text, except for ``station``, which is either. A ``bool``
    is not a number.

    awtrix-linux has no audio output, and all its audio flags are false. A sound
    that passed its checks was answered with ``503``, so only the checks of the
    body could be observed, and no sound was heard or compared. The platform
    of a clock decides which kinds it knows. The upstream documentation lists
    ``song`` and ``speech`` for some platforms, ``track`` for others and
    ``station`` for others still; that was not observed on any clock. awtrix-linux
    knew every key and answered a sound it could not play with ``503``, so no
    key is refused here because of the platform.

    A dump of a sound is what is sent, for example ``{"rtttl": "...", "loop":
    true}``. It is not read back by ``model_validate``, which needs ``kind`` and
    ``value``. Copies, also deep ones, work as for any model.
    """

    model_config = ConfigDict(frozen=True)

    kind: SoundKind
    value: str | int
    loop: bool | None = None

    @model_validator(mode="after")
    def _check_value(self) -> Self:
        # bool is not an int here, because the models are strict.
        if self.kind == "track":
            if not isinstance(self.value, int):
                raise ValueError("a track is given by its number, a whole number")
        elif self.kind != "station" and not isinstance(self.value, str):
            raise ValueError(f"a {self.kind} sound needs text as its value")
        return self

    def _wire(self) -> dict[str, str | int | bool]:
        """Return the sound as the object that is sent."""
        wire: dict[str, str | int | bool] = {self.kind: self.value}
        if self.loop is not None:
            wire["loop"] = self.loop
        return wire

    @model_serializer
    def _dump(self) -> dict[str, str | int | bool]:
        return self._wire()

    @classmethod
    def _make(cls, kind: SoundKind, value: str | int, loop: bool | None) -> Self:
        if loop is None:
            return cls(kind=kind, value=value)
        return cls(kind=kind, value=value, loop=loop)

    @classmethod
    def file(cls, name: str, *, loop: bool | None = None) -> Self:
        """Return a stored sound, which is named like a file or an address."""
        return cls._make("file", name, loop)

    @classmethod
    def rtttl(cls, text: str, *, loop: bool | None = None) -> Self:
        """Return a melody in the RTTTL notation."""
        return cls._make("rtttl", text, loop)

    @classmethod
    def song(cls, text: str, *, loop: bool | None = None) -> Self:
        """Return the text of a song for the synthesizer of a clock."""
        return cls._make("song", text, loop)

    @classmethod
    def speech(cls, text: str, *, loop: bool | None = None) -> Self:
        """Return a text that is spoken."""
        return cls._make("speech", text, loop)

    @classmethod
    def track(cls, number: int, *, loop: bool | None = None) -> Self:
        """Return a track of the DFPlayer, by its number."""
        return cls._make("track", number, loop)

    @classmethod
    def station(cls, name_or_position: str | int) -> Self:
        """Return a radio station, by its name or its position in the list."""
        return cls._make("station", name_or_position, None)


# What a list of sounds can hold at most. A clock refused 0 and 5 entries.
_MAX_ENTRIES = 4


def _parse_entry(entry: object) -> str | Sound:
    if isinstance(entry, str | Sound):
        return entry
    raise ValueError("a sound in a list must be a str or a Sound")


def _parse_sound(value: object) -> str | Sound | tuple[str | Sound, ...]:
    if isinstance(value, str | Sound):
        return value
    if isinstance(value, list | tuple):
        if not 1 <= len(value) <= _MAX_ENTRIES:
            raise ValueError(f"a list of sounds needs 1 to {_MAX_ENTRIES} entries")
        entries = tuple(map(_parse_entry, value))
        if _holds_station(entries):
            raise ValueError("a station can only be played alone, not in a list")
        return entries
    raise ValueError("a sound must be a str, a Sound or a list of them")


def _holds_station(value: object) -> bool:
    """Say whether a sound, or a list of sounds, plays a radio station."""
    if isinstance(value, Sound):
        return value.kind == "station"
    if isinstance(value, list | tuple):
        return any(
            isinstance(entry, Sound) and entry.kind == "station" for entry in value
        )
    return False


def _sound_to_wire(value: object) -> str | dict[str, Any] | list[str | dict[str, Any]]:
    # The sounds are checked again, as a list can be changed in place.
    parsed = _parse_sound(value)
    if isinstance(parsed, tuple):
        return [entry if isinstance(entry, str) else entry._wire() for entry in parsed]
    return parsed if isinstance(parsed, str) else parsed._wire()


# The sound of a request: the name of a stored sound, a Sound, or a list of one to
# four of them. A list is held as a tuple, so that a later change to it is not
# seen. A station is valid on its own, but not in a list, as a clock refused it
# there. Any str is valid, as the clock answers a name that it does not accept.
# A field of this type is annotated as ``SoundInput | None``.
SoundInput: TypeAlias = Annotated[
    str | Sound | Sequence[str | Sound],
    PlainValidator(_parse_sound),
    PlainSerializer(_sound_to_wire),
]
