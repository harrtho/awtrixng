"""Requests about the notifications of the clock."""

from typing import Final

from awtrixng._requests.base import Operation, parse_ok, quote_segment
from awtrixng._requests.requirements import duration_requirements, layout_requirement
from awtrixng.models.base import _wire_dump
from awtrixng.models.notification import (
    _ACTIVE,
    Notification,
    _check_notification_content,
    _check_notification_name,
)
from awtrixng.models.payload import _check_payload
from awtrixng.models.sound import _holds_station

_PATH: Final = "/api/v1/notifications"


def send_notification(notification: Notification) -> Operation[None]:
    """Queue a notification, which the clock shows when it is its turn.

    ``ValueError`` is raised for anything but a ``Notification``, for one that
    holds nothing to show or play, and for a combination of fields that the
    clock mishandles. The notification is checked again here, as it can have
    been changed in place or by an assignment that failed. A notification with
    a layout needs a clock of the platform tc002 or linux, see ``LAYOUTS``. A
    notification with a ``duration_ms`` above 2147483647 ms needs one of the
    platform linux, see ``LONG_DURATIONS``. Both rules are checked, the one of
    layouts first.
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
    body = _wire_dump(notification)
    return Operation(
        method="POST",
        path=_PATH,
        json_body=body,
        parse=parse_ok,
        requires=layout_requirement(notification),
        also_requires=duration_requirements(body),
    )


def dismiss_notification(name: str | None = None) -> Operation[None]:
    """Dismiss the notification that is shown, or the one with a name.

    ``ValueError`` is raised for a name that is not text or that cannot be
    dismissed by name, see ``Notification``.
    """
    if name is None:
        return Operation(method="DELETE", path=f"{_PATH}/{_ACTIVE}", parse=parse_ok)
    if not isinstance(name, str):
        raise ValueError(  # noqa: TRY004
            f"a name must be a str, not {type(name).__name__}"
        )
    _check_notification_name(name)
    return Operation(
        method="DELETE", path=f"{_PATH}/{quote_segment(name)}", parse=parse_ok
    )
