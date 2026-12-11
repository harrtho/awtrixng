"""The ``icons`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.icons import (
    delete_icon_origin,
    list_icon_origins,
    rename_icon,
    set_icon_origin,
)
from awtrixng.models.icon_origins import IconOrigin

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


class IconsResource:
    """The icons of the clock and their links to icon hubs.

    Use it as ``client.icons``. A link records the hub, the slug and the
    checksum that an icon was taken from. ``files.upload`` and ``files.delete``
    store and remove the files themselves.
    """

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def rename(self, old: str, new: str) -> None:
        """Rename the icon ``old`` to ``new``. Both are full file names with the
        extension, as ``files.list`` gives them, such as ``mail.gif``.

        Each name is 1 to 32 letters, digits, underscores or hyphens followed by
        ``.gif`` or ``.jpg``, and ``new`` keeps the extension of ``old``
        (upstream documentation, and refused with 400 on ``awtrix-linux``). The
        form is not checked here: the clock decides, and a refused name raises
        ``BadRequestError`` with the field ``from`` or ``to`` in the answer. A
        name that ``files.upload`` took, such as ``a.png`` or one with a space,
        can never be renamed, and a link cannot be saved for it either:
        ``files.list`` can show icons that ``icons.rename`` and ``icons.origins``
        cannot handle.

        A link of the icon to its hub is moved to the new name (seen on
        ``awtrix-linux``). Nothing else that names the icon is changed: an app, a
        notification or a script that uses the old name shows no icon afterwards,
        and this library cannot find them. ``files.delete`` and ``files.upload``
        are the calls that change the file itself.

        A missing icon raises ``NotFoundError`` (404). A name that is taken
        raises ``ConflictError`` (409, code ``nameTaken``, the field ``to``), and
        it is not retried. On ``awtrix-linux`` a name counted as taken also if an
        icon with the same name part and the other extension existed, a changed
        extension was refused with 400 (``BadRequestError``, code
        ``invalidName``, message ``extension must stay``, field ``to``), and a
        change of the case alone was accepted. A rename to the same name answered 200 there
        and is not a special case here, so it is sent. A clock whose storage
        cannot be written answered 500 (``storageError`` for the link,
        ``internalError`` for the file) and left the icon with its name (seen);
        both raise ``ApiError``. A clock in setup mode answers 403
        (``ForbiddenError``, upstream documentation; not seen). With a login set,
        the clock answers 401 (``AuthenticationError``). A clock that is busy is
        retried. A request that times out is never retried, and the icon may have
        been renamed all the same: asking again would then show 404 or 409.

        ``ValueError`` is raised, before anything is sent, for a name that is no
        text or cannot be written as UTF-8; the message never holds the name.
        """
        self._client._send(rename_icon(old, new))

    def origins(self) -> list[IconOrigin]:
        """Read the links of the icons to the icon hubs that they came from.

        Each ``IconOrigin`` holds the full file name of the icon, the hub, the
        slug and the checksum that were stored with it; every field can be
        ``None``. The order is that of the clock. An empty list is a valid answer.
        The upstream documentation says that the list holds at most 64 links and
        leaves out links of icons that no longer exist. The answer must hold the
        key ``icons``, otherwise ``InvalidResponseError`` is raised. A store that
        cannot be read raises ``ApiError`` (500, code ``storageError``; seen on
        ``awtrix-linux`` for a damaged file). A clock in setup mode answers 403
        (``ForbiddenError``, upstream documentation; not seen). This only reads.

        The checksum is the one that was stored, not one that is computed now: a
        file that is uploaded over the icon keeps its link and the old checksum,
        so it can be stale. ``files.delete`` of an icon removes its link, and
        ``icons.rename`` moves it.
        """
        return self._client._send(list_icon_origins())

    def set_origin(self, name: str, hub: str, slug: str, sha256: str) -> None:
        """Save the link of the icon ``name`` to its hub, replacing an earlier one.

        ``name`` is the full file name of the icon, such as ``mail.gif``, ``hub``
        the address of the hub, ``slug`` the name of the icon in the hub and
        ``sha256`` the checksum of the local file. The library never computes the
        checksum: the caller is responsible for it, and for keeping it current,
        as the clock does not change it when a file is uploaded over the icon.
        The same values can be sent again, and a call replaces the whole link
        (seen on ``awtrix-linux``).

        Nothing about the form of the values is checked here. On ``awtrix-linux``
        the clock refused with 400 (``BadRequestError``, code ``invalidOrigin``)
        a name that was not 1 to 32 letters, digits, underscores or hyphens with
        ``.gif`` or ``.jpg``, a hub that was not an ``https://`` address ending in
        ``/icons/`` of at most 240 characters without a user name, a query, a
        fragment, a ``%`` or a dot segment, a slug that was not 1 to 32 of
        ``a-z``, ``0-9``, ``_`` and ``-``, and a checksum that was not 64 lower
        case hexadecimal digits. Every value that it accepted was stored as it was
        sent.

        The encoded body must not be larger than 1024 bytes. A larger one raises
        ``PayloadTooLargeError`` before anything is sent, as the clock refuses it
        with 413. A name of an icon that does not exist raises ``NotFoundError``
        (404, ``icon file not found``). The upstream documentation adds 507
        (``InsufficientStorageError``) for 64 links or 16 KiB, which was not
        probed. ``NotPersistedError`` is raised instead for a 507 whose message
        contains ``not saved yet``; this mapping was not probed for these
        calls. A store that cannot be written raises ``ApiError`` (500, code
        ``storageError``; seen), and the earlier link is kept. A clock in setup
        mode answers 403 (``ForbiddenError``, upstream documentation; not seen).
        With a login set, the clock answers 401 (``AuthenticationError``). A
        clock that is busy is retried.

        ``files.delete`` of the icon removes the link, and ``icons.rename`` moves
        it.

        ``ValueError`` is raised, before anything is sent, for a value that is no
        text or cannot be written as UTF-8; the message never holds the value.
        """
        self._client._send(set_icon_origin(name, hub, slug, sha256))

    def delete_origin(self, name: str) -> None:
        """Remove the link of the icon ``name`` to its hub. The icon stays.

        ``name`` is the full file name of the icon, such as ``mail.gif``. The
        clock answers 200 also if the icon has no link and if the icon does not
        exist (seen on ``awtrix-linux``), so the call can be repeated and
        ``None`` does not say that a link was there. A name that does not fit the
        form of an icon name raises ``BadRequestError`` (400, code
        ``invalidName``). A store that cannot be written raises ``ApiError`` (500,
        code ``storageError``; seen) and the link is kept. A clock in setup mode
        answers 403 (``ForbiddenError``, upstream documentation; not seen). With a
        login set, the clock answers 401 (``AuthenticationError``).

        The name is sent as the query parameter ``name`` of a ``DELETE``, with no
        body. It is encoded, so no character of it changes the path. As part of
        the URL it is written to the ``httpx`` logger at the level INFO, as the
        path of a download is; the debug log of the ``awtrixng`` logger holds
        the method and the path only.

        ``ValueError`` is raised, before anything is sent, for a ``name`` that is
        no text or cannot be written as UTF-8; the message never holds the name.
        """
        self._client._send(delete_icon_origin(name))


class AsyncIconsResource:
    """The icons of the clock and their links to icon hubs.

    Use it as ``client.icons``. A link records the hub, the slug and the
    checksum that an icon was taken from. ``files.upload`` and ``files.delete``
    store and remove the files themselves.
    """

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def rename(self, old: str, new: str) -> None:
        """Rename the icon ``old`` to ``new``. Both are full file names with the
        extension, as ``files.list`` gives them, such as ``mail.gif``.

        Each name is 1 to 32 letters, digits, underscores or hyphens followed by
        ``.gif`` or ``.jpg``, and ``new`` keeps the extension of ``old``
        (upstream documentation, and refused with 400 on ``awtrix-linux``). The
        form is not checked here: the clock decides, and a refused name raises
        ``BadRequestError`` with the field ``from`` or ``to`` in the answer. A
        name that ``files.upload`` took, such as ``a.png`` or one with a space,
        can never be renamed, and a link cannot be saved for it either:
        ``files.list`` can show icons that ``icons.rename`` and ``icons.origins``
        cannot handle.

        A link of the icon to its hub is moved to the new name (seen on
        ``awtrix-linux``). Nothing else that names the icon is changed: an app, a
        notification or a script that uses the old name shows no icon afterwards,
        and this library cannot find them. ``files.delete`` and ``files.upload``
        are the calls that change the file itself.

        A missing icon raises ``NotFoundError`` (404). A name that is taken
        raises ``ConflictError`` (409, code ``nameTaken``, the field ``to``), and
        it is not retried. On ``awtrix-linux`` a name counted as taken also if an
        icon with the same name part and the other extension existed, a changed
        extension was refused with 400 (``BadRequestError``, code
        ``invalidName``, message ``extension must stay``, field ``to``), and a
        change of the case alone was accepted. A rename to the same name answered 200 there
        and is not a special case here, so it is sent. A clock whose storage
        cannot be written answered 500 (``storageError`` for the link,
        ``internalError`` for the file) and left the icon with its name (seen);
        both raise ``ApiError``. A clock in setup mode answers 403
        (``ForbiddenError``, upstream documentation; not seen). With a login set,
        the clock answers 401 (``AuthenticationError``). A clock that is busy is
        retried. A request that times out is never retried, and the icon may have
        been renamed all the same: asking again would then show 404 or 409.

        ``ValueError`` is raised, before anything is sent, for a name that is no
        text or cannot be written as UTF-8; the message never holds the name.
        """
        await self._client._send(rename_icon(old, new))

    async def origins(self) -> list[IconOrigin]:
        """Read the links of the icons to the icon hubs that they came from.

        Each ``IconOrigin`` holds the full file name of the icon, the hub, the
        slug and the checksum that were stored with it; every field can be
        ``None``. The order is that of the clock. An empty list is a valid answer.
        The upstream documentation says that the list holds at most 64 links and
        leaves out links of icons that no longer exist. The answer must hold the
        key ``icons``, otherwise ``InvalidResponseError`` is raised. A store that
        cannot be read raises ``ApiError`` (500, code ``storageError``; seen on
        ``awtrix-linux`` for a damaged file). A clock in setup mode answers 403
        (``ForbiddenError``, upstream documentation; not seen). This only reads.

        The checksum is the one that was stored, not one that is computed now: a
        file that is uploaded over the icon keeps its link and the old checksum,
        so it can be stale. ``files.delete`` of an icon removes its link, and
        ``icons.rename`` moves it.
        """
        return await self._client._send(list_icon_origins())

    async def set_origin(self, name: str, hub: str, slug: str, sha256: str) -> None:
        """Save the link of the icon ``name`` to its hub, replacing an earlier one.

        ``name`` is the full file name of the icon, such as ``mail.gif``, ``hub``
        the address of the hub, ``slug`` the name of the icon in the hub and
        ``sha256`` the checksum of the local file. The library never computes the
        checksum: the caller is responsible for it, and for keeping it current,
        as the clock does not change it when a file is uploaded over the icon.
        The same values can be sent again, and a call replaces the whole link
        (seen on ``awtrix-linux``).

        Nothing about the form of the values is checked here. On ``awtrix-linux``
        the clock refused with 400 (``BadRequestError``, code ``invalidOrigin``)
        a name that was not 1 to 32 letters, digits, underscores or hyphens with
        ``.gif`` or ``.jpg``, a hub that was not an ``https://`` address ending in
        ``/icons/`` of at most 240 characters without a user name, a query, a
        fragment, a ``%`` or a dot segment, a slug that was not 1 to 32 of
        ``a-z``, ``0-9``, ``_`` and ``-``, and a checksum that was not 64 lower
        case hexadecimal digits. Every value that it accepted was stored as it was
        sent.

        The encoded body must not be larger than 1024 bytes. A larger one raises
        ``PayloadTooLargeError`` before anything is sent, as the clock refuses it
        with 413. A name of an icon that does not exist raises ``NotFoundError``
        (404, ``icon file not found``). The upstream documentation adds 507
        (``InsufficientStorageError``) for 64 links or 16 KiB, which was not
        probed. ``NotPersistedError`` is raised instead for a 507 whose message
        contains ``not saved yet``; this mapping was not probed for these
        calls. A store that cannot be written raises ``ApiError`` (500, code
        ``storageError``; seen), and the earlier link is kept. A clock in setup
        mode answers 403 (``ForbiddenError``, upstream documentation; not seen).
        With a login set, the clock answers 401 (``AuthenticationError``). A
        clock that is busy is retried.

        ``files.delete`` of the icon removes the link, and ``icons.rename`` moves
        it.

        ``ValueError`` is raised, before anything is sent, for a value that is no
        text or cannot be written as UTF-8; the message never holds the value.
        """
        await self._client._send(set_icon_origin(name, hub, slug, sha256))

    async def delete_origin(self, name: str) -> None:
        """Remove the link of the icon ``name`` to its hub. The icon stays.

        ``name`` is the full file name of the icon, such as ``mail.gif``. The
        clock answers 200 also if the icon has no link and if the icon does not
        exist (seen on ``awtrix-linux``), so the call can be repeated and
        ``None`` does not say that a link was there. A name that does not fit the
        form of an icon name raises ``BadRequestError`` (400, code
        ``invalidName``). A store that cannot be written raises ``ApiError`` (500,
        code ``storageError``; seen) and the link is kept. A clock in setup mode
        answers 403 (``ForbiddenError``, upstream documentation; not seen). With a
        login set, the clock answers 401 (``AuthenticationError``).

        The name is sent as the query parameter ``name`` of a ``DELETE``, with no
        body. It is encoded, so no character of it changes the path. As part of
        the URL it is written to the ``httpx`` logger at the level INFO, as the
        path of a download is; the debug log of the ``awtrixng`` logger holds
        the method and the path only.

        ``ValueError`` is raised, before anything is sent, for a ``name`` that is
        no text or cannot be written as UTF-8; the message never holds the name.
        """
        await self._client._send(delete_icon_origin(name))
