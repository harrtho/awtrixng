"""The ``scripts`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.scripts import get_script_source, install_script, update_script
from awtrixng.models.apps import ScriptResult

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


class ScriptsResource:
    """The scripts of the clock: reading, installing and updating a script.

    Use it as ``client.scripts``. A script is a program in the Berry language
    that the clock keeps as an app.
    """

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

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


class AsyncScriptsResource:
    """The scripts of the clock: reading, installing and updating a script.

    Use it as ``client.scripts``. A script is a program in the Berry language
    that the clock keeps as an app.
    """

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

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
