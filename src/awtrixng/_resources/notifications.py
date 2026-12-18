"""The ``notifications`` methods of the clients."""

from typing import TYPE_CHECKING

from awtrixng._requests.notifications import dismiss_notification, send_notification
from awtrixng.models.notification import Notification

if TYPE_CHECKING:
    # The clients import this module.
    from awtrixng.aio import AsyncAwtrixClient
    from awtrixng.client import AwtrixClient


class NotificationsResource:
    """The notifications of the clock. Use it as ``client.notifications``."""

    def __init__(self, client: "AwtrixClient") -> None:
        self._client = client

    def send(self, notification: Notification) -> None:
        """Queue a notification, which the clock shows when it is its turn.

        Without ``hold`` the clock shows it for its time and then lets it go.
        With ``hold`` it stays until it is dismissed, see ``dismiss``; that was
        seen on awtrix-linux, and not on a clock.

        ``ValueError`` is raised, and nothing is sent, if the argument is not a
        ``Notification``, if it holds nothing to show or play, and for a
        combination of fields that the clock mishandles. Something to show or
        play is a value in ``text``, ``icon``, ``icons``, ``bar_chart``,
        ``line_chart``, ``progress``, ``draw``, ``background_color``,
        ``effect``, ``overlay``, ``layout`` or ``sound``. An empty text, list or
        sound does not count, and a negative ``progress``, which draws nothing,
        does not either. Any other number does, also 0. The notification is
        checked again here, so a change in place or a failed assignment is
        found.

        A full queue is answered with ``InsufficientStorageError``. By the
        upstream documentation, and seen on awtrix-linux but not on a clock,
        the queue holds 32 notifications, the one that is shown included. With
        ``stack`` set to false the notification is not refused then: it takes the
        place of the one that is shown, as seen on awtrix-linux. A sound that the
        clock has no file for plays nothing, and the clock does not report it.

        A notification with a ``layout`` is sent to a clock of the platform
        ``tc002`` or ``linux`` and to one whose platform is not known. For
        ``esp32`` and ``esp32s3``, ``UnsupportedFeatureError`` is raised after
        the platform has been read, and nothing is sent.

        A ``duration_ms`` above 2147483647 is sent to a clock of the platform
        ``linux`` and to one whose platform is not known. For ``esp32``,
        ``esp32s3`` and ``tc002``, ``UnsupportedFeatureError`` is raised after
        the platform has been read, and nothing is sent. By the source of the
        upstream firmware, and not tried on a clock, these builds keep the
        duration in 32 bits: it is cut to 32 bits, so it can turn negative (the
        notification falls back to its default duration) or small (it ends
        early). A ``linux`` clock on a 32-bit host is not protected. A duration
        up to 2147483647 does not by itself make the client read the platform.
        With a ``layout`` as well, the rule of layouts is checked first.
        """
        self._client._send(send_notification(notification))

    def dismiss(self, name: str | None = None) -> None:
        """Dismiss the notification that is shown, or the one with a name.

        Without a name, the notification that is shown is dismissed. This
        answers with success if none is shown. With a name, the notification
        of that name is dismissed, whether it is shown or waits, and
        ``NotFoundError`` is raised if the clock has none of that name. If two
        have the name, awtrix-linux dismissed one of them for each request.

        ``ValueError`` is raised, and nothing is sent, for a name that is not
        text, is empty, is ``active``, holds a slash or a line break, or is
        ``.`` or ``..``. ``active`` is the name of the notification that is
        shown, so leave the name out to dismiss it.
        """
        self._client._send(dismiss_notification(name))


class AsyncNotificationsResource:
    """The notifications of the clock. Use it as ``client.notifications``."""

    def __init__(self, client: "AsyncAwtrixClient") -> None:
        self._client = client

    async def send(self, notification: Notification) -> None:
        """Queue a notification, which the clock shows when it is its turn.

        Without ``hold`` the clock shows it for its time and then lets it go.
        With ``hold`` it stays until it is dismissed, see ``dismiss``; that was
        seen on awtrix-linux, and not on a clock.

        ``ValueError`` is raised, and nothing is sent, if the argument is not a
        ``Notification``, if it holds nothing to show or play, and for a
        combination of fields that the clock mishandles. Something to show or
        play is a value in ``text``, ``icon``, ``icons``, ``bar_chart``,
        ``line_chart``, ``progress``, ``draw``, ``background_color``,
        ``effect``, ``overlay``, ``layout`` or ``sound``. An empty text, list or
        sound does not count, and a negative ``progress``, which draws nothing,
        does not either. Any other number does, also 0. The notification is
        checked again here, so a change in place or a failed assignment is
        found.

        A full queue is answered with ``InsufficientStorageError``. By the
        upstream documentation, and seen on awtrix-linux but not on a clock,
        the queue holds 32 notifications, the one that is shown included. With
        ``stack`` set to false the notification is not refused then: it takes the
        place of the one that is shown, as seen on awtrix-linux. A sound that the
        clock has no file for plays nothing, and the clock does not report it.

        A notification with a ``layout`` is sent to a clock of the platform
        ``tc002`` or ``linux`` and to one whose platform is not known. For
        ``esp32`` and ``esp32s3``, ``UnsupportedFeatureError`` is raised after
        the platform has been read, and nothing is sent.

        A ``duration_ms`` above 2147483647 is sent to a clock of the platform
        ``linux`` and to one whose platform is not known. For ``esp32``,
        ``esp32s3`` and ``tc002``, ``UnsupportedFeatureError`` is raised after
        the platform has been read, and nothing is sent. By the source of the
        upstream firmware, and not tried on a clock, these builds keep the
        duration in 32 bits: it is cut to 32 bits, so it can turn negative (the
        notification falls back to its default duration) or small (it ends
        early). A ``linux`` clock on a 32-bit host is not protected. A duration
        up to 2147483647 does not by itself make the client read the platform.
        With a ``layout`` as well, the rule of layouts is checked first.
        """
        await self._client._send(send_notification(notification))

    async def dismiss(self, name: str | None = None) -> None:
        """Dismiss the notification that is shown, or the one with a name.

        Without a name, the notification that is shown is dismissed. This
        answers with success if none is shown. With a name, the notification
        of that name is dismissed, whether it is shown or waits, and
        ``NotFoundError`` is raised if the clock has none of that name. If two
        have the name, awtrix-linux dismissed one of them for each request.

        ``ValueError`` is raised, and nothing is sent, for a name that is not
        text, is empty, is ``active``, holds a slash or a line break, or is
        ``.`` or ``..``. ``active`` is the name of the notification that is
        shown, so leave the name out to dismiss it.
        """
        await self._client._send(dismiss_notification(name))
