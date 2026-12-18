"""The ``files`` methods of the clients."""

import asyncio
import os
from pathlib import Path
from typing import TYPE_CHECKING, TypeAlias

from awtrixng._reading import read_file
from awtrixng._requests.files import (
    check_asset_folder,
    check_file_name,
    delete_file,
    download_file,
    list_files,
    upload_file,
)
from awtrixng.models.files import FileList

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


# A str is always a path, never the content of a file.
FileSource: TypeAlias = str | os.PathLike[str] | bytes | bytearray | memoryview


def _resolve_source(
    source: FileSource, directory: str, filename: str | None
) -> tuple[Path | bytes | bytearray | memoryview, str, str]:
    """Return what to upload, where and under which name, without reading a file.

    The folder and the name are checked here, so that a file is not read for a
    name that cannot be sent. The messages never hold the path, the folder, the
    name or the data.
    """
    checked_directory = check_asset_folder(directory)
    if filename is not None and not isinstance(filename, str):
        raise ValueError(
            f"filename must be a str or None, not {type(filename).__name__}"
        )
    if isinstance(source, bytes | bytearray | memoryview):
        if filename is None:
            raise ValueError("a filename is needed to upload bytes")
        return source, checked_directory, check_file_name(filename, checked_directory)
    if not isinstance(source, str | os.PathLike):
        raise ValueError(  # noqa: TRY004
            "source must be a path or bytes, not " + type(source).__name__
        )
    try:
        path = Path(source)
    except TypeError:
        # A path-like object of bytes.
        raise ValueError("source must be a path or bytes") from None
    name = path.name if filename is None else filename
    return path, checked_directory, check_file_name(name, checked_directory)


def _read_source(
    source: FileSource, directory: str, filename: str | None
) -> tuple[bytes | bytearray | memoryview, str, str]:
    """Return the data, the folder and the name, after reading a file completely."""
    resolved, checked_directory, name = _resolve_source(source, directory, filename)
    if isinstance(resolved, Path):
        return read_file(resolved), checked_directory, name
    return resolved, checked_directory, name


async def _read_source_async(
    source: FileSource, directory: str, filename: str | None
) -> tuple[bytes | bytearray | memoryview, str, str]:
    """Do what ``_read_source`` does, reading the file in a thread."""
    resolved, checked_directory, name = _resolve_source(source, directory, filename)
    if isinstance(resolved, Path):
        return await asyncio.to_thread(read_file, resolved), checked_directory, name
    return resolved, checked_directory, name


