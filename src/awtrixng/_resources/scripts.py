"""The ``scripts`` methods of the clients."""

from collections.abc import Mapping
from typing import TYPE_CHECKING

from pydantic import JsonValue

from awtrixng._requests.apps import delete_app
from awtrixng._requests.scripts import (
    delete_script_sound,
    delete_script_sounds,
    get_script_config,
    get_script_data,
    get_script_source,
    get_shared_values,
    install_script,
    list_script_sounds,
    reword_sound_error,
    update_script,
    update_script_config,
    update_script_data,
    upload_script_sound,
)
from awtrixng._resources.audio import Mp3Source, read_source, read_source_async
from awtrixng.models.apps import ScriptConfig, ScriptResult, SharedValue
from awtrixng.models.audio import ScriptSoundList
from awtrixng.models.names import check_app_name

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


class ScriptSoundsResource:
    """The sounds in the folder of a script. Use it as ``client.scripts.sounds``.

    Nothing here plays a sound. A sound is only listed, stored or deleted. The
    sounds of a script are kept apart from the MP3 files of ``client.audio.mp3``,
    and a script that is deleted leaves them behind: see ``scripts.remove``.
    """

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def list(self, name: str) -> ScriptSoundList:
        """Return the sounds of the script ``name``, with their sizes and hashes.

        A script without sounds gives an empty ``files``. ``used_bytes`` and
        ``total_bytes`` count the whole storage of the clock, and the sounds were
        not sorted on ``awtrix-linux``: do not rely on an order. The ``sha256``
        of a sound matched the SHA-256 of the bytes that were uploaded (seen on
        ``awtrix-linux``), so a sound that is already there can be left out of an
        upload.

        ``name`` follows the rule of the name of an app: 1 to 32 letters, digits,
        underscores or hyphens, and not one of ``active``, ``next``, ``previous``
        and ``order``. ``ValueError`` is raised, before anything is sent, for a
        name that does not; the message never holds the name, except one of the
        four reserved words. The clock refused the same names with 400
        (``BadRequestError``, code ``invalidName``, seen on ``awtrix-linux``) and
        told ``Foo`` and ``foo`` apart.

        The sounds are listed for an installed script and also for one that was
        deleted and left its sounds behind (seen). ``NotFoundError`` (404, ``no
        such script``, seen) is raised if the clock has neither the script nor a
        sound of it, also for ``Time`` and ``Date``. The answer must hold a list
        of files, otherwise ``InvalidResponseError`` is raised. After a restart with
        scripting switched off and the script still installed, the list, an upload
        and a delete were answered as usual (seen on ``awtrix-linux``). With a
        login set, the clock answers 401 (``AuthenticationError``, seen). A busy
        clock is retried. This only reads and plays nothing.
        """
        return self._client._send(list_script_sounds(name))

    def upload(self, name: str, source: Mp3Source, sound: str | None = None) -> None:
        """Upload a sound to the script ``name``, replacing one of the same name.

        ``source`` is a path (``str`` or ``os.PathLike``) or the data itself as
        ``bytes``, ``bytearray`` or ``memoryview``. A ``str`` is always a path,
        never the content. Without ``sound``, a path gives its stem
        (``boost.mp3`` becomes ``boost``); bytes need a ``sound``. The sound has
        no ``.mp3`` ending and matches ``[A-Za-z0-9_-]{1,32}``.

        ``ValueError`` is raised, before anything is sent, for a ``name`` that is
        refused (see ``list``), for bytes without a ``sound``, a ``sound`` or a
        stem that is not valid, a ``sound`` that ends with ``.mp3`` and a source
        of another type. The name of the script is checked first, then the sound,
        and a file is read last. The messages never hold the path, the names or
        the data. A file that is missing raises ``FileNotFoundError``, a
        directory ``IsADirectoryError``, and other problems of reading the file
        ``OSError``. The file is read completely into memory, and the request
        body is built from it in memory, so a file read from a path or ``bytes``
        is held twice, and ``bytearray`` or ``memoryview`` data three times,
        while it is sent. Nothing about the content is checked here and no size
        limit applies: the clock decides.

        The script must be installed: ``NotFoundError`` (404, ``no such script``,
        seen) is raised for one that is not, also if it left sounds behind. The
        clock stores nothing and answers 415 if the data is not an MP3, which is
        raised as ``ApiError`` with the status 415; only the first bytes are
        looked at (seen on ``awtrix-linux``: data that starts with ``ID3`` or with
        an MP3 frame header was taken, empty data, a single byte, text and a WAV
        header were refused). A sound of the same name is replaced and this
        returns ``None`` either way. A body above 8 MiB (8388608 bytes, headers
        of the multipart body included) raises ``PayloadTooLargeError`` (413),
        and a sound that does not fit in the storage ``InsufficientStorageError``
        (507, ``write failed``), which keeps the sound that was there before
        (seen). A folder that could not be written was answered with 507 as well.
        A script can hold more than 400 sounds there; no limit of their number
        was met. A busy clock is retried with the same bytes.

        A request that times out is never retried, and the sound may have been
        stored all the same: ``RequestTimeout`` can be raised for an upload that
        succeeded. The longer ``upload_timeout`` of the client applies. Nothing
        is played.
        """
        check_app_name(name)
        try:
            data, checked = read_source(source, sound)
        except ValueError as error:
            raise reword_sound_error(error) from None
        self._client._send(upload_script_sound(name, data, checked))

    def delete(self, name: str, sound: str) -> None:
        """Delete the sound ``sound`` of the script ``name``, given without ``.mp3``.

        ``ValueError`` is raised, before anything is sent, for a ``name`` that is
        refused (see ``list``) and for a ``sound`` that is no text, ends with
        ``.mp3`` or does not match ``[A-Za-z0-9_-]{1,32}``; the messages never
        hold the names.

        The script need not be installed: the sounds that a deleted script left
        behind are deleted the same way (seen on ``awtrix-linux``). A sound that
        is not there raises ``NotFoundError`` (404, ``no such MP3``, seen), also
        for the second delete of the same sound and for a script that is not
        there, so **this is not idempotent**; use ``delete_all`` for a call that
        can be repeated. The folder of the script goes with its last sound. With
        a folder that could not be written, the clock answered 404 ``no such
        MP3`` while the sound stayed listed (seen). A sound that is playing is
        stopped (upstream documentation). Nothing is played.
        """
        self._client._send(delete_script_sound(name, sound))

    def delete_all(self, name: str) -> None:
        """Delete all the sounds of the script ``name``, and the folder of them.

        The script stays installed. ``ValueError`` is raised, before anything is
        sent, for a ``name`` that is refused (see ``list``).

        **This is idempotent:** the clock answered 200 when there was nothing to
        delete, for a script that is not installed and for a second call (seen on
        ``awtrix-linux``), so a typo in the name is not noticed. A name in
        another case is another script there. With a folder that could not be
        written, the clock answered 200 and left the sounds in place, so a list
        shows whether they are gone. A sound that is playing is stopped (upstream
        documentation). Nothing is played.
        """
        self._client._send(delete_script_sounds(name))


