"""The ``audio`` methods of the clients."""

import asyncio
import os
from pathlib import Path
from typing import TYPE_CHECKING, Literal, TypeAlias

from awtrixng._reading import read_file
from awtrixng._requests.audio import (
    check_mp3_name,
    delete_melody,
    delete_mp3,
    get_audio_state,
    get_stations,
    list_melodies,
    list_mp3s,
    play_clip,
    play_sound,
    rename_mp3,
    replace_stations,
    save_melody,
    stop_audio,
    upload_mp3,
)
from awtrixng._requests.limits import LARGE_LIMIT
from awtrixng.models.audio import AudioState, MelodyList, Mp3List, RadioStation
from awtrixng.models.sound import SoundInput

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


# A str is always a path, never the content of a file.
Mp3Source: TypeAlias = str | os.PathLike[str] | bytes | bytearray | memoryview

# A str is always a path, never the content of a file.
ClipSource: TypeAlias = str | os.PathLike[str] | bytes | bytearray | memoryview


def _clip_path(source: ClipSource) -> Path | bytes | bytearray | memoryview:
    """Return the path of a clip, or its data, without reading a file.

    The messages never hold the path or the data.
    """
    if isinstance(source, bytes | bytearray | memoryview):
        return source
    if not isinstance(source, str | os.PathLike):
        raise ValueError(  # noqa: TRY004
            "source must be a path or bytes, not " + type(source).__name__
        )
    try:
        return Path(source)
    except TypeError:
        # A path-like object of bytes.
        raise ValueError("source must be a path or bytes") from None


def _read_clip_file(path: Path) -> bytes:
    # One byte more than the limit is enough to see that a clip is too large, and
    # a file of any size is never read completely.
    return read_file(path, LARGE_LIMIT + 1)


def _read_clip(source: ClipSource) -> bytes | bytearray | memoryview:
    """Return the data of a clip, reading at most one byte more than the limit.

    A path is opened, read and closed here, so that no handle stays open.
    ``ValueError`` is raised for a source of another type. ``FileNotFoundError``,
    ``IsADirectoryError`` and other ``OSError`` of the read are passed on.
    """
    resolved = _clip_path(source)
    if isinstance(resolved, Path):
        return _read_clip_file(resolved)
    return resolved


async def _read_clip_async(source: ClipSource) -> bytes | bytearray | memoryview:
    """Do what ``_read_clip`` does, reading the file in a thread."""
    resolved = _clip_path(source)
    if isinstance(resolved, Path):
        return await asyncio.to_thread(_read_clip_file, resolved)
    return resolved


def _resolve_source(
    source: Mp3Source, name: str | None
) -> tuple[Path | bytes | bytearray | memoryview, str]:
    """Return what to upload and under which name, without reading a file.

    The name is checked here, so that a file is not read for a name that the
    clock would refuse. The messages never hold the path, the name or the data.
    """
    if name is not None and not isinstance(name, str):
        raise ValueError(f"name must be a str or None, not {type(name).__name__}")
    if isinstance(source, bytes | bytearray | memoryview):
        if name is None:
            raise ValueError("a name is needed to upload bytes")
        return source, check_mp3_name(name)
    if not isinstance(source, str | os.PathLike):
        raise ValueError(  # noqa: TRY004
            "source must be a path or bytes, not " + type(source).__name__
        )
    try:
        path = Path(source)
    except TypeError:
        # A path-like object of bytes.
        raise ValueError("source must be a path or bytes") from None
    return path, check_mp3_name(path.stem if name is None else name)


def read_source(
    source: Mp3Source, name: str | None
) -> tuple[bytes | bytearray | memoryview, str]:
    """Return the data to upload and its name, after reading a file completely.

    The file is opened, read and closed here, so that no handle stays open.
    ``ValueError`` is raised as for ``upload``. ``FileNotFoundError``,
    ``IsADirectoryError`` and other ``OSError`` of the read are passed on.
    """
    resolved, checked = _resolve_source(source, name)
    if isinstance(resolved, Path):
        return read_file(resolved), checked
    return resolved, checked


async def read_source_async(
    source: Mp3Source, name: str | None
) -> tuple[bytes | bytearray | memoryview, str]:
    """Do what ``read_source`` does, reading the file in a thread."""
    resolved, checked = _resolve_source(source, name)
    if isinstance(resolved, Path):
        return await asyncio.to_thread(read_file, resolved), checked
    return resolved, checked


