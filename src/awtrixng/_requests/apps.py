"""Requests about the apps that are pushed to the clock."""

from typing import Final

from awtrixng._requests.base import Operation, parse_ok, quote_segment
from awtrixng.models.base import _wire_dump
from awtrixng.models.names import _check_app_name
from awtrixng.models.payload import _check_payload
from awtrixng.models.pushed_app import PushedApp, _check_pushed_app_content

_PATH: Final = "/api/v1/apps"


def _checked(name: str) -> str:
    """Return the name of an app, after it has been checked."""
    # Every builder raises ValueError for a refused argument.
    if not isinstance(name, str):
        raise ValueError(  # noqa: TRY004
            f"a name must be a str, not {type(name).__name__}"
        )
    return quote_segment(_check_app_name(name))


def _check_app(app: object) -> PushedApp:
    """Return the app after checking it again, as it can have been changed."""
    if not isinstance(app, PushedApp):
        raise ValueError(  # noqa: TRY004
            f"an app must be a PushedApp, not {type(app).__name__}"
        )
    _check_payload(app)
    _check_pushed_app_content(app)
    return app


def push_app(name: str, app: PushedApp) -> Operation[None]:
    """Push an app under a name, which replaces the app of that name.

    ``ValueError`` is raised for a name that is not text or that ``AppName``
    refuses, for anything but a ``PushedApp``, and for one that holds nothing
    to show. The app is checked again here, as it can have been changed in
    place or by an assignment that failed.
    """
    segment = _checked(name)
    return Operation(
        method="PUT",
        path=f"{_PATH}/pushed/{segment}",
        json_body=_wire_dump(_check_app(app)),
        parse=parse_ok,
    )


def delete_app(name: str) -> Operation[None]:
    """Delete the app of a name, and the apps that a list pushed under it.

    ``ValueError`` is raised for a name that is not text or that ``AppName``
    refuses.
    """
    return Operation(method="DELETE", path=f"{_PATH}/{_checked(name)}", parse=parse_ok)