class ScriptsResource:
    """The scripts of the clock: reading, installing, updating, configuring and sharing them.

    Use it as ``client.scripts``. A script is a program in the Berry language
    that the clock keeps as an app.
    """

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client
        self.sounds = ScriptSoundsResource(client)

    def source(self, name: str) -> str:
        """Read the source of the script ``name`` as text.

        The text is exactly what the clock stores: no newline is changed, a byte
        order mark stays and nothing is stripped. ``awtrix-linux`` gave back the
        bytes of a source that had been installed, whatever they were (ASCII,
        accents, characters outside the BMP, a byte order mark, CRLF, a lone CR,
        tabs and a NUL), so a source can be installed again as it was read. An
        empty source is a valid answer. A source that is no valid UTF-8 raises
        ``InvalidResponseError``, which never holds the content; ``awtrix-linux``
        stored and returned such a source, such as the bytes of a compressed
        file.

        ``name`` follows the rule of the name of an app: 1 to 32 letters, digits,
        underscores or hyphens, and not one of ``active``, ``next``, ``previous``
        and ``order``. ``ValueError`` is raised, before anything is sent, for a
        name that does not, and for one that is no ``str``; the message never
        holds the name, except one of the four reserved words. The clock refused
        the same names with 400 (``BadRequestError``, code ``invalidName``, seen
        on ``awtrix-linux``), and it told ``Foo`` and ``foo`` apart.

        A script that does not exist raises ``NotFoundError`` (404, ``no such
        script``, seen), and so does the name of a built-in app such as
        ``Time``. A clock without scripting answers 503 (``UnavailableError``,
        ``no scripting``, upstream documentation; not seen), and one whose
        scripts run on a script host 409 (``ConflictError``, code
        ``scriptsOnHost``, upstream documentation; not seen). The route also
        answers while scripting is switched off, so that a script that made the
        clock unreachable can be read (upstream documentation, and seen on
        ``awtrix-linux`` after a restart with scripting off). With a login set,
        the clock answers 401 (``AuthenticationError``, seen). A busy clock is
        retried. This only reads. The whole source is held in memory.

        The source is not logged by this library. The name is part of the path,
        which the ``httpx`` logger writes at the level INFO and the debug log of
        the ``awtrixng`` logger holds with the method. The message of an error of
        the transport, such as a timeout, also holds the request path with the
        name.
        """
        return self._client._send(get_script_source(name))

    def install(self, name: str, source: str) -> ScriptResult:
        """Install the script ``name`` with ``source``, or replace the one of that name.

        ``source`` is sent as the UTF-8 encoding of the text, and nothing is
        changed: no newline is normalised, no byte order mark is added or
        removed, and nothing is stripped. ``awtrix-linux`` kept exactly these
        bytes (ASCII, accents, characters outside the BMP, a byte order mark,
        CRLF, a lone CR, tabs and a NUL). No size limit applies here: the clock
        decides, and ``awtrix-linux`` took 8 MiB (8388608 bytes) and refused
        16 MiB with 413 (``PayloadTooLargeError``). The whole source is held in
        memory while it is sent.

        **The call returning does not mean that the script works.** A script
        that does not compile, or that fails in its ``setup``, is installed all
        the same: the clock stores the source, keeps it after a restart (upstream
        documentation) and answers 200 with an ``error``. Nothing is raised for
        it, so the result must be checked with ``raise_for_error()``, which
        raises ``ScriptError`` with the message, the line and the hook, or its
        ``error`` must be read. The ``error`` of ``awtrix-linux`` had a
        ``message`` only for a script without a final ``return``, a ``message``
        and a ``line`` for a compile error, and a ``line`` and the ``hook``
        ``setup`` for an error in ``setup``. Installing a working script over one
        with an error cleared it. The ``message`` can hold the token of the
        source that the clock failed on, and so be as large as the source.
        With scripting switched off, the clock saves the source and answers
        ``error: null`` without having run it (seen on ``awtrix-linux`` after a
        restart).

        An empty ``source`` is refused by the clock with 422 (``InvalidValueError``,
        field ``source``); one of whitespace only was stored with an ``error``
        (seen). ``name`` follows the rule of the name of an app, as for
        ``source``. A name of a built-in app, such as ``Time``, is refused by the
        clock with 422 (``InvalidValueError``, field ``name``, seen). A clock in
        setup mode answers 403 (``ForbiddenError``, upstream documentation; not
        seen), one whose scripts run on a script host 409 (``ConflictError``, code
        ``scriptsOnHost``, upstream documentation; not seen) and one without
        scripting 503 (``UnavailableError``, upstream documentation; not seen).
        A full memory is answered with 507 (``InsufficientStorageError``, upstream
        documentation; not seen on ``awtrix-linux``, where scripts that were
        installed with the storage in use were answered with 200 and
        ``error: null`` and were missing from the files of ``/SCRIPTS``), and
        ``NotPersistedError`` is raised for one whose message says
        ``not saved yet``. With a login set, the clock answers 401
        (``AuthenticationError``, seen). A busy clock is retried with the same
        bytes.

        The normal timeout of the client applies. A request that times out is
        never sent again by the library, and the script may have been installed
        all the same. The same call can be repeated, as it installs the same
        source again.

        ``ValueError`` is raised, before anything is sent, for a ``name`` that is
        refused and for a ``source`` that is no ``str`` or cannot be written as
        UTF-8, such as one with a lone surrogate; the messages never hold the
        source or the name, except one of the four reserved words.

        The source is not logged by this library. The name is part of the path,
        which the ``httpx`` logger writes at the level INFO and the debug log of
        the ``awtrixng`` logger holds with the method. The message of an error of
        the transport, such as a timeout, also holds the request path with the
        name.
        """
        return self._client._send(install_script(name, source))

    def update(self, name: str, source: str, *, expected_source: str | None) -> None:
        """Replace the script ``name`` with ``source`` if it is unchanged.

        ``expected_source`` is the source that the caller read, and it is
        required: take it unmodified from ``scripts.source(name)``, as the clock
        compares it byte for byte (CRLF, a lone CR, a missing newline at the end,
        a byte order mark, a tab, a NUL and characters outside the BMP all
        matched on ``awtrix-linux``). ``None`` creates the script only if no
        script of that name exists. The clock checks and installs in one step, so
        of two calls with the same ``expected_source`` exactly one succeeds
        (seen on ``awtrix-linux``); the other raises ``ConflictError``. The
        call returns ``None``, and nothing about the script is reported: an error
        that happens when it runs later is not part of the answer, so read it from
        the app (``apps.list()``) if it matters. The settings of the app, such as
        whether it is enabled, stayed on ``awtrix-linux``.

        ``ConflictError`` has the code ``scriptChanged`` when the stored source is
        no longer ``expected_source``, and also when ``expected_source`` is
        ``None`` and the script exists. The two cannot be told apart: both answers
        are the same, and both mean that the script was not changed. A text as
        ``expected_source`` for a script that does not exist raises
        ``NotFoundError`` (404). A new source that does not compile or fails in
        its ``setup`` raises ``InvalidValueError`` (422, code ``validationFailed``)
        with the message of the compiler. For a script that exists, the message ends
        with ``old version restored`` and the old script is stored and kept; it
        ends with ``old version kept, restart`` if the old script did not compile
        either, and the old source stays. For a name that does not exist, the
        message has no such ending and nothing is stored. The error holds no line and no hook, and a field
        only for the name of a built-in app, such as ``Time``. An empty source
        raises the same error. A ``source`` that is the same as the stored one is
        answered with 200 also if it does not compile, as nothing is replaced.

        The clock must report the capability ``scriptUpdates``; if it does not,
        ``UnsupportedFeatureError`` is raised before anything is written, and
        this call never falls back to ``install``. No size limit applies here: the
        clock decides, and ``awtrix-linux`` refused a body of more than 8388608
        bytes with 413 (``PayloadTooLargeError``). Both texts are held in memory.
        A clock whose scripting is switched off answered 503 (``UnavailableError``,
        seen on ``awtrix-linux`` after a restart), also where ``source`` can still
        be read. 507 (``InsufficientStorageError``) and 409 with the code
        ``scriptsOnHost`` are upstream documentation and were not seen. With a
        login set, the clock answers 401 (``AuthenticationError``, seen). A busy
        clock is retried with the same bytes.

        **A repeated call is not safe.** A request that times out is never sent
        again by the library, and it may have been applied all the same. If it
        was, calling again with the same arguments raises ``ConflictError``, as
        the stored source is already the new one. Read the source and decide.

        ``ValueError`` is raised, before anything is sent, for a ``name`` that is
        refused, and for a ``source`` or an ``expected_source`` that is no ``str``
        (``expected_source`` may be ``None``) or cannot be written as UTF-8, such
        as one with a lone surrogate; the messages never hold a text or the name,
        except one of the four reserved words. Leaving out ``expected_source``
        raises ``TypeError``.

        The texts are not logged by this library. The name is part of the path,
        which the ``httpx`` logger writes at the level INFO and the debug log of
        the ``awtrixng`` logger holds with the method. The message of an error of
        the transport, such as a timeout, also holds the request path with the
        name.
        """
        self._client._send(update_script(name, source, expected_source=expected_source))

    def config(self, name: str) -> ScriptConfig:
        """Read the settings that the script ``name`` offers, with their values.

        A script declares settings as ``@config`` lines in its header, and the
        result lists them in the order of the header: the key that the script
        reads with ``store.get`` and that ``update_config`` sends, the ``type``
        (``bool``, ``text``, ``number``, ``slider``, ``select`` or ``color``), the
        label of the author, the optional ``help``, ``unit``, ``group``, ``hint``,
        limits and ``options``, the ``default`` and the ``value`` now. A ``color``
        is a number from 0 to 16777215, and ``value_as_color()`` of the field
        makes a ``Color`` of it. ``hint`` is gray text for an empty box: it is
        never a value and is never sent back. The ``value`` can differ from the
        ``default`` without a change by a client, as the script can store values
        of its own (seen on ``awtrix-linux``). A script without settings
        gives an empty ``fields`` and no error, and ``warnings`` lists the lines
        of the header that the clock could not read, which it skipped (seen).

        ``name`` follows the rule of the name of an app: 1 to 32 letters, digits,
        underscores or hyphens, and not one of ``active``, ``next``, ``previous``
        and ``order``. ``ValueError`` is raised, before anything is sent, for a
        name that does not, and for one that is no ``str``; the message never
        holds the name, except one of the four reserved words. The clock refused
        the same names with 400 (``BadRequestError``, code ``invalidName``, seen
        on ``awtrix-linux``). A script that does not exist raises
        ``NotFoundError`` (404, seen), and so does the name of a built-in app such
        as ``Time``, whose settings ``apps.builtin_config`` reads. A clock without
        scripting answers 503 (``UnavailableError``) and one whose scripts run on a
        script host 409 (``ConflictError``, code ``scriptsOnHost``); both are
        upstream documentation and were not seen. The route answered while
        scripting was switched off, and with a login set the clock answers 401
        (``AuthenticationError``, seen). A busy clock is retried. This only reads.

        The name is part of the path, which the ``httpx`` logger writes at the
        level INFO and the debug log of the ``awtrixng`` logger holds with the
        method. The message of an error of the transport, such as a timeout, also
        holds the request path with the name.
        """
        return self._client._send(get_script_config(name))

    def update_config(self, name: str, changes: Mapping[str, object]) -> ScriptResult:
        """Change settings of the script ``name`` and restart it.

        ``changes`` maps the key of a setting to its new value, such as
        ``{"who": "Ada", "tint": Color(0, 255, 0)}``. Only the keys that are
        given change, and the other settings and what the script stored keep
        their values. A value is a ``bool``, a ``str``, a whole number, a finite
        ``float``, a ``Color`` or an ``Hsv``; a color setting also takes a
        number from 0 to 16777215 or a text such as ``"#00FF00"``. Nothing is
        checked against the settings of the script: the clock does that, and
        ``config`` lists them.

        **Saving restarts the script**, as ``install`` does with its source:
        ``init`` and ``setup`` run again and see the new values, and what the
        script held in memory is dropped. On ``awtrix-linux`` a counter in an
        object of the script started again from 1, and the values that the
        script stored stayed. That subscriptions are dropped and that the app
        keeps its place in the rotation is upstream documentation; not seen.
        **The call returning does not mean that the script works again.** The
        restarted script can fail, and the clock answers 200 with its ``error``:
        check the result with ``raise_for_error()``, which raises
        ``ScriptError`` with the message, the line and the hook. On
        ``awtrix-linux`` a script that failed in ``setup`` had a ``line`` and
        the hook ``setup``, and a later change that made it work cleared the
        error. An empty mapping is refused with ``ValueError`` as it would
        restart the script and change nothing (seen).

        **All of the changes are applied, or none.** A change that the clock
        refuses raises ``InvalidValueError`` (422, code ``validationFailed``,
        the ``field`` is the key and the message says why: ``expected a
        string``, ``expected true or false``, ``expected a number``, ``expected
        a color``, ``not an option``, ``longer than 8 characters``). Nothing was
        written then and the script was not restarted (seen). The same error is
        raised for a key that the script did not declare (``unknown setting``)
        and for a script without settings (``no settings``). A ``number`` or a
        ``slider`` beyond its ``min`` or ``max`` is not refused: it is set to
        the nearest limit, as -5 and 100 became 1 and 60 for a range from 1 to
        60. A ``slider`` without limits is limited to 0 to 100. ``step`` was not
        applied, and a ``float`` was kept. A number setting without limits took
        any number up to 1e300, and only about ten significant digits were kept.
        For a color setting the clock changed a whole number beyond 0 to
        16777215 without a sign (-1 and 16777216 became 0), so a color should be
        sent as a ``Color``, an ``Hsv`` or text. A ``Color`` and an ``Hsv`` were
        stored as the number of the color, and so was ``"#RRGGBB"``. The text of
        a ``text`` setting is counted in characters, not bytes. ``hint`` is not
        a setting: sending it raises ``InvalidValueError`` like any key that is
        not declared.

        ``name`` is checked as for ``config``. ``ValueError`` is raised, before
        anything is sent, for a ``name`` that is refused and then for
        ``changes`` that are no mapping or empty, for a key that is no ``str``
        matching ``[A-Za-z_][A-Za-z0-9_]{0,23}`` and for a value of another
        type, among them ``None``, lists, mappings, ``bytes``, ``nan``, an
        infinity and text with a lone surrogate. The messages name the key, and
        never the value or a key that is refused. The body is built before the
        request, so a later change of ``changes`` is not seen.

        A script that does not exist raises ``NotFoundError`` (404), also for
        ``Time`` and ``Date``. A clock whose scripting is switched off answered
        503 (``UnavailableError``, ``scripting is off``, seen). A clock in setup
        mode answers 403 (``ForbiddenError``), a full memory 507
        (``InsufficientStorageError``, nothing changed) and one whose scripts
        run on a script host 409 (``ConflictError``, code ``scriptsOnHost``);
        these three are upstream documentation and were not seen. With a login
        set, the clock answers 401 (``AuthenticationError``, seen). A busy clock
        is retried with the same bytes. No capability is needed.

        The normal timeout of the client applies. A request that times out is
        never sent again by the library, and it may have been applied all the
        same. The same call can be repeated: it sets the same values and
        restarts the script once more.

        The values are not logged by this library. The name is part of the path,
        which the ``httpx`` logger writes at the level INFO and the debug log of
        the ``awtrixng`` logger holds with the method. The message of an error
        of the transport, such as a timeout, also holds the request path with
        the name.
        """
        return self._client._send(update_script_config(name, changes))

    def data(self, name: str) -> dict[str, JsonValue]:
        """Read what the script ``name`` stored with ``store.set``.

        The result maps each key to its value, in the types of JSON, as a plain
        ``dict``. It is empty for a script that stored nothing. The settings of
        the script are not in it, and a key that the script cleared with
        ``store.set(key, nil)`` is gone. The order of the keys is not the order
        of writing. A ``float`` has about six digits, and one without a fraction
        can come back as an ``int``. The data is kept when the clock restarts,
        unlike what scripts share. All of this was seen on ``awtrix-linux``.

        **The data can hold secrets** such as tokens and addresses. This library
        never logs the values and never puts them in a message.

        ``name`` follows the rule of the name of an app: 1 to 32 letters, digits,
        underscores or hyphens, and not ``active``, ``next``, ``previous`` or
        ``order``. ``ValueError`` is raised, before anything is sent, for a name
        that does not, and for one that is no ``str``. A script that does not
        exist raises ``NotFoundError`` (404, seen), also for ``Time``. A script
        that did not compile has no data and gives ``{}``. An answer that is no
        JSON object raises ``InvalidResponseError``.

        With scripting switched off, ``awtrix-linux`` still answered. The
        upstream documentation names 503 (``UnavailableError``), 507
        (``InsufficientStorageError``) and 409 (``ConflictError``,
        ``scriptsOnHost``) for other clocks; they were not seen. With a login
        set, the clock answers 401 (``AuthenticationError``, seen). A busy clock
        is retried. This only reads.

        The name is part of the path, which the ``httpx`` logger writes at the
        level INFO. The message of an error of the transport also holds it.
        """
        return self._client._send(get_script_data(name))

    def update_data(self, name: str, changes: Mapping[str, object]) -> ScriptResult:
        """Change what the script ``name`` stored, and restart it.

        ``changes`` maps a key to its new value, such as ``{"unl": 7, "best":
        [12, 40, 9, 0]}``. A key that is given is set, which adds it or replaces
        what was there, a value of ``None`` **removes** the key, and the keys
        that are not given keep their values. A nested ``dict`` replaces the
        stored one and is not merged. A key that the script declares as a
        setting is refused by the clock with ``InvalidValueError`` (422, the
        ``field`` is the key) and nothing is written. ``update_config`` changes
        settings.

        A value is ``None``, a ``bool``, a ``str`` without a NUL, a whole number
        from -2**63 to 2**63 - 1, a finite ``float`` of at most
        3.4028234663852886e38, or a ``list`` or a mapping of these, nested up to
        14 levels. Other types, such as ``Color``, ``bytes``, sets and tuples,
        are refused with ``ValueError``. What destroyed data on ``awtrix-linux``
        is refused as well: a NUL in a text or a key, a whole number beyond 64
        bits and a float beyond 32 bits. The clock keeps about 6 significant
        digits of a ``float``; this is not checked here. A body above the limit
        of the platform (8192 bytes for ``esp32`` and ``esp32s3``, 2 MiB for
        every platform but ``linux``) raises ``PayloadTooLargeError`` before it
        is sent; ``awtrix-linux`` is sent a body above 2 MiB, and it answers 413
        for one above 8 MiB. The 7 MiB that it kept are no limit of a clock.

        **Saving restarts the script**, also for a change of nothing, which is
        why an empty mapping is refused: ``init`` and ``setup`` run again and
        read the new values, and what the script held in memory is dropped. What
        it had shared is dropped too, and shared again if the script does it at
        its start. **The call returning does not mean that the script works
        again.** The restarted script can fail, and the clock answers 200 with
        its ``error`` and has saved the values: check the result with
        ``raise_for_error()``, which raises ``ScriptError``. The values are kept
        when the clock restarts. All of this was seen on ``awtrix-linux``.

        ``name`` is checked as for ``data``. ``ValueError`` is raised, before
        anything is sent, for a ``name`` that is refused and for ``changes`` that
        are refused: no mapping, empty, a key that is no ``str``, empty, with a
        NUL or not UTF-8, or a value that is refused. The messages name the key
        and never the value. The body is built before the request, so a later
        change of ``changes`` is not seen.

        A script that does not exist raises ``NotFoundError`` (404). A clock
        whose scripting is switched off answered 503 (``UnavailableError``,
        seen). 403 for the setup mode (``ForbiddenError``), 409
        (``ConflictError``, ``scriptsOnHost``) and 507
        (``InsufficientStorageError``, nothing changed) are upstream
        documentation and were not seen. With a login set, the clock answers 401
        (``AuthenticationError``, seen). A busy clock is retried with the same
        bytes. No capability is needed.

        A request that times out is never sent again, and it may have been
        applied all the same. The same call can be repeated: it sets the same
        values and restarts the script once more.

        The values can be secrets. They are not logged by this library and are
        not in its messages. The name is part of the path, which the ``httpx``
        logger writes at the level INFO, and the message of an error of the
        transport holds it.
        """
        return self._client._send(update_script_data(name, changes))

    def shared(self) -> list[SharedValue]:
        """Read the values that the scripts share with each other.

        The result lists a ``SharedValue`` for each key of each script that
        shares it, grouped by ``owner`` and sorted by ``key``, in the order of
        the bytes of the text (seen on ``awtrix-linux``: an owner with a capital
        letter came before every owner in small letters). It is empty if
        nothing is shared. Only the owner can change a value, and this call only
        reads. The types ``int``, ``real``, ``bool`` and ``string`` were all
        seen. A ``real`` that is not finite, or beyond what fits in 32 bits, has
        the value ``None``, and a ``real`` with no fraction can come as a whole
        number, so the ``type`` says what the script shared. ``age_ms`` grew with
        the time and was a whole number.

        **Nothing that is shared survives a restart of the clock** (seen),
        unlike the data of a script. A value is also dropped when its script is
        removed, saved again or restarted, by a change of its settings or of its
        data as well, and the script shares it again if it does so at its start.

        A clock without scripting answers 503 (``UnavailableError``, ``no
        scripting``), as ``awtrix-linux`` did while scripting was switched off.
        With a login set, the clock answers 401 (``AuthenticationError``, seen).
        A busy clock is retried. The route takes no query and no body. No
        capability is needed.

        The values can be secrets. This library never logs them and never puts
        them in a message.
        """
        return self._client._send(get_shared_values())

    def remove(self, name: str, *, sounds: bool = True) -> None:
        """Remove the script ``name``, and by default its sounds as well.

        **The sounds are removed by default.** ``apps.delete(name)`` alone erases
        the source and the stored data of a script and keeps its sounds, which a
        script that is installed again under the name uses (upstream
        documentation, seen on ``awtrix-linux``). This call sends two requests,
        in this order: ``DELETE /api/v1/apps/{name}``, then, if ``sounds`` is
        true, ``DELETE /api/v1/apps/script/{name}/sounds``. With ``sounds=False``
        only the first is sent and the call is ``apps.delete``.

        Both requests can be repeated: the clock answered 200 for a script that
        was not there, for a built-in name such as ``Date`` (which stays) and for
        a script without sounds. Nothing is looked at before, no 404 is caught
        and nothing is rolled back. If the first request fails, the second is not
        sent. If the second fails, its error is raised as it is, the script is
        already gone and its sounds are left; repeating the whole call is safe.
        A folder that could not be written was answered with 200 and the sounds
        stayed (seen), so ``sounds.list`` shows whether they are gone.

        ``sounds`` must be a ``bool``. ``ValueError`` is raised, and nothing is
        sent, for a ``sounds`` that is not, and for a ``name`` that is no text or
        that ``AppName`` refuses; the messages never hold the name, except one of
        the four reserved words.

        The call is two requests, so it can be half done: the app is gone and the
        sounds are left if the second request fails for any reason.
        """
        if not isinstance(sounds, bool):
            raise ValueError(  # noqa: TRY004
                f"sounds must be a bool, not {type(sounds).__name__}"
            )
        delete = delete_app(name)
        delete_sounds = delete_script_sounds(name) if sounds else None
        self._client._send(delete)
        if delete_sounds is not None:
            self._client._send(delete_sounds)


