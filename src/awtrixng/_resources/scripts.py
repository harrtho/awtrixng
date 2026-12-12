"""The ``scripts`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.scripts import get_script_source

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


class ScriptsResource:
    """The scripts of the clock: reading the source of an installed script.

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


class AsyncScriptsResource:
    """The scripts of the clock: reading the source of an installed script.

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