class AudioStationsResource:
    """The radio stations of the clock. Use it as ``client.audio.stations``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def get(self) -> list[RadioStation]:
        """Return the radio stations of the clock, in the order that it lists them.

        The clock lists them in alphabetical order, whatever order they were set
        in (upstream documentation; also seen on ``awtrix-linux``). This needs
        the platform ``esp32s3``, ``tc002`` or ``linux``: an ``esp32`` (TC001)
        lacks the route, and ``UnsupportedFeatureError`` is raised before the
        request is sent. A radio is not needed (upstream documentation). That
        ``tc002`` and ``linux`` are on the list rests on a decision of the owner
        and on a probe of ``awtrix-linux``. The answer must hold a list of
        stations, otherwise ``InvalidResponseError`` is raised.
        """
        return self._client._send(get_stations())

    def replace(self, stations: list[RadioStation] | tuple[RadioStation, ...]) -> None:
        """Replace the WHOLE list of radio stations with ``stations``.

        Every station that is not in ``stations`` is removed, and an empty list
        clears the list. The clock lists the stations in alphabetical order,
        whatever order they are given in (upstream documentation; also seen on
        ``awtrix-linux``), so a list that is read back can differ in order from
        the one that was sent. Only the name and the URL are sent.

        ``stations`` is a list or a tuple of ``RadioStation``. ``ValueError`` is
        raised for anything else, for a name or URL that is not text and for one
        with a control character; the message names the index and the field,
        never the value. The clock refuses the rest with ``InvalidValueError``:
        more than 32 stations, a name of more than 24 characters, a URL of more
        than 255 or one that is not ``http://`` or ``https://``, and a name that
        is used twice. A change that the clock applied but could not save raises
        ``NotPersistedError``, and it is not retried. This needs the platform
        ``esp32s3``, ``tc002`` or ``linux``, as for ``get``.

        A station that was read from a clock without a name or a URL cannot be
        passed back: ``ValueError`` is raised for it.
        """
        self._client._send(replace_stations(stations))


class AudioMelodiesResource:
    """The stored melodies of the clock. Use it as ``client.audio.melodies``.

    Nothing here plays a sound. A melody is only stored, listed or deleted.
    """

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def list(self) -> MelodyList:
        """Return the stored melodies with their text, and the storage that is used.

        Every melody has its name, the stored text, its size, the number of
        notes and the duration. A melody that the clock cannot read is listed
        with ``valid=False`` and ``error`` and ``index`` (upstream
        documentation; not seen on ``awtrix-linux``, which refuses a text that
        it cannot read when it is saved). ``used_bytes`` and ``total_bytes``
        count the whole storage, which the melodies share with other files. The
        list was not in alphabetical order on ``awtrix-linux``; do not rely on
        an order. The answer must
        hold a list of melodies, otherwise ``InvalidResponseError`` is raised.
        This only reads. It needs no feature of the clock.
        """
        return self._client._send(list_melodies())

    def save(self, name: str, rtttl: str) -> bool:
        """Save the melody ``name`` with the RTTTL text ``rtttl``.

        Returns ``True`` if the melody is new (201) and ``False`` if it replaced
        one (200); both were seen on ``awtrix-linux``. Any other success status
        and an answer in which ``ok`` is not true raise ``InvalidResponseError``.
        Nothing is played.

        The clock puts the name in front of the text: ``d=4,o=5,b=100:e,c`` is
        stored as ``name:d=4,o=5,b=100:e,c``, and the title of a text with a
        title, or with an empty one, is replaced by the name (seen on
        ``awtrix-linux``; the upstream documentation says the same). Listing the
        melodies returns the stored text, not the text that was sent. The limit
        of 512 characters counts the stored text, which is the text after the
        title has been set to the name (seen on ``awtrix-linux``).

        ``ValueError`` is raised, before anything is sent, for a ``name`` that is
        no text or does not match ``[A-Za-z0-9_-]{1,24}``, and for an ``rtttl``
        that is no text or cannot be written as UTF-8, such as one with a lone
        surrogate. The messages never hold the values. The clock refuses the
        rest with ``InvalidValueError``, whose ``field`` is ``rtttl``: an empty
        text, a stored text of more than 512 characters and a text that is not
        RTTTL. The message of the clock gives the reason and the position.

        Saving under the name of a stored MP3 raises ``ConflictError`` with the
        code ``nameTaken`` (409; seen on ``awtrix-linux``), as an MP3 and a
        melody never share a name. It is not retried. A clock whose storage
        cannot be written answers 507, raised as ``InsufficientStorageError`` (the
        upstream documentation names a full storage; seen on ``awtrix-linux`` only
        with a melody folder that cannot be written, where the melody was not
        stored; a read-only data folder alone gave no 507 there) or
        ``NotPersistedError``. A clock that is busy is
        retried, and ``DeviceBusyError`` is raised if it stays so. No feature of
        the clock is checked first.
        """
        return self._client._send(save_melody(name, rtttl))

    def delete(self, name: str) -> None:
        """Delete the melody ``name``.

        ``ValueError`` is raised, before anything is sent, for a ``name`` that
        is no text or does not match ``[A-Za-z0-9_-]{1,24}``; the message never
        holds the name. A melody that does not exist raises ``NotFoundError``
        (404, ``melody not found``; seen on ``awtrix-linux``, also for the
        second delete of the same name). The error is not hidden, so a delete is
        not idempotent. With a melody folder that could not be written, a delete
        answered 404 ``melody not found`` while the melody stayed listed (seen on
        ``awtrix-linux``). A 2xx status other than 200 is raised as ``ApiError``.
        Nothing is played.
        """
        self._client._send(delete_melody(name))


class AudioMp3Resource:
    """The MP3 files of the clock. Use it as ``client.audio.mp3``.

    Nothing here plays a sound. A file is only stored, listed, renamed or deleted.
    """

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def list(self) -> Mp3List:
        """Return the MP3 files of the clock, the sounds of its scripts and the storage.

        ``files`` are the MP3 files that were uploaded, as the clock names them,
        with the ``.mp3`` ending (unlike the names that ``delete`` and ``rename``
        take). ``scripts`` has one entry for every script folder with at least
        one sound (upstream documentation; a script without a sound folder was not
        listed on ``awtrix-linux``): its name, its ``@name`` title (the script name if it has none),
        ``orphan`` for sounds whose script was deleted, and the sounds. The
        ``orphan`` and ``title`` fields were seen on ``awtrix-linux``. The list
        was not sorted there; do not rely on an order. ``used_bytes`` and
        ``total_bytes`` count the whole storage, which the MP3 files share with
        melodies (seen on ``awtrix-linux``) and, according to the upstream
        documentation, with icons and scripts. The answer must hold a list of files,
        otherwise ``InvalidResponseError`` is raised. This only reads and plays
        nothing. It needs no feature of the clock.
        """
        return self._client._send(list_mp3s())

    def upload(self, source: Mp3Source, name: str | None = None) -> None:
        """Upload an MP3 file under ``name``, replacing one of that name.

        ``source`` is a path (``str`` or ``os.PathLike``) or the data itself as
        ``bytes``, ``bytearray`` or ``memoryview``. A ``str`` is always a path,
        never the content. Without ``name``, a path gives its stem
        (``ding.mp3`` becomes ``ding``); bytes need a ``name``. The name has no
        ``.mp3`` ending and matches ``[A-Za-z0-9_-]{1,32}``. The name is checked
        before a file is read.

        ``ValueError`` is raised, before anything is sent, for bytes without a
        name, a name or a stem that is not valid, a name that ends with ``.mp3``
        and a source of another type. The messages never hold the path, the name
        or the data. A file that is missing raises ``FileNotFoundError``, a
        directory ``IsADirectoryError``, and other problems of reading the file
        ``OSError``. The file is read completely into memory, and the request
        body is built from it in memory, so a file read from a path or ``bytes``
        is held twice, and ``bytearray`` or ``memoryview`` data three times,
        while it is sent. Nothing about the content is checked here and no size
        limit applies: the clock decides and answers a body that is too large
        with 413. ``awtrix-linux`` took a file of 4 MiB and refused a file of
        8 MiB and above with 413 (``PayloadTooLargeError``); its message names
        8388608 bytes. A raw socket also got a clean 413 there for bodies of 16
        and 64 MiB, and an upload of 16 MiB through this client raised
        ``PayloadTooLargeError``. Other sizes above 8 MiB were not run through
        this client.

        The clock stores nothing and answers 415 if the data is not an MP3,
        which is raised as ``ApiError`` with the status 415. Empty data, text
        and a WAV header were refused so on ``awtrix-linux``, which took four
        bytes of an MP3 frame header and an ID3 header followed by zeros.
        A name that a melody has raises ``ConflictError`` with the code
        ``nameTaken`` (409; seen on ``awtrix-linux``) and is not retried, as an
        MP3 file and a melody never share a name. An MP3 file of that name is
        replaced (200; seen on ``awtrix-linux``, where a refused replacement left
        the old file in place), so this returns ``None`` whether it was new or
        not. A clock that cannot store the file answers 507, raised as
        ``InsufficientStorageError`` (seen on ``awtrix-linux`` with an MP3 folder
        that cannot be written). A clock that is busy is retried with the same
        bytes, and ``DeviceBusyError`` is raised if it stays so.

        A request that times out is never retried, and the file may have been
        stored all the same: ``RequestTimeout`` can be raised for an upload that
        succeeded. The longer ``upload_timeout`` of the client applies. Nothing is
        played. The upstream documentation says that every platform stores MP3
        files, and that a TC001 does not play them (not seen on a clock).
        """
        data, checked = read_source(source, name)
        self._client._send(upload_mp3(data, checked))

    def delete(self, name: str) -> None:
        """Delete the MP3 file ``name``, which is given without ``.mp3``.

        ``ValueError`` is raised, before anything is sent, for a name that is no
        text, ends with ``.mp3`` or does not match ``[A-Za-z0-9_-]{1,32}``; the
        message never holds the name. A file that does not exist raises
        ``NotFoundError`` (404, ``no such MP3``; seen on ``awtrix-linux``, also
        for the second delete of the same name and for the name of a melody), so
        a delete is not idempotent. Names are case sensitive there. With an MP3
        folder that could not be written, a delete answered 404 ``no such MP3``
        while the file stayed listed (seen on ``awtrix-linux``). Alarms,
        notifications and scripts that play the name are not changed (upstream
        documentation, given for rename). Nothing is played.
        """
        self._client._send(delete_mp3(name))

    def rename(self, old: str, new: str) -> None:
        """Rename the MP3 file ``old`` to ``new``, both given without ``.mp3``.

        ``ValueError`` is raised, before anything is sent, for a name that is no
        text, ends with ``.mp3`` or does not match ``[A-Za-z0-9_-]{1,32}``; the
        messages never hold the names. An unknown ``old`` raises
        ``NotFoundError`` (404; seen on ``awtrix-linux``, also if ``old`` and
        ``new`` are the same). A ``new`` that an MP3 file or a melody has raises
        ``ConflictError`` with the code ``nameTaken`` (409, ``field`` ``to``; seen
        on ``awtrix-linux``) and is not retried. Renaming a file to its own name
        succeeded there and changed nothing. Only the file is renamed: alarms,
        notifications and scripts that play the old name stay silent until they
        are changed (upstream documentation). The sounds in the folder of a
        script cannot be renamed (upstream documentation). With an MP3 folder
        that could not be written, the clock answered 500 (seen on
        ``awtrix-linux``), which is raised as ``ApiError``. Nothing is played.
        """
        self._client._send(rename_mp3(old, new))


class AudioResource:
    """The audio of the clock. Use it as ``client.audio``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client
        self.stations = AudioStationsResource(client)
        self.melodies = AudioMelodiesResource(client)
        self.mp3 = AudioMp3Resource(client)

    def state(self) -> AudioState:
        """Return the audio state: the radio, the apps, the alerts and the stations.

        This only reads. It is silent and plays nothing. It needs no feature of
        the clock. The upstream documentation says that it works on every
        platform and that an ESP32 reports zeros and an empty list of stations.
        Only ``awtrix-linux`` was seen answering it, and no ESP32 was.
        """
        return self._client._send(get_audio_state())

    def play(self, sound: SoundInput) -> None:
        """Play ``sound`` on the clock. This makes a noise on a real clock.

        ``sound`` is the name of a stored sound, a ``Sound`` or a list of one to
        four of them, as for the sound of a notification. According to the
        upstream documentation (not seen on a clock, as awtrix-linux has no
        audio), it plays as an alert and replaces an alert that is playing, and
        with ``loop=True`` on the ``Sound`` it repeats until ``stop`` is called
        or a new alert replaces it. A list plays the first entry that the clock
        can play (upstream documentation; not seen on a clock). A station can
        only be played alone, not in a list, and upstream says that ``loop``
        does not work with a station, so ``Sound.station`` has no ``loop``.
        ``nextBar`` cannot be sent.

        This returns once the clock has accepted the sound. That is not the
        same as heard: according to the upstream documentation (not seen on a
        clock), a file that is downloaded or a station that is tuned in can
        still fail afterwards, and the clock then reports it in ``alert.error``
        or ``radio.error`` of ``state``.

        ``ValueError`` is raised, before anything is sent, for ``None``, an
        empty text, an empty list, a list of more than four entries, a list in
        a list, an entry that is neither a text nor a ``Sound``, and a station
        in a list. The message never holds the value. A list is checked again
        and copied when ``play`` is called, so a change to it afterwards is not
        seen. The clock refuses the rest with ``InvalidValueError``, such as an
        empty entry in a list. A clock that cannot play the sound answers
        ``UnavailableError``, which is not retried. Only a clock that is busy is
        retried, and ``DeviceBusyError`` is raised if it stays so.
        ``NotFoundError`` and the other errors of the clock are passed on. No
        feature of the clock is checked first.
        """
        self._client._send(play_sound(sound))

    def play_clip(self, source: ClipSource) -> None:
        """Play a WAV or MP3 recording once, as an alert.

        This makes a noise on a real clock.

        ``source`` is a path (``str`` or ``os.PathLike``) or the recording itself
        as ``bytes``, ``bytearray`` or ``memoryview``. A ``str`` is always a path,
        never the content. The type is taken from the first bytes: ``audio/wav``
        for ``RIFF`` and ``WAVE``, ``audio/mpeg`` for an ID3 tag or a frame sync
        and ``application/octet-stream`` for anything else, which the clock then
        judges itself and refuses with ``InvalidValueError`` (422) if it cannot
        play it.

        According to the upstream documentation (not seen on a clock), a WAV file
        is 16-bit PCM, mono or stereo, at 16000, 22050, 24000, 32000, 44100 or
        48000 Hz, an MP3 file is MPEG-1, 2 or 2.5 layer III, and the clip plays like
        an alert: at the volume of the clock times the alert volume, replacing an
        alert that is playing, without a queue. The upstream documentation also
        says that a clock answers 200 once it has accepted the clip, which is not
        the same as heard.

        The clock needs the capability flag ``audio.clip``, otherwise
        ``UnsupportedFeatureError`` is raised before anything is sent. Not seen
        on a clock: ``awtrix-linux`` reports the flag as false, and to a raw
        request its route answered 503 (``UnavailableError``, ``no clip
        playback``, not retried) for every body that it read, also for one of
        exactly 2 MiB.

        The size is limited to 2 MiB (2097152 bytes): ``PayloadTooLargeError`` is
        raised before anything is sent for more, and a file is read for at most
        one byte more than that. ``ValueError`` is raised, before anything is
        sent, for empty data and for a source of another type; the messages never
        hold the path or the data. A file that is missing raises
        ``FileNotFoundError``, a directory ``IsADirectoryError``, and other
        problems of reading it ``OSError``. A clock that is busy is retried, and
        ``DeviceBusyError`` is raised if it stays so. No confirmation is asked
        for, and ``None`` is returned.
        """
        self._client._send(play_clip(_read_clip(source)))

    def stop(self, group: Literal["alert", "app", "radio"] | None = None) -> None:
        """Stop what is playing: one ``group``, or everything if it is ``None``.

        ``"alert"`` stops the alert that is playing, ``"app"`` every sound of the
        scripts and ``"radio"`` the radio (upstream documentation). ``None``
        sends ``{}`` and stops everything. Stopping with nothing playing is
        answered with success; this was seen on ``awtrix-linux``, which has no
        audio. No platform is checked, so ``"radio"`` is sent to a clock without
        a radio too.

        ``ValueError`` is raised, before anything is sent, for any other
        ``group``, such as a ``bool``, a text in other case or an empty text.
        The errors of the clock are raised as for any request.
        """
        self._client._send(stop_audio(group))