class AsyncScriptSoundsResource:
    """The sounds in the folder of a script. Use it as ``client.scripts.sounds``.

    Nothing here plays a sound. A sound is only listed, stored or deleted. The
    sounds of a script are kept apart from the MP3 files of ``client.audio.mp3``,
    and a script that is deleted leaves them behind: see ``scripts.remove``.
    """

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def list(self, name: str) -> ScriptSoundList:
        """Return the sounds of the script ``name``, with their sizes and hashes.

        A script without sounds gives an empty ``files``. ``used_bytes`` and
        ``total_bytes`` count the whole storage of the clock, and the sounds were
        not sorted on ``awtrix-linux``: do not rely on an order. The ``sha256``
        of a sound matched the SHA-256 of the bytes that were uploaded (seen on
        ``awtrix-linux``), so a sound that is already there can be left out of an
        upload.

        ``name`` follows the rule of the name of an app: 1 to 32 letters, digits,
        underscores or hyphens, and not one of ``active``, ``next``, ``previous``
        and ``order``. ``ValueError`` is raised, before anything is sent, for a
        name that does not; the message never holds the name, except one of the
        four reserved words. The clock refused the same names with 400
        (``BadRequestError``, code ``invalidName``, seen on ``awtrix-linux``) and
        told ``Foo`` and ``foo`` apart.

        The sounds are listed for an installed script and also for one that was
        deleted and left its sounds behind (seen). ``NotFoundError`` (404, ``no
        such script``, seen) is raised if the clock has neither the script nor a
        sound of it, also for ``Time`` and ``Date``. The answer must hold a list
        of files, otherwise ``InvalidResponseError`` is raised. After a restart with
        scripting switched off and the script still installed, the list, an upload
        and a delete were answered as usual (seen on ``awtrix-linux``). With a
        login set, the clock answers 401 (``AuthenticationError``, seen). A busy
        clock is retried. This only reads and plays nothing.
        """
        return await self._client._send(list_script_sounds(name))

    async def upload(
        self, name: str, source: Mp3Source, sound: str | None = None
    ) -> None:
        """Upload a sound to the script ``name``, replacing one of the same name.

        ``source`` is a path (``str`` or ``os.PathLike``) or the data itself as
        ``bytes``, ``bytearray`` or ``memoryview``. A ``str`` is always a path,
        never the content. Without ``sound``, a path gives its stem
        (``boost.mp3`` becomes ``boost``); bytes need a ``sound``. The sound has
        no ``.mp3`` ending and matches ``[A-Za-z0-9_-]{1,32}``.

        ``ValueError`` is raised, before anything is sent, for a ``name`` that is
        refused (see ``list``), for bytes without a ``sound``, a ``sound`` or a
        stem that is not valid, a ``sound`` that ends with ``.mp3`` and a source
        of another type. The name of the script is checked first, then the sound,
        and a file is read last. The messages never hold the path, the names or
        the data. A file that is missing raises ``FileNotFoundError``, a
        directory ``IsADirectoryError``, and other problems of reading the file
        ``OSError``. The file is read completely into memory, and the request
        body is built from it in memory, so a file read from a path or ``bytes``
        is held twice, and ``bytearray`` or ``memoryview`` data three times,
        while it is sent. Nothing about the content is checked here and no size
        limit applies: the clock decides.

        The script must be installed: ``NotFoundError`` (404, ``no such script``,
        seen) is raised for one that is not, also if it left sounds behind. The
        clock stores nothing and answers 415 if the data is not an MP3, which is
        raised as ``ApiError`` with the status 415; only the first bytes are
        looked at (seen on ``awtrix-linux``: data that starts with ``ID3`` or with
        an MP3 frame header was taken, empty data, a single byte, text and a WAV
        header were refused). A sound of the same name is replaced and this
        returns ``None`` either way. A body above 8 MiB (8388608 bytes, headers
        of the multipart body included) raises ``PayloadTooLargeError`` (413),
        and a sound that does not fit in the storage ``InsufficientStorageError``
        (507, ``write failed``), which keeps the sound that was there before
        (seen). A folder that could not be written was answered with 507 as well.
        A script can hold more than 400 sounds there; no limit of their number
        was met. A busy clock is retried with the same bytes.

        A request that times out is never retried, and the sound may have been
        stored all the same: ``RequestTimeout`` can be raised for an upload that
        succeeded. The longer ``upload_timeout`` of the client applies. Nothing
        is played.
        """
        check_app_name(name)
        try:
            data, checked = await read_source_async(source, sound)
        except ValueError as error:
            raise reword_sound_error(error) from None
        await self._client._send(upload_script_sound(name, data, checked))

    async def delete(self, name: str, sound: str) -> None:
        """Delete the sound ``sound`` of the script ``name``, given without ``.mp3``.

        ``ValueError`` is raised, before anything is sent, for a ``name`` that is
        refused (see ``list``) and for a ``sound`` that is no text, ends with
        ``.mp3`` or does not match ``[A-Za-z0-9_-]{1,32}``; the messages never
        hold the names.

        The script need not be installed: the sounds that a deleted script left
        behind are deleted the same way (seen on ``awtrix-linux``). A sound that
        is not there raises ``NotFoundError`` (404, ``no such MP3``, seen), also
        for the second delete of the same sound and for a script that is not
        there, so **this is not idempotent**; use ``delete_all`` for a call that
        can be repeated. The folder of the script goes with its last sound. With
        a folder that could not be written, the clock answered 404 ``no such
        MP3`` while the sound stayed listed (seen). A sound that is playing is
        stopped (upstream documentation). Nothing is played.
        """
        await self._client._send(delete_script_sound(name, sound))

    async def delete_all(self, name: str) -> None:
        """Delete all the sounds of the script ``name``, and the folder of them.

        The script stays installed. ``ValueError`` is raised, before anything is
        sent, for a ``name`` that is refused (see ``list``).

        **This is idempotent:** the clock answered 200 when there was nothing to
        delete, for a script that is not installed and for a second call (seen on
        ``awtrix-linux``), so a typo in the name is not noticed. A name in
        another case is another script there. With a folder that could not be
        written, the clock answered 200 and left the sounds in place, so a list
        shows whether they are gone. A sound that is playing is stopped (upstream
        documentation). Nothing is played.
        """
        await self._client._send(delete_script_sounds(name))


