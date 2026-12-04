"""The ``apps`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.apps import delete_app, push_app
from awtrixng.models.pushed_app import PushedApp

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


class AppsResource:
    """The apps of the clock. Use it as ``client.apps``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def push(self, name: str, app: PushedApp) -> None:
        """Push an app to the clock, which shows it in its rotation.

        An app of the same name is replaced completely: a field that is left
        out goes back to its default, as seen on awtrix-linux, where an icon
        was gone after a push without one. The app keeps its place in a list
        of the order, if it is in one. By the upstream description, and not
        observed here, it lives in the memory of the clock and is gone after a
        restart. The clock keeps no more than 50 pushed apps: a push beyond
        that is answered with ``InsufficientStorageError``, and replacing an
        app still works then. Names that are shown by the clock itself, such as
        ``Time``, were accepted on awtrix-linux, and the pushed app took the
        place of the built-in one until it was deleted.

        ``ValueError`` is raised, and nothing is sent, for a name that is not
        text or that ``AppName`` refuses, for anything but a ``PushedApp``, and
        for one that holds nothing to show, see ``PushedApp``. The app is
        checked again here, so a change in place or a failed assignment is
        found. A body beyond the limit of the clock is refused with
        ``PayloadTooLargeError``.
        """
        self._client._send(push_app(name, app))

    def delete(self, name: str) -> None:
        """Delete the app of a name.

        Nothing is raised if the clock has no app of that name, and nothing is
        raised for the name of a built-in app, which stays: the clock answers
        with success and changes nothing, so a typo is not noticed. An app
        that is in a list of the order stays in it, marked as absent.

        ``ValueError`` is raised, and nothing is sent, for a name that is not
        text or that ``AppName`` refuses.
        """
        self._client._send(delete_app(name))


class AsyncAppsResource:
    """The apps of the clock. Use it as ``client.apps``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def push(self, name: str, app: PushedApp) -> None:
        """Push an app to the clock, which shows it in its rotation.

        An app of the same name is replaced completely: a field that is left
        out goes back to its default, as seen on awtrix-linux, where an icon
        was gone after a push without one. The app keeps its place in a list
        of the order, if it is in one. By the upstream description, and not
        observed here, it lives in the memory of the clock and is gone after a
        restart. The clock keeps no more than 50 pushed apps: a push beyond
        that is answered with ``InsufficientStorageError``, and replacing an
        app still works then. Names that are shown by the clock itself, such as
        ``Time``, were accepted on awtrix-linux, and the pushed app took the
        place of the built-in one until it was deleted.

        ``ValueError`` is raised, and nothing is sent, for a name that is not
        text or that ``AppName`` refuses, for anything but a ``PushedApp``, and
        for one that holds nothing to show, see ``PushedApp``. The app is
        checked again here, so a change in place or a failed assignment is
        found. A body beyond the limit of the clock is refused with
        ``PayloadTooLargeError``.
        """
        await self._client._send(push_app(name, app))

    async def delete(self, name: str) -> None:
        """Delete the app of a name.

        Nothing is raised if the clock has no app of that name, and nothing is
        raised for the name of a built-in app, which stays: the clock answers
        with success and changes nothing, so a typo is not noticed. An app
        that is in a list of the order stays in it, marked as absent.

        ``ValueError`` is raised, and nothing is sent, for a name that is not
        text or that ``AppName`` refuses.
        """
        await self._client._send(delete_app(name))