class AsyncAudioStationsResource:
    """The radio stations of the clock. Use it as ``client.audio.stations``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def get(self) -> list[RadioStation]:
        """Return the radio stations of the clock, in the order that it lists them.

        The clock lists them in alphabetical order, whatever order they were set
        in (upstream documentation; also seen on ``awtrix-linux``). This needs
        the platform ``esp32s3``, ``tc002`` or ``linux``: an ``esp32`` (TC001)
        lacks the route, and ``UnsupportedFeatureError`` is raised before the
        request is sent. A radio is not needed (upstream documentation). That
        ``tc002`` and ``linux`` are on the list rests on a decision of the owner
        and on a probe of ``awtrix-linux``. The answer must hold a list of
        stations, otherwise ``InvalidResponseError`` is raised.
        """
        return await self._client._send(get_stations())

    async def replace(
        self, stations: list[RadioStation] | tuple[RadioStation, ...]
    ) -> None:
        """Replace the WHOLE list of radio stations with ``stations``.

        Every station that is not in ``stations`` is removed, and an empty list
        clears the list. The clock lists the stations in alphabetical order,
        whatever order they are given in (upstream documentation; also seen on
        ``awtrix-linux``), so a list that is read back can differ in order from
        the one that was sent. Only the name and the URL are sent.

        ``stations`` is a list or a tuple of ``RadioStation``. ``ValueError`` is
        raised for anything else, for a name or URL that is not text and for one
        with a control character; the message names the index and the field,
        never the value. The clock refuses the rest with ``InvalidValueError``:
        more than 32 stations, a name of more than 24 characters, a URL of more
        than 255 or one that is not ``http://`` or ``https://``, and a name that
        is used twice. A change that the clock applied but could not save raises
        ``NotPersistedError``, and it is not retried. This needs the platform
        ``esp32s3``, ``tc002`` or ``linux``, as for ``get``.

        A station that was read from a clock without a name or a URL cannot be
        passed back: ``ValueError`` is raised for it.
        """
        await self._client._send(replace_stations(stations))


class AsyncAudioMelodiesResource:
    """The stored melodies of the clock. Use it as ``client.audio.melodies``.

    Nothing here plays a sound. A melody is only stored, listed or deleted.
    """

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def list(self) -> MelodyList:
        """Return the stored melodies with their text, and the storage that is used.

        Every melody has its name, the stored text, its size, the number of
        notes and the duration. A melody that the clock cannot read is listed
        with ``valid=False`` and ``error`` and ``index`` (upstream
        documentation; not seen on ``awtrix-linux``, which refuses a text that
        it cannot read when it is saved). ``used_bytes`` and ``total_bytes``
        count the whole storage, which the melodies share with other files. The
        list was not in alphabetical order on ``awtrix-linux``; do not rely on
        an order. The answer must
        hold a list of melodies, otherwise ``InvalidResponseError`` is raised.
        This only reads. It needs no feature of the clock.
        """
        return await self._client._send(list_melodies())

    async def save(self, name: str, rtttl: str) -> bool:
        """Save the melody ``name`` with the RTTTL text ``rtttl``.

        Returns ``True`` if the melody is new (201) and ``False`` if it replaced
        one (200); both were seen on ``awtrix-linux``. Any other success status
        and an answer in which ``ok`` is not true raise ``InvalidResponseError``.
        Nothing is played.

        The clock puts the name in front of the text: ``d=4,o=5,b=100:e,c`` is
        stored as ``name:d=4,o=5,b=100:e,c``, and the title of a text with a
        title, or with an empty one, is replaced by the name (seen on
        ``awtrix-linux``; the upstream documentation says the same). Listing the
        melodies returns the stored text, not the text that was sent. The limit
        of 512 characters counts the stored text, which is the text after the
        title has been set to the name (seen on ``awtrix-linux``).

        ``ValueError`` is raised, before anything is sent, for a ``name`` that is
        no text or does not match ``[A-Za-z0-9_-]{1,24}``, and for an ``rtttl``
        that is no text or cannot be written as UTF-8, such as one with a lone
        surrogate. The messages never hold the values. The clock refuses the
        rest with ``InvalidValueError``, whose ``field`` is ``rtttl``: an empty
        text, a stored text of more than 512 characters and a text that is not
        RTTTL. The message of the clock gives the reason and the position.

        Saving under the name of a stored MP3 raises ``ConflictError`` with the
        code ``nameTaken`` (409; seen on ``awtrix-linux``), as an MP3 and a
        melody never share a name. It is not retried. A clock whose storage
        cannot be written answers 507, raised as ``InsufficientStorageError`` (the
        upstream documentation names a full storage; seen on ``awtrix-linux`` only
        with a melody folder that cannot be written, where the melody was not
        stored; a read-only data folder alone gave no 507 there) or
        ``NotPersistedError``. A clock that is busy is
        retried, and ``DeviceBusyError`` is raised if it stays so. No feature of
        the clock is checked first.
        """
        return await self._client._send(save_melody(name, rtttl))

    async def delete(self, name: str) -> None:
        """Delete the melody ``name``.

        ``ValueError`` is raised, before anything is sent, for a ``name`` that
        is no text or does not match ``[A-Za-z0-9_-]{1,24}``; the message never
        holds the name. A melody that does not exist raises ``NotFoundError``
        (404, ``melody not found``; seen on ``awtrix-linux``, also for the
        second delete of the same name). The error is not hidden, so a delete is
        not idempotent. With a melody folder that could not be written, a delete
        answered 404 ``melody not found`` while the melody stayed listed (seen on
        ``awtrix-linux``). A 2xx status other than 200 is raised as ``ApiError``.
        Nothing is played.
        """
        await self._client._send(delete_melody(name))


class AsyncAudioMp3Resource:
    """The MP3 files of the clock. Use it as ``client.audio.mp3``.

    Nothing here plays a sound. A file is only stored, listed, renamed or deleted.
    """

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def list(self) -> Mp3List:
        """Return the MP3 files of the clock, the sounds of its scripts and the storage.

        ``files`` are the MP3 files that were uploaded, as the clock names them,
        with the ``.mp3`` ending (unlike the names that ``delete`` and ``rename``
        take). ``scripts`` has one entry for every script folder with at least
        one sound (upstream documentation; a script without a sound folder was not
        listed on ``awtrix-linux``): its name, its ``@name`` title (the script name if it has none),
        ``orphan`` for sounds whose script was deleted, and the sounds. The
        ``orphan`` and ``title`` fields were seen on ``awtrix-linux``. The list
        was not sorted there; do not rely on an order. ``used_bytes`` and
        ``total_bytes`` count the whole storage, which the MP3 files share with
        melodies (seen on ``awtrix-linux``) and, according to the upstream
        documentation, with icons and scripts. The answer must hold a list of files,
        otherwise ``InvalidResponseError`` is raised. This only reads and plays
        nothing. It needs no feature of the clock.
        """
        return await self._client._send(list_mp3s())

    async def upload(self, source: Mp3Source, name: str | None = None) -> None:
        """Upload an MP3 file under ``name``, replacing one of that name.

        ``source`` is a path (``str`` or ``os.PathLike``) or the data itself as
        ``bytes``, ``bytearray`` or ``memoryview``. A ``str`` is always a path,
        never the content. Without ``name``, a path gives its stem
        (``ding.mp3`` becomes ``ding``); bytes need a ``name``. The name has no
        ``.mp3`` ending and matches ``[A-Za-z0-9_-]{1,32}``. The name is checked
        before a file is read.

        ``ValueError`` is raised, before anything is sent, for bytes without a
        name, a name or a stem that is not valid, a name that ends with ``.mp3``
        and a source of another type. The messages never hold the path, the name
        or the data. A file that is missing raises ``FileNotFoundError``, a
        directory ``IsADirectoryError``, and other problems of reading the file
        ``OSError``. The file is read completely into memory, and the request
        body is built from it in memory, so a file read from a path or ``bytes``
        is held twice, and ``bytearray`` or ``memoryview`` data three times,
        while it is sent. Nothing about the content is checked here and no size
        limit applies: the clock decides and answers a body that is too large
        with 413. ``awtrix-linux`` took a file of 4 MiB and refused a file of
        8 MiB and above with 413 (``PayloadTooLargeError``); its message names
        8388608 bytes. A raw socket also got a clean 413 there for bodies of 16
        and 64 MiB, and an upload of 16 MiB through this client raised
        ``PayloadTooLargeError``. Other sizes above 8 MiB were not run through
        this client.

        The clock stores nothing and answers 415 if the data is not an MP3,
        which is raised as ``ApiError`` with the status 415. Empty data, text
        and a WAV header were refused so on ``awtrix-linux``, which took four
        bytes of an MP3 frame header and an ID3 header followed by zeros.
        A name that a melody has raises ``ConflictError`` with the code
        ``nameTaken`` (409; seen on ``awtrix-linux``) and is not retried, as an
        MP3 file and a melody never share a name. An MP3 file of that name is
        replaced (200; seen on ``awtrix-linux``, where a refused replacement left
        the old file in place), so this returns ``None`` whether it was new or
        not. A clock that cannot store the file answers 507, raised as
        ``InsufficientStorageError`` (seen on ``awtrix-linux`` with an MP3 folder
        that cannot be written). A clock that is busy is retried with the same
        bytes, and ``DeviceBusyError`` is raised if it stays so.

        A request that times out is never retried, and the file may have been
        stored all the same: ``RequestTimeout`` can be raised for an upload that
        succeeded. The longer ``upload_timeout`` of the client applies. Nothing is
        played. The upstream documentation says that every platform stores MP3
        files, and that a TC001 does not play them (not seen on a clock).
        """
        data, checked = await read_source_async(source, name)
        await self._client._send(upload_mp3(data, checked))

    async def delete(self, name: str) -> None:
        """Delete the MP3 file ``name``, which is given without ``.mp3``.

        ``ValueError`` is raised, before anything is sent, for a name that is no
        text, ends with ``.mp3`` or does not match ``[A-Za-z0-9_-]{1,32}``; the
        message never holds the name. A file that does not exist raises
        ``NotFoundError`` (404, ``no such MP3``; seen on ``awtrix-linux``, also
        for the second delete of the same name and for the name of a melody), so
        a delete is not idempotent. Names are case sensitive there. With an MP3
        folder that could not be written, a delete answered 404 ``no such MP3``
        while the file stayed listed (seen on ``awtrix-linux``). Alarms,
        notifications and scripts that play the name are not changed (upstream
        documentation, given for rename). Nothing is played.
        """
        await self._client._send(delete_mp3(name))

    async def rename(self, old: str, new: str) -> None:
        """Rename the MP3 file ``old`` to ``new``, both given without ``.mp3``.

        ``ValueError`` is raised, before anything is sent, for a name that is no
        text, ends with ``.mp3`` or does not match ``[A-Za-z0-9_-]{1,32}``; the
        messages never hold the names. An unknown ``old`` raises
        ``NotFoundError`` (404; seen on ``awtrix-linux``, also if ``old`` and
        ``new`` are the same). A ``new`` that an MP3 file or a melody has raises
        ``ConflictError`` with the code ``nameTaken`` (409, ``field`` ``to``; seen
        on ``awtrix-linux``) and is not retried. Renaming a file to its own name
        succeeded there and changed nothing. Only the file is renamed: alarms,
        notifications and scripts that play the old name stay silent until they
        are changed (upstream documentation). The sounds in the folder of a
        script cannot be renamed (upstream documentation). With an MP3 folder
        that could not be written, the clock answered 500 (seen on
        ``awtrix-linux``), which is raised as ``ApiError``. Nothing is played.
        """
        await self._client._send(rename_mp3(old, new))


class AsyncAudioResource:
    """The audio of the clock. Use it as ``client.audio``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client
        self.stations = AsyncAudioStationsResource(client)
        self.melodies = AsyncAudioMelodiesResource(client)
        self.mp3 = AsyncAudioMp3Resource(client)

    async def state(self) -> AudioState:
        """Return the audio state: the radio, the apps, the alerts and the stations.

        This only reads. It is silent and plays nothing. It needs no feature of
        the clock. The upstream documentation says that it works on every
        platform and that an ESP32 reports zeros and an empty list of stations.
        Only ``awtrix-linux`` was seen answering it, and no ESP32 was.
        """
        return await self._client._send(get_audio_state())

    async def play(self, sound: SoundInput) -> None:
        """Play ``sound`` on the clock. This makes a noise on a real clock.

        ``sound`` is the name of a stored sound, a ``Sound`` or a list of one to
        four of them, as for the sound of a notification. According to the
        upstream documentation (not seen on a clock, as awtrix-linux has no
        audio), it plays as an alert and replaces an alert that is playing, and
        with ``loop=True`` on the ``Sound`` it repeats until ``stop`` is called
        or a new alert replaces it. A list plays the first entry that the clock
        can play (upstream documentation; not seen on a clock). A station can
        only be played alone, not in a list, and upstream says that ``loop``
        does not work with a station, so ``Sound.station`` has no ``loop``.
        ``nextBar`` cannot be sent.

        This returns once the clock has accepted the sound. That is not the
        same as heard: according to the upstream documentation (not seen on a
        clock), a file that is downloaded or a station that is tuned in can
        still fail afterwards, and the clock then reports it in ``alert.error``
        or ``radio.error`` of ``state``.

        ``ValueError`` is raised, before anything is sent, for ``None``, an
        empty text, an empty list, a list of more than four entries, a list in
        a list, an entry that is neither a text nor a ``Sound``, and a station
        in a list. The message never holds the value. A list is checked again
        and copied when ``play`` is called, so a change to it afterwards is not
        seen. The clock refuses the rest with ``InvalidValueError``, such as an
        empty entry in a list. A clock that cannot play the sound answers
        ``UnavailableError``, which is not retried. Only a clock that is busy is
        retried, and ``DeviceBusyError`` is raised if it stays so.
        ``NotFoundError`` and the other errors of the clock are passed on. No
        feature of the clock is checked first.
        """
        await self._client._send(play_sound(sound))

    async def play_clip(self, source: ClipSource) -> None:
        """Play a WAV or MP3 recording once, as an alert.

        This makes a noise on a real clock.

        ``source`` is a path (``str`` or ``os.PathLike``) or the recording itself
        as ``bytes``, ``bytearray`` or ``memoryview``. A ``str`` is always a path,
        never the content. The type is taken from the first bytes: ``audio/wav``
        for ``RIFF`` and ``WAVE``, ``audio/mpeg`` for an ID3 tag or a frame sync
        and ``application/octet-stream`` for anything else, which the clock then
        judges itself and refuses with ``InvalidValueError`` (422) if it cannot
        play it.

        According to the upstream documentation (not seen on a clock), a WAV file
        is 16-bit PCM, mono or stereo, at 16000, 22050, 24000, 32000, 44100 or
        48000 Hz, an MP3 file is MPEG-1, 2 or 2.5 layer III, and the clip plays like
        an alert: at the volume of the clock times the alert volume, replacing an
        alert that is playing, without a queue. The upstream documentation also
        says that a clock answers 200 once it has accepted the clip, which is not
        the same as heard.

        The clock needs the capability flag ``audio.clip``, otherwise
        ``UnsupportedFeatureError`` is raised before anything is sent. Not seen
        on a clock: ``awtrix-linux`` reports the flag as false, and to a raw
        request its route answered 503 (``UnavailableError``, ``no clip
        playback``, not retried) for every body that it read, also for one of
        exactly 2 MiB.

        The size is limited to 2 MiB (2097152 bytes): ``PayloadTooLargeError`` is
        raised before anything is sent for more, and a file is read for at most
        one byte more than that. ``ValueError`` is raised, before anything is
        sent, for empty data and for a source of another type; the messages never
        hold the path or the data. A file that is missing raises
        ``FileNotFoundError``, a directory ``IsADirectoryError``, and other
        problems of reading it ``OSError``. A clock that is busy is retried, and
        ``DeviceBusyError`` is raised if it stays so. No confirmation is asked
        for, and ``None`` is returned.
        """
        await self._client._send(play_clip(await _read_clip_async(source)))

    async def stop(self, group: Literal["alert", "app", "radio"] | None = None) -> None:
        """Stop what is playing: one ``group``, or everything if it is ``None``.

        ``"alert"`` stops the alert that is playing, ``"app"`` every sound of the
        scripts and ``"radio"`` the radio (upstream documentation). ``None``
        sends ``{}`` and stops everything. Stopping with nothing playing is
        answered with success; this was seen on ``awtrix-linux``, which has no
        audio. No platform is checked, so ``"radio"`` is sent to a clock without
        a radio too.

        ``ValueError`` is raised, before anything is sent, for any other
        ``group``, such as a ``bool``, a text in other case or an empty text.
        The errors of the clock are raised as for any request.
        """
        await self._client._send(stop_audio(group))