class AsyncScriptsResource:
    """The scripts of the clock: reading, installing, updating, configuring and sharing them.

    Use it as ``client.scripts``. A script is a program in the Berry language
    that the clock keeps as an app.
    """

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client
        self.sounds = AsyncScriptSoundsResource(client)

    async def source(self, name: str) -> str:
        """Read the source of the script ``name`` as text.

        The text is exactly what the clock stores: no newline is changed, a byte
        order mark stays and nothing is stripped. ``awtrix-linux`` gave back the
        bytes of a source that had been installed, whatever they were (ASCII,
        accents, characters outside the BMP, a byte order mark, CRLF, a lone CR,
        tabs and a NUL), so a source can be installed again as it was read. An
        empty source is a valid answer. A source that is no valid UTF-8 raises
        ``InvalidResponseError``, which never holds the content; ``awtrix-linux``
        stored and returned such a source, such as the bytes of a compressed
        file.

        ``name`` follows the rule of the name of an app: 1 to 32 letters, digits,
        underscores or hyphens, and not one of ``active``, ``next``, ``previous``
        and ``order``. ``ValueError`` is raised, before anything is sent, for a
        name that does not, and for one that is no ``str``; the message never
        holds the name, except one of the four reserved words. The clock refused
        the same names with 400 (``BadRequestError``, code ``invalidName``, seen
        on ``awtrix-linux``), and it told ``Foo`` and ``foo`` apart.

        A script that does not exist raises ``NotFoundError`` (404, ``no such
        script``, seen), and so does the name of a built-in app such as
        ``Time``. A clock without scripting answers 503 (``UnavailableError``,
        ``no scripting``, upstream documentation; not seen), and one whose
        scripts run on a script host 409 (``ConflictError``, code
        ``scriptsOnHost``, upstream documentation; not seen). The route also
        answers while scripting is switched off, so that a script that made the
        clock unreachable can be read (upstream documentation, and seen on
        ``awtrix-linux`` after a restart with scripting off). With a login set,
        the clock answers 401 (``AuthenticationError``, seen). A busy clock is
        retried. This only reads. The whole source is held in memory.

        The source is not logged by this library. The name is part of the path,
        which the ``httpx`` logger writes at the level INFO and the debug log of
        the ``awtrixng`` logger holds with the method. The message of an error of
        the transport, such as a timeout, also holds the request path with the
        name.
        """
        return await self._client._send(get_script_source(name))

    async def install(self, name: str, source: str) -> ScriptResult:
        """Install the script ``name`` with ``source``, or replace the one of that name.

        ``source`` is sent as the UTF-8 encoding of the text, and nothing is
        changed: no newline is normalised, no byte order mark is added or
        removed, and nothing is stripped. ``awtrix-linux`` kept exactly these
        bytes (ASCII, accents, characters outside the BMP, a byte order mark,
        CRLF, a lone CR, tabs and a NUL). No size limit applies here: the clock
        decides, and ``awtrix-linux`` took 8 MiB (8388608 bytes) and refused
        16 MiB with 413 (``PayloadTooLargeError``). The whole source is held in
        memory while it is sent.

        **The call returning does not mean that the script works.** A script
        that does not compile, or that fails in its ``setup``, is installed all
        the same: the clock stores the source, keeps it after a restart (upstream
        documentation) and answers 200 with an ``error``. Nothing is raised for
        it, so the result must be checked with ``raise_for_error()``, which
        raises ``ScriptError`` with the message, the line and the hook, or its
        ``error`` must be read. The ``error`` of ``awtrix-linux`` had a
        ``message`` only for a script without a final ``return``, a ``message``
        and a ``line`` for a compile error, and a ``line`` and the ``hook``
        ``setup`` for an error in ``setup``. Installing a working script over one
        with an error cleared it. The ``message`` can hold the token of the
        source that the clock failed on, and so be as large as the source.
        With scripting switched off, the clock saves the source and answers
        ``error: null`` without having run it (seen on ``awtrix-linux`` after a
        restart).

        An empty ``source`` is refused by the clock with 422 (``InvalidValueError``,
        field ``source``); one of whitespace only was stored with an ``error``
        (seen). ``name`` follows the rule of the name of an app, as for
        ``source``. A name of a built-in app, such as ``Time``, is refused by the
        clock with 422 (``InvalidValueError``, field ``name``, seen). A clock in
        setup mode answers 403 (``ForbiddenError``, upstream documentation; not
        seen), one whose scripts run on a script host 409 (``ConflictError``, code
        ``scriptsOnHost``, upstream documentation; not seen) and one without
        scripting 503 (``UnavailableError``, upstream documentation; not seen).
        A full memory is answered with 507 (``InsufficientStorageError``, upstream
        documentation; not seen on ``awtrix-linux``, where scripts that were
        installed with the storage in use were answered with 200 and
        ``error: null`` and were missing from the files of ``/SCRIPTS``), and
        ``NotPersistedError`` is raised for one whose message says
        ``not saved yet``. With a login set, the clock answers 401
        (``AuthenticationError``, seen). A busy clock is retried with the same
        bytes.

        The normal timeout of the client applies. A request that times out is
        never sent again by the library, and the script may have been installed
        all the same. The same call can be repeated, as it installs the same
        source again.

        ``ValueError`` is raised, before anything is sent, for a ``name`` that is
        refused and for a ``source`` that is no ``str`` or cannot be written as
        UTF-8, such as one with a lone surrogate; the messages never hold the
        source or the name, except one of the four reserved words.

        The source is not logged by this library. The name is part of the path,
        which the ``httpx`` logger writes at the level INFO and the debug log of
        the ``awtrixng`` logger holds with the method. The message of an error of
        the transport, such as a timeout, also holds the request path with the
        name.
        """
        return await self._client._send(install_script(name, source))

    async def update(
        self, name: str, source: str, *, expected_source: str | None
    ) -> None:
        """Replace the script ``name`` with ``source`` if it is unchanged.

        ``expected_source`` is the source that the caller read, and it is
        required: take it unmodified from ``scripts.source(name)``, as the clock
        compares it byte for byte (CRLF, a lone CR, a missing newline at the end,
        a byte order mark, a tab, a NUL and characters outside the BMP all
        matched on ``awtrix-linux``). ``None`` creates the script only if no
        script of that name exists. The clock checks and installs in one step, so
        of two calls with the same ``expected_source`` exactly one succeeds
        (seen on ``awtrix-linux``); the other raises ``ConflictError``. The
        call returns ``None``, and nothing about the script is reported: an error
        that happens when it runs later is not part of the answer, so read it from
        the app (``apps.list()``) if it matters. The settings of the app, such as
        whether it is enabled, stayed on ``awtrix-linux``.

        ``ConflictError`` has the code ``scriptChanged`` when the stored source is
        no longer ``expected_source``, and also when ``expected_source`` is
        ``None`` and the script exists. The two cannot be told apart: both answers
        are the same, and both mean that the script was not changed. A text as
        ``expected_source`` for a script that does not exist raises
        ``NotFoundError`` (404). A new source that does not compile or fails in
        its ``setup`` raises ``InvalidValueError`` (422, code ``validationFailed``)
        with the message of the compiler. For a script that exists, the message ends
        with ``old version restored`` and the old script is stored and kept; it
        ends with ``old version kept, restart`` if the old script did not compile
        either, and the old source stays. For a name that does not exist, the
        message has no such ending and nothing is stored. The error holds no line and no hook, and a field
        only for the name of a built-in app, such as ``Time``. An empty source
        raises the same error. A ``source`` that is the same as the stored one is
        answered with 200 also if it does not compile, as nothing is replaced.

        The clock must report the capability ``scriptUpdates``; if it does not,
        ``UnsupportedFeatureError`` is raised before anything is written, and
        this call never falls back to ``install``. No size limit applies here: the
        clock decides, and ``awtrix-linux`` refused a body of more than 8388608
        bytes with 413 (``PayloadTooLargeError``). Both texts are held in memory.
        A clock whose scripting is switched off answered 503 (``UnavailableError``,
        seen on ``awtrix-linux`` after a restart), also where ``source`` can still
        be read. 507 (``InsufficientStorageError``) and 409 with the code
        ``scriptsOnHost`` are upstream documentation and were not seen. With a
        login set, the clock answers 401 (``AuthenticationError``, seen). A busy
        clock is retried with the same bytes.

        **A repeated call is not safe.** A request that times out is never sent
        again by the library, and it may have been applied all the same. If it
        was, calling again with the same arguments raises ``ConflictError``, as
        the stored source is already the new one. Read the source and decide.

        ``ValueError`` is raised, before anything is sent, for a ``name`` that is
        refused, and for a ``source`` or an ``expected_source`` that is no ``str``
        (``expected_source`` may be ``None``) or cannot be written as UTF-8, such
        as one with a lone surrogate; the messages never hold a text or the name,
        except one of the four reserved words. Leaving out ``expected_source``
        raises ``TypeError``.

        The texts are not logged by this library. The name is part of the path,
        which the ``httpx`` logger writes at the level INFO and the debug log of
        the ``awtrixng`` logger holds with the method. The message of an error of
        the transport, such as a timeout, also holds the request path with the
        name.
        """
        await self._client._send(
            update_script(name, source, expected_source=expected_source)
        )

    async def config(self, name: str) -> ScriptConfig:
        """Read the settings that the script ``name`` offers, with their values.

        A script declares settings as ``@config`` lines in its header, and the
        result lists them in the order of the header: the key that the script
        reads with ``store.get`` and that ``update_config`` sends, the ``type``
        (``bool``, ``text``, ``number``, ``slider``, ``select`` or ``color``), the
        label of the author, the optional ``help``, ``unit``, ``group``, ``hint``,
        limits and ``options``, the ``default`` and the ``value`` now. A ``color``
        is a number from 0 to 16777215, and ``value_as_color()`` of the field
        makes a ``Color`` of it. ``hint`` is gray text for an empty box: it is
        never a value and is never sent back. The ``value`` can differ from the
        ``default`` without a change by a client, as the script can store values
        of its own (seen on ``awtrix-linux``). A script without settings
        gives an empty ``fields`` and no error, and ``warnings`` lists the lines
        of the header that the clock could not read, which it skipped (seen).

        ``name`` follows the rule of the name of an app: 1 to 32 letters, digits,
        underscores or hyphens, and not one of ``active``, ``next``, ``previous``
        and ``order``. ``ValueError`` is raised, before anything is sent, for a
        name that does not, and for one that is no ``str``; the message never
        holds the name, except one of the four reserved words. The clock refused
        the same names with 400 (``BadRequestError``, code ``invalidName``, seen
        on ``awtrix-linux``). A script that does not exist raises
        ``NotFoundError`` (404, seen), and so does the name of a built-in app such
        as ``Time``, whose settings ``apps.builtin_config`` reads. A clock without
        scripting answers 503 (``UnavailableError``) and one whose scripts run on a
        script host 409 (``ConflictError``, code ``scriptsOnHost``); both are
        upstream documentation and were not seen. The route answered while
        scripting was switched off, and with a login set the clock answers 401
        (``AuthenticationError``, seen). A busy clock is retried. This only reads.

        The name is part of the path, which the ``httpx`` logger writes at the
        level INFO and the debug log of the ``awtrixng`` logger holds with the
        method. The message of an error of the transport, such as a timeout, also
        holds the request path with the name.
        """
        return await self._client._send(get_script_config(name))

    async def update_config(
        self, name: str, changes: Mapping[str, object]
    ) -> ScriptResult:
        """Change settings of the script ``name`` and restart it.

        ``changes`` maps the key of a setting to its new value, such as
        ``{"who": "Ada", "tint": Color(0, 255, 0)}``. Only the keys that are
        given change, and the other settings and what the script stored keep
        their values. A value is a ``bool``, a ``str``, a whole number, a finite
        ``float``, a ``Color`` or an ``Hsv``; a color setting also takes a
        number from 0 to 16777215 or a text such as ``"#00FF00"``. Nothing is
        checked against the settings of the script: the clock does that, and
        ``config`` lists them.

        **Saving restarts the script**, as ``install`` does with its source:
        ``init`` and ``setup`` run again and see the new values, and what the
        script held in memory is dropped. On ``awtrix-linux`` a counter in an
        object of the script started again from 1, and the values that the
        script stored stayed. That subscriptions are dropped and that the app
        keeps its place in the rotation is upstream documentation; not seen.
        **The call returning does not mean that the script works again.** The
        restarted script can fail, and the clock answers 200 with its ``error``:
        check the result with ``raise_for_error()``, which raises
        ``ScriptError`` with the message, the line and the hook. On
        ``awtrix-linux`` a script that failed in ``setup`` had a ``line`` and
        the hook ``setup``, and a later change that made it work cleared the
        error. An empty mapping is refused with ``ValueError`` as it would
        restart the script and change nothing (seen).

        **All of the changes are applied, or none.** A change that the clock
        refuses raises ``InvalidValueError`` (422, code ``validationFailed``,
        the ``field`` is the key and the message says why: ``expected a
        string``, ``expected true or false``, ``expected a number``, ``expected
        a color``, ``not an option``, ``longer than 8 characters``). Nothing was
        written then and the script was not restarted (seen). The same error is
        raised for a key that the script did not declare (``unknown setting``)
        and for a script without settings (``no settings``). A ``number`` or a
        ``slider`` beyond its ``min`` or ``max`` is not refused: it is set to
        the nearest limit, as -5 and 100 became 1 and 60 for a range from 1 to
        60. A ``slider`` without limits is limited to 0 to 100. ``step`` was not
        applied, and a ``float`` was kept. A number setting without limits took
        any number up to 1e300, and only about ten significant digits were kept.
        For a color setting the clock changed a whole number beyond 0 to
        16777215 without a sign (-1 and 16777216 became 0), so a color should be
        sent as a ``Color``, an ``Hsv`` or text. A ``Color`` and an ``Hsv`` were
        stored as the number of the color, and so was ``"#RRGGBB"``. The text of
        a ``text`` setting is counted in characters, not bytes. ``hint`` is not
        a setting: sending it raises ``InvalidValueError`` like any key that is
        not declared.

        ``name`` is checked as for ``config``. ``ValueError`` is raised, before
        anything is sent, for a ``name`` that is refused and then for
        ``changes`` that are no mapping or empty, for a key that is no ``str``
        matching ``[A-Za-z_][A-Za-z0-9_]{0,23}`` and for a value of another
        type, among them ``None``, lists, mappings, ``bytes``, ``nan``, an
        infinity and text with a lone surrogate. The messages name the key, and
        never the value or a key that is refused. The body is built before the
        request, so a later change of ``changes`` is not seen.

        A script that does not exist raises ``NotFoundError`` (404), also for
        ``Time`` and ``Date``. A clock whose scripting is switched off answered
        503 (``UnavailableError``, ``scripting is off``, seen). A clock in setup
        mode answers 403 (``ForbiddenError``), a full memory 507
        (``InsufficientStorageError``, nothing changed) and one whose scripts
        run on a script host 409 (``ConflictError``, code ``scriptsOnHost``);
        these three are upstream documentation and were not seen. With a login
        set, the clock answers 401 (``AuthenticationError``, seen). A busy clock
        is retried with the same bytes. No capability is needed.

        The normal timeout of the client applies. A request that times out is
        never sent again by the library, and it may have been applied all the
        same. The same call can be repeated: it sets the same values and
        restarts the script once more.

        The values are not logged by this library. The name is part of the path,
        which the ``httpx`` logger writes at the level INFO and the debug log of
        the ``awtrixng`` logger holds with the method. The message of an error
        of the transport, such as a timeout, also holds the request path with
        the name.
        """
        return await self._client._send(update_script_config(name, changes))

    async def data(self, name: str) -> dict[str, JsonValue]:
        """Read what the script ``name`` stored with ``store.set``.

        The result maps each key to its value, in the types of JSON, as a plain
        ``dict``. It is empty for a script that stored nothing. The settings of
        the script are not in it, and a key that the script cleared with
        ``store.set(key, nil)`` is gone. The order of the keys is not the order
        of writing. A ``float`` has about six digits, and one without a fraction
        can come back as an ``int``. The data is kept when the clock restarts,
        unlike what scripts share. All of this was seen on ``awtrix-linux``.

        **The data can hold secrets** such as tokens and addresses. This library
        never logs the values and never puts them in a message.

        ``name`` follows the rule of the name of an app: 1 to 32 letters, digits,
        underscores or hyphens, and not ``active``, ``next``, ``previous`` or
        ``order``. ``ValueError`` is raised, before anything is sent, for a name
        that does not, and for one that is no ``str``. A script that does not
        exist raises ``NotFoundError`` (404, seen), also for ``Time``. A script
        that did not compile has no data and gives ``{}``. An answer that is no
        JSON object raises ``InvalidResponseError``.

        With scripting switched off, ``awtrix-linux`` still answered. The
        upstream documentation names 503 (``UnavailableError``), 507
        (``InsufficientStorageError``) and 409 (``ConflictError``,
        ``scriptsOnHost``) for other clocks; they were not seen. With a login
        set, the clock answers 401 (``AuthenticationError``, seen). A busy clock
        is retried. This only reads.

        The name is part of the path, which the ``httpx`` logger writes at the
        level INFO. The message of an error of the transport also holds it.
        """
        return await self._client._send(get_script_data(name))

    async def update_data(
        self, name: str, changes: Mapping[str, object]
    ) -> ScriptResult:
        """Change what the script ``name`` stored, and restart it.

        ``changes`` maps a key to its new value, such as ``{"unl": 7, "best":
        [12, 40, 9, 0]}``. A key that is given is set, which adds it or replaces
        what was there, a value of ``None`` **removes** the key, and the keys
        that are not given keep their values. A nested ``dict`` replaces the
        stored one and is not merged. A key that the script declares as a
        setting is refused by the clock with ``InvalidValueError`` (422, the
        ``field`` is the key) and nothing is written. ``update_config`` changes
        settings.

        A value is ``None``, a ``bool``, a ``str`` without a NUL, a whole number
        from -2**63 to 2**63 - 1, a finite ``float`` of at most
        3.4028234663852886e38, or a ``list`` or a mapping of these, nested up to
        14 levels. Other types, such as ``Color``, ``bytes``, sets and tuples,
        are refused with ``ValueError``. What destroyed data on ``awtrix-linux``
        is refused as well: a NUL in a text or a key, a whole number beyond 64
        bits and a float beyond 32 bits. The clock keeps about 6 significant
        digits of a ``float``; this is not checked here. A body above the limit
        of the platform (8192 bytes for ``esp32`` and ``esp32s3``, 2 MiB for
        every platform but ``linux``) raises ``PayloadTooLargeError`` before it
        is sent; ``awtrix-linux`` is sent a body above 2 MiB, and it answers 413
        for one above 8 MiB. The 7 MiB that it kept are no limit of a clock.

        **Saving restarts the script**, also for a change of nothing, which is
        why an empty mapping is refused: ``init`` and ``setup`` run again and
        read the new values, and what the script held in memory is dropped. What
        it had shared is dropped too, and shared again if the script does it at
        its start. **The call returning does not mean that the script works
        again.** The restarted script can fail, and the clock answers 200 with
        its ``error`` and has saved the values: check the result with
        ``raise_for_error()``, which raises ``ScriptError``. The values are kept
        when the clock restarts. All of this was seen on ``awtrix-linux``.

        ``name`` is checked as for ``data``. ``ValueError`` is raised, before
        anything is sent, for a ``name`` that is refused and for ``changes`` that
        are refused: no mapping, empty, a key that is no ``str``, empty, with a
        NUL or not UTF-8, or a value that is refused. The messages name the key
        and never the value. The body is built before the request, so a later
        change of ``changes`` is not seen.

        A script that does not exist raises ``NotFoundError`` (404). A clock
        whose scripting is switched off answered 503 (``UnavailableError``,
        seen). 403 for the setup mode (``ForbiddenError``), 409
        (``ConflictError``, ``scriptsOnHost``) and 507
        (``InsufficientStorageError``, nothing changed) are upstream
        documentation and were not seen. With a login set, the clock answers 401
        (``AuthenticationError``, seen). A busy clock is retried with the same
        bytes. No capability is needed.

        A request that times out is never sent again, and it may have been
        applied all the same. The same call can be repeated: it sets the same
        values and restarts the script once more.

        The values can be secrets. They are not logged by this library and are
        not in its messages. The name is part of the path, which the ``httpx``
        logger writes at the level INFO, and the message of an error of the
        transport holds it.
        """
        return await self._client._send(update_script_data(name, changes))

    async def shared(self) -> list[SharedValue]:
        """Read the values that the scripts share with each other.

        The result lists a ``SharedValue`` for each key of each script that
        shares it, grouped by ``owner`` and sorted by ``key``, in the order of
        the bytes of the text (seen on ``awtrix-linux``: an owner with a capital
        letter came before every owner in small letters). It is empty if
        nothing is shared. Only the owner can change a value, and this call only
        reads. The types ``int``, ``real``, ``bool`` and ``string`` were all
        seen. A ``real`` that is not finite, or beyond what fits in 32 bits, has
        the value ``None``, and a ``real`` with no fraction can come as a whole
        number, so the ``type`` says what the script shared. ``age_ms`` grew with
        the time and was a whole number.

        **Nothing that is shared survives a restart of the clock** (seen),
        unlike the data of a script. A value is also dropped when its script is
        removed, saved again or restarted, by a change of its settings or of its
        data as well, and the script shares it again if it does so at its start.

        A clock without scripting answers 503 (``UnavailableError``, ``no
        scripting``), as ``awtrix-linux`` did while scripting was switched off.
        With a login set, the clock answers 401 (``AuthenticationError``, seen).
        A busy clock is retried. The route takes no query and no body. No
        capability is needed.

        The values can be secrets. This library never logs them and never puts
        them in a message.
        """
        return await self._client._send(get_shared_values())

    async def remove(self, name: str, *, sounds: bool = True) -> None:
        """Remove the script ``name``, and by default its sounds as well.

        **The sounds are removed by default.** ``apps.delete(name)`` alone erases
        the source and the stored data of a script and keeps its sounds, which a
        script that is installed again under the name uses (upstream
        documentation, seen on ``awtrix-linux``). This call sends two requests,
        in this order: ``DELETE /api/v1/apps/{name}``, then, if ``sounds`` is
        true, ``DELETE /api/v1/apps/script/{name}/sounds``. With ``sounds=False``
        only the first is sent and the call is ``apps.delete``.

        Both requests can be repeated: the clock answered 200 for a script that
        was not there, for a built-in name such as ``Date`` (which stays) and for
        a script without sounds. Nothing is looked at before, no 404 is caught
        and nothing is rolled back. If the first request fails, the second is not
        sent. If the second fails, its error is raised as it is, the script is
        already gone and its sounds are left; repeating the whole call is safe.
        A folder that could not be written was answered with 200 and the sounds
        stayed (seen), so ``sounds.list`` shows whether they are gone.

        ``sounds`` must be a ``bool``. ``ValueError`` is raised, and nothing is
        sent, for a ``sounds`` that is not, and for a ``name`` that is no text or
        that ``AppName`` refuses; the messages never hold the name, except one of
        the four reserved words.

        The call is two requests, so it can be half done: the app is gone and the
        sounds are left if the second request fails for any reason.
        """
        if not isinstance(sounds, bool):
            raise ValueError(  # noqa: TRY004
                f"sounds must be a bool, not {type(sounds).__name__}"
            )
        delete = delete_app(name)
        delete_sounds = delete_script_sounds(name) if sounds else None
        await self._client._send(delete)
        if delete_sounds is not None:
            await self._client._send(delete_sounds)
