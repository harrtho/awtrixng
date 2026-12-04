"""Requests about the notifications of the clock."""

from typing import Final

from awtrixng._requests.base import Operation, parse_ok
from awtrixng.models.base import _wire_dump
from awtrixng.models.notification import (
    Notification,
    _check_notification_content,
)
from awtrixng.models.payload import _check_payload
from awtrixng.models.sound import _holds_station

_PATH: Final = "/api/v1/notifications"


def send_notification(notification: Notification) -> Operation[None]:
    """Queue a notification, which the clock shows when it is its turn.

    ``ValueError`` is raised for anything but a ``Notification``, for one that
    holds nothing to show or play, and for a combination of fields that the
    clock mishandles. The notification is checked again here, as it can have
    been changed in place or by an assignment that failed.
    """
    # Every builder raises ValueError for a refused argument.
    if not isinstance(notification, Notification):
        raise ValueError(  # noqa: TRY004
            f"a notification must be a Notification, not {type(notification).__name__}"
        )
    _check_payload(notification)
    if _holds_station(notification.sound):
        raise ValueError(
            "a station cannot be the sound of a notification: "
            "awtrix-linux refused it with 422"
        )
    _check_notification_content(notification)
    return Operation(
        method="POST",
        path=_PATH,
        json_body=_wire_dump(notification),
        parse=parse_ok,
    )
