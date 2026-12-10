"""The ``audio`` methods of the clients."""

from typing import TYPE_CHECKING, Literal

from awtrixng._requests.audio import (
    delete_melody,
    get_audio_state,
    get_stations,
    list_melodies,
    play_sound,
    replace_stations,
    save_melody,
    stop_audio,
)
from awtrixng.models.audio import AudioState, MelodyList, RadioStation
from awtrixng.models.sound import SoundInput

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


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


class AudioResource:
    """The audio of the clock. Use it as ``client.audio``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client
        self.stations = AudioStationsResource(client)
        self.melodies = AudioMelodiesResource(client)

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


class AsyncAudioResource:
    """The audio of the clock. Use it as ``client.audio``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client
        self.stations = AsyncAudioStationsResource(client)
        self.melodies = AsyncAudioMelodiesResource(client)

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