class FilesResource:
    """The files of the clock. Use it as ``client.files``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def list(self, directory: str = "/ICONS") -> FileList:
        """Read the files of the folder ``directory`` and the storage in use.

        Most folders can be listed, with or without the slash at its start;
        ``awtrix-linux`` and the upstream documentation list any folder, but a
        colon or ``..`` in a folder name gave 400 there. A
        folder that does not exist, or that is a file, gives an empty list, not
        an error, and the folders inside the listed one are not reported, only
        files (seen on ``awtrix-linux``). The order of the files is not
        specified: the upstream documentation leaves it open, and the list was
        not sorted on ``awtrix-linux``, so sort the names if an order matters.
        ``used_bytes`` and ``total_bytes`` count the whole storage of the clock,
        not only the folder. A folder that is not one of the four asset folders,
        such as ``/``, lists what is there, which can be files that are no
        assets. The answer must hold a list of files, otherwise
        ``InvalidResponseError`` is raised. This only reads. It needs no feature
        of the clock.

        ``ValueError`` is raised, before anything is sent, for a ``directory``
        that is no text or cannot be written as UTF-8, or that holds a control
        character, a backslash or a ``..`` segment. The message never holds the
        folder. Everything else is left to the clock, which answers 400 with the
        code ``invalidPath`` for a ``..`` inside a name, a colon and other
        characters that a path cannot hold (seen on ``awtrix-linux``), raised as
        ``BadRequestError``. A very long folder is not refused here: with 20000
        characters ``awtrix-linux`` dropped the connection on a raw request
        (not run through this client), while 1000 characters were fine. The
        folder is sent as a query parameter, so no character of it changes the
        path or adds a parameter.
        """
        return self._client._send(list_files(directory))

    def upload(
        self,
        source: FileSource,
        directory: str = "/ICONS",
        filename: str | None = None,
    ) -> None:
        """Upload one file into an asset folder, replacing one of that name.

        ``source`` is a path (``str`` or ``os.PathLike``) or the data itself as
        ``bytes``, ``bytearray`` or ``memoryview``. A ``str`` is always a path,
        never the content. ``directory`` is exactly ``/ICONS``, ``/MELODIES``,
        ``/PALETTES`` or ``/MP3``. Without ``filename``, a path gives its name
        with the ending (``a.gif``); bytes need a ``filename``. One file is sent
        per call. The folder and the name are checked before a file is read.

        ``ValueError`` is raised, before anything is sent, for a folder that is
        not one of the four, for bytes without a ``filename``, for a name that is
        empty, ``.`` or ``..``, holds a slash, a backslash, a quote, a control
        character or two dots in a row, or cannot be written as UTF-8, and for a
        source of another type. The name never holds a slash, so the clock cannot
        read it as a full path or make a folder from it. A name in ``/MP3`` must
        be 1 to 32
        letters, digits, underscores or hyphens followed by ``.mp3`` (seen on
        ``awtrix-linux``); the ending belongs to the name here, unlike for
        ``audio.mp3.upload``. The messages never hold the path, the folder, the
        name or the data. A file that is missing raises ``FileNotFoundError``, a
        directory ``IsADirectoryError``, and other problems of reading the file
        ``OSError``.

        The file is read completely into memory, and the request body is built
        from it in memory, so a file read from a path or ``bytes`` is held twice,
        and ``bytearray`` or ``memoryview`` data three times, while it is sent.
        A file that is uploaded over an icon keeps the link of the icon to its
        hub, with the checksum that was stored, which then can be stale (seen on
        ``awtrix-linux``; see ``icons.origins`` and ``icons.set_origin``). A name
        that is no valid icon name for ``icons.rename`` can be uploaded all the
        same.

        No size limit applies here. The limit of the clock counts the whole
        multipart body: ``awtrix-linux`` took a file of 7 MiB and one of 8 MiB
        less 1 KiB, and a file of 8 MiB and above, also of 16 MiB, gave 413
        (``PayloadTooLargeError``), also for raw bodies of 9 and 16 MiB.
        It answered 507 (``InsufficientStorageError``) for a file of 1 MiB when
        7 MiB were in use, and for every upload into a folder that could not be
        written; the old file was kept (seen). The upstream documentation says
        that a file may take the free storage less 1 MiB.

        The folder decides what is accepted, not the name or the type of the
        part (seen on ``awtrix-linux``): ``/ICONS`` takes GIF and JPEG by their
        first bytes whatever the ending, ``/MELODIES`` RTTTL text, ``/PALETTES``
        lines of six hexadecimal digits, ``/MP3`` an MP3 file. Content that does
        not fit, empty data and a PNG for ``/ICONS`` are answered with 415, raised
        as ``ApiError``, and the old file is kept. The content is not checked
        here. A name that an MP3 file or a melody already has in the other folder
        is answered with 409 (``ConflictError``, code ``nameTaken``) and is not
        retried; on ``awtrix-linux`` this applied to a melody stored as
        ``name.txt``, which is the name that ``audio.melodies.save`` gives, and to
        the MP3 file ``name.mp3``, and not to a melody without ``.txt``. The upload
        returns ``None`` whether the file was new or not. A clock that is busy is
        retried with the same bytes, and ``DeviceBusyError`` is raised if it
        stays so. The upstream documentation adds 403 in setup mode.

        This does not rewrite what ``audio.melodies`` and ``audio.mp3`` check: a
        melody file is listed by ``audio.melodies`` only if it is named
        ``name.txt``, and a name that those calls would refuse can be stored (a
        file of 25 characters before ``.txt`` was stored on ``awtrix-linux`` and
        not listed). Prefer ``audio.melodies`` and
        ``audio.mp3`` for melodies and MP3 files. ``awtrix-linux`` listed a file
        uploaded to ``/MP3`` in ``audio.mp3.list``.

        A request that times out is never retried, and the file may have been
        stored all the same: ``RequestTimeout`` can be raised for an upload that
        succeeded. The longer ``upload_timeout`` of the client applies. With a
        login set, the clock answers 401 (``AuthenticationError``). The upstream
        documentation says that this answer comes after the whole upload was
        sent; ``awtrix-linux`` answered at once, also for a body that was cut
        off, and stored nothing (seen). A clock that answers early may end a big
        upload as a connection error (``ConnectionFailed``); this was not probed.
        """
        data, checked_directory, name = _read_source(source, directory, filename)
        self._client._send(upload_file(data, checked_directory, name))

    def delete(self, path: str) -> None:
        """Delete the file at ``path``, which is ``/FOLDER/name``.

        The folder is exactly ``/ICONS``, ``/MELODIES``, ``/PALETTES`` or
        ``/MP3``, and the name is the name of the file as the list gives it, with
        its ending, such as ``/MP3/ding.mp3``. A name is checked as it is for
        ``upload``, so it holds no slash, backslash, quote or control character
        and is not ``.`` or ``..``; in ``/MP3`` it must match
        ``[A-Za-z0-9_-]{1,32}.mp3``. A path with a further folder, a ``..``, an
        empty name or another folder is refused.

        ``ValueError`` is raised, before anything is sent, for such a path or a
        ``path`` that is no text; the message never holds the path. A file that
        does not exist raises ``NotFoundError`` (404, ``file not found``; seen on
        ``awtrix-linux``, also for the second delete of the same path), so a
        delete is not idempotent. Names are case sensitive there. With a folder
        that could not be written, a delete answered 404 while the file stayed
        listed (seen on ``awtrix-linux``). Deleting an icon also removes its link
        to the icon hub (upstream documentation; seen on ``awtrix-linux`` for a
        normal delete, while an icon whose link could not be removed was not
        deleted, see ``icons.origins``). Deleting a file of ``/MELODIES`` or
        ``/MP3`` removed it from ``audio.melodies.list`` and
        ``audio.mp3.list`` there (seen). Nothing is played.
        """
        self._client._send(delete_file(path))

    def download(self, path: str) -> bytes:
        """Download the stored file at ``path`` and return its content as ``bytes``.

        ``path`` is ``/apploop.json``, ``/radio.json``, or a path that starts with
        ``/ICONS/``, ``/MELODIES/``, ``/PALETTES/``, ``/MP3/`` or ``/SCRIPTS/``,
        in capital letters, followed by a name that may lie in folders of its own,
        with at most 8 segments in all, such as ``/ICONS/a.gif`` or
        ``/SCRIPTS/clock/ding.mp3``. A script itself is a file ending in ``.ax``
        directly in ``/SCRIPTS/``. Every segment is encoded, so a character such
        as ``?``, ``#`` or ``%`` belongs to a name and never ends the path. The
        request has no query and no body, and asks for the content as it is stored
        (``Accept-Encoding: identity``). Nothing about the content is checked: it
        is returned whatever its type, also if it looks like JSON, and an empty
        file gives empty ``bytes``.

        The whole file is read into memory, and no size limit applies here, so
        a large MP3 file or script sound of several MiB is held completely.
        ``awtrix-linux`` answered a file of about 7 MiB within a fraction of a
        second (seen). The file is a copy of what the clock stores. Nothing is
        played.

        ``ValueError`` is raised, before anything is sent, for a ``path`` that is
        no text or cannot be written as UTF-8, that is none of the forms above,
        that has more than 8 segments, an empty segment (a double slash or a slash
        at its end), a ``.`` or ``..`` segment or two dots in a row, or that holds
        a control character or a backslash; the message never holds the path. A
        file that does not exist, and a folder, raise ``NotFoundError`` (404,
        ``file not found``). The folder name without the slash after it, such as
        ``/ICONS``, is refused here; ``awtrix-linux`` answered it, and a folder
        name in another case, with 404 and ``unknown route`` (seen). A clock with
        a login answers 401 (``AuthenticationError``) before it looks for the
        file, so a missing file is 401 without the credentials and 404 with them
        (seen). A clock that is busy is retried. Any other answer that is not
        200, 304 included, raises ``ApiError``.

        The answer of ``awtrix-linux`` carried the file with an ``ETag``, with
        ``Cache-Control: no-cache`` and with a content type that follows the
        ending of the name (seen); the type is not used here. It answered a file
        without compression whichever encodings were accepted (seen); a clock
        that compressed a file anyway would have it decoded by ``httpx`` (not
        seen). A file can
        be empty on a clock: a file of zero bytes that was placed in the storage
        directly was served with an empty body (seen), although every upload of
        empty content was refused with 415. ``/radio.json`` and ``/apploop.json``
        answered 404 until they had been written, by replacing the stations and by
        setting the order of the apps, and then gave a JSON object (seen). The
        upstream documentation says that ``/SCRIPTS/*``, ``/apploop.json`` and
        ``/radio.json`` are available outside of setup mode only; this was not
        probed.

        Some of these files are private. ``/radio.json`` holds the radio stations
        as they are stored, which can include credentials inside a URL (a user
        name and password in the address were part of it on ``awtrix-linux``),
        ``/apploop.json`` holds the order of the apps, and ``/SCRIPTS/`` holds the
        scripts and sounds of the owner. The content is never logged and never
        part of an error message. The path is: it is encoded and written to the
        debug log of the ``awtrixng`` logger and, as part of the URL, to the
        ``httpx`` logger at the level INFO, and it is part of the message of a
        connection error and of an answer that cannot be read, so the names of the
        files of the owner can appear there.
        """
        return self._client._send(download_file(path))


class AsyncFilesResource:
    """The files of the clock. Use it as ``client.files``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def list(self, directory: str = "/ICONS") -> FileList:
        """Read the files of the folder ``directory`` and the storage in use.

        Most folders can be listed, with or without the slash at its start;
        ``awtrix-linux`` and the upstream documentation list any folder, but a
        colon or ``..`` in a folder name gave 400 there. A
        folder that does not exist, or that is a file, gives an empty list, not
        an error, and the folders inside the listed one are not reported, only
        files (seen on ``awtrix-linux``). The order of the files is not
        specified: the upstream documentation leaves it open, and the list was
        not sorted on ``awtrix-linux``, so sort the names if an order matters.
        ``used_bytes`` and ``total_bytes`` count the whole storage of the clock,
        not only the folder. A folder that is not one of the four asset folders,
        such as ``/``, lists what is there, which can be files that are no
        assets. The answer must hold a list of files, otherwise
        ``InvalidResponseError`` is raised. This only reads. It needs no feature
        of the clock.

        ``ValueError`` is raised, before anything is sent, for a ``directory``
        that is no text or cannot be written as UTF-8, or that holds a control
        character, a backslash or a ``..`` segment. The message never holds the
        folder. Everything else is left to the clock, which answers 400 with the
        code ``invalidPath`` for a ``..`` inside a name, a colon and other
        characters that a path cannot hold (seen on ``awtrix-linux``), raised as
        ``BadRequestError``. A very long folder is not refused here: with 20000
        characters ``awtrix-linux`` dropped the connection on a raw request
        (not run through this client), while 1000 characters were fine. The
        folder is sent as a query parameter, so no character of it changes the
        path or adds a parameter.
        """
        return await self._client._send(list_files(directory))

    async def upload(
        self,
        source: FileSource,
        directory: str = "/ICONS",
        filename: str | None = None,
    ) -> None:
        """Upload one file into an asset folder, replacing one of that name.

        ``source`` is a path (``str`` or ``os.PathLike``) or the data itself as
        ``bytes``, ``bytearray`` or ``memoryview``. A ``str`` is always a path,
        never the content. ``directory`` is exactly ``/ICONS``, ``/MELODIES``,
        ``/PALETTES`` or ``/MP3``. Without ``filename``, a path gives its name
        with the ending (``a.gif``); bytes need a ``filename``. One file is sent
        per call. The folder and the name are checked before a file is read.

        ``ValueError`` is raised, before anything is sent, for a folder that is
        not one of the four, for bytes without a ``filename``, for a name that is
        empty, ``.`` or ``..``, holds a slash, a backslash, a quote, a control
        character or two dots in a row, or cannot be written as UTF-8, and for a
        source of another type. The name never holds a slash, so the clock cannot
        read it as a full path or make a folder from it. A name in ``/MP3`` must
        be 1 to 32
        letters, digits, underscores or hyphens followed by ``.mp3`` (seen on
        ``awtrix-linux``); the ending belongs to the name here, unlike for
        ``audio.mp3.upload``. The messages never hold the path, the folder, the
        name or the data. A file that is missing raises ``FileNotFoundError``, a
        directory ``IsADirectoryError``, and other problems of reading the file
        ``OSError``.

        The file is read completely into memory, and the request body is built
        from it in memory, so a file read from a path or ``bytes`` is held twice,
        and ``bytearray`` or ``memoryview`` data three times, while it is sent.
        A file that is uploaded over an icon keeps the link of the icon to its
        hub, with the checksum that was stored, which then can be stale (seen on
        ``awtrix-linux``; see ``icons.origins`` and ``icons.set_origin``). A name
        that is no valid icon name for ``icons.rename`` can be uploaded all the
        same.

        No size limit applies here. The limit of the clock counts the whole
        multipart body: ``awtrix-linux`` took a file of 7 MiB and one of 8 MiB
        less 1 KiB, and a file of 8 MiB and above, also of 16 MiB, gave 413
        (``PayloadTooLargeError``), also for raw bodies of 9 and 16 MiB.
        It answered 507 (``InsufficientStorageError``) for a file of 1 MiB when
        7 MiB were in use, and for every upload into a folder that could not be
        written; the old file was kept (seen). The upstream documentation says
        that a file may take the free storage less 1 MiB.

        The folder decides what is accepted, not the name or the type of the
        part (seen on ``awtrix-linux``): ``/ICONS`` takes GIF and JPEG by their
        first bytes whatever the ending, ``/MELODIES`` RTTTL text, ``/PALETTES``
        lines of six hexadecimal digits, ``/MP3`` an MP3 file. Content that does
        not fit, empty data and a PNG for ``/ICONS`` are answered with 415, raised
        as ``ApiError``, and the old file is kept. The content is not checked
        here. A name that an MP3 file or a melody already has in the other folder
        is answered with 409 (``ConflictError``, code ``nameTaken``) and is not
        retried; on ``awtrix-linux`` this applied to a melody stored as
        ``name.txt``, which is the name that ``audio.melodies.save`` gives, and to
        the MP3 file ``name.mp3``, and not to a melody without ``.txt``. The upload
        returns ``None`` whether the file was new or not. A clock that is busy is
        retried with the same bytes, and ``DeviceBusyError`` is raised if it
        stays so. The upstream documentation adds 403 in setup mode.

        This does not rewrite what ``audio.melodies`` and ``audio.mp3`` check: a
        melody file is listed by ``audio.melodies`` only if it is named
        ``name.txt``, and a name that those calls would refuse can be stored (a
        file of 25 characters before ``.txt`` was stored on ``awtrix-linux`` and
        not listed). Prefer ``audio.melodies`` and
        ``audio.mp3`` for melodies and MP3 files. ``awtrix-linux`` listed a file
        uploaded to ``/MP3`` in ``audio.mp3.list``.

        A request that times out is never retried, and the file may have been
        stored all the same: ``RequestTimeout`` can be raised for an upload that
        succeeded. The longer ``upload_timeout`` of the client applies. With a
        login set, the clock answers 401 (``AuthenticationError``). The upstream
        documentation says that this answer comes after the whole upload was
        sent; ``awtrix-linux`` answered at once, also for a body that was cut
        off, and stored nothing (seen). A clock that answers early may end a big
        upload as a connection error (``ConnectionFailed``); this was not probed.
        """
        data, checked_directory, name = await _read_source_async(
            source, directory, filename
        )
        await self._client._send(upload_file(data, checked_directory, name))

    async def delete(self, path: str) -> None:
        """Delete the file at ``path``, which is ``/FOLDER/name``.

        The folder is exactly ``/ICONS``, ``/MELODIES``, ``/PALETTES`` or
        ``/MP3``, and the name is the name of the file as the list gives it, with
        its ending, such as ``/MP3/ding.mp3``. A name is checked as it is for
        ``upload``, so it holds no slash, backslash, quote or control character
        and is not ``.`` or ``..``; in ``/MP3`` it must match
        ``[A-Za-z0-9_-]{1,32}.mp3``. A path with a further folder, a ``..``, an
        empty name or another folder is refused.

        ``ValueError`` is raised, before anything is sent, for such a path or a
        ``path`` that is no text; the message never holds the path. A file that
        does not exist raises ``NotFoundError`` (404, ``file not found``; seen on
        ``awtrix-linux``, also for the second delete of the same path), so a
        delete is not idempotent. Names are case sensitive there. With a folder
        that could not be written, a delete answered 404 while the file stayed
        listed (seen on ``awtrix-linux``). Deleting an icon also removes its link
        to the icon hub (upstream documentation; seen on ``awtrix-linux`` for a
        normal delete, while an icon whose link could not be removed was not
        deleted, see ``icons.origins``). Deleting a file of ``/MELODIES`` or
        ``/MP3`` removed it from ``audio.melodies.list`` and
        ``audio.mp3.list`` there (seen). Nothing is played.
        """
        await self._client._send(delete_file(path))

    async def download(self, path: str) -> bytes:
        """Download the stored file at ``path`` and return its content as ``bytes``.

        ``path`` is ``/apploop.json``, ``/radio.json``, or a path that starts with
        ``/ICONS/``, ``/MELODIES/``, ``/PALETTES/``, ``/MP3/`` or ``/SCRIPTS/``,
        in capital letters, followed by a name that may lie in folders of its own,
        with at most 8 segments in all, such as ``/ICONS/a.gif`` or
        ``/SCRIPTS/clock/ding.mp3``. A script itself is a file ending in ``.ax``
        directly in ``/SCRIPTS/``. Every segment is encoded, so a character such
        as ``?``, ``#`` or ``%`` belongs to a name and never ends the path. The
        request has no query and no body, and asks for the content as it is stored
        (``Accept-Encoding: identity``). Nothing about the content is checked: it
        is returned whatever its type, also if it looks like JSON, and an empty
        file gives empty ``bytes``.

        The whole file is read into memory, and no size limit applies here, so
        a large MP3 file or script sound of several MiB is held completely.
        ``awtrix-linux`` answered a file of about 7 MiB within a fraction of a
        second (seen). The file is a copy of what the clock stores. Nothing is
        played.

        ``ValueError`` is raised, before anything is sent, for a ``path`` that is
        no text or cannot be written as UTF-8, that is none of the forms above,
        that has more than 8 segments, an empty segment (a double slash or a slash
        at its end), a ``.`` or ``..`` segment or two dots in a row, or that holds
        a control character or a backslash; the message never holds the path. A
        file that does not exist, and a folder, raise ``NotFoundError`` (404,
        ``file not found``). The folder name without the slash after it, such as
        ``/ICONS``, is refused here; ``awtrix-linux`` answered it, and a folder
        name in another case, with 404 and ``unknown route`` (seen). A clock with
        a login answers 401 (``AuthenticationError``) before it looks for the
        file, so a missing file is 401 without the credentials and 404 with them
        (seen). A clock that is busy is retried. Any other answer that is not
        200, 304 included, raises ``ApiError``.

        The answer of ``awtrix-linux`` carried the file with an ``ETag``, with
        ``Cache-Control: no-cache`` and with a content type that follows the
        ending of the name (seen); the type is not used here. It answered a file
        without compression whichever encodings were accepted (seen); a clock
        that compressed a file anyway would have it decoded by ``httpx`` (not
        seen). A file can
        be empty on a clock: a file of zero bytes that was placed in the storage
        directly was served with an empty body (seen), although every upload of
        empty content was refused with 415. ``/radio.json`` and ``/apploop.json``
        answered 404 until they had been written, by replacing the stations and by
        setting the order of the apps, and then gave a JSON object (seen). The
        upstream documentation says that ``/SCRIPTS/*``, ``/apploop.json`` and
        ``/radio.json`` are available outside of setup mode only; this was not
        probed.

        Some of these files are private. ``/radio.json`` holds the radio stations
        as they are stored, which can include credentials inside a URL (a user
        name and password in the address were part of it on ``awtrix-linux``),
        ``/apploop.json`` holds the order of the apps, and ``/SCRIPTS/`` holds the
        scripts and sounds of the owner. The content is never logged and never
        part of an error message. The path is: it is encoded and written to the
        debug log of the ``awtrixng`` logger and, as part of the URL, to the
        ``httpx`` logger at the level INFO, and it is part of the message of a
        connection error and of an answer that cannot be read, so the names of the
        files of the owner can appear there.
        """
        return await self._client._send(download_file(path))
