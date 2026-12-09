"""Requests about the apps that are pushed to the clock."""

from collections.abc import Sequence
from typing import Final

from awtrixng._requests.base import Operation, list_parser, parse_ok, quote_segment
from awtrixng.models.apps import AppInfo
from awtrixng.models.base import _wire_dump
from awtrixng.models.names import _check_app_name
from awtrixng.models.payload import _check_payload
from awtrixng.models.pushed_app import PushedApp, _check_pushed_app_content

_PATH: Final = "/api/v1/apps"
_MAX_NAME_LENGTH: Final = 32


def list_apps() -> Operation[list[AppInfo]]:
    """Read the list of the apps."""
    return Operation(method="GET", path=_PATH, parse=list_parser(AppInfo))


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


def _check_child_names(name: str, count: int) -> None:
    """Raise ``ValueError`` if a name with the last index is too long.

    The clock names the apps of a list ``name0``, ``name1`` and so on. It took
    names of up to 34 characters there, but it refused to delete an app by a
    name beyond 32 characters.
    """
    if len(name) + len(str(count - 1)) > _MAX_NAME_LENGTH:
        raise ValueError(
            f"the name {name!r} is too long for a list of {count} apps: the clock adds "
            f"the index to it, and an app whose name is longer than "
            f"{_MAX_NAME_LENGTH} characters cannot be deleted by that name"
        )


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


def show_app(name: str, fast: bool = False) -> Operation[None]:
    """Switch the display to the app of a name.

    ``ValueError`` is raised for a name that is not text or that ``AppName``
    refuses, and for a ``fast`` that is not a ``bool``: the clock took a number
    or a text there as no, so the value would be changed without a sign. The
    name goes in the body, which is always an object with both keys.
    """
    if not isinstance(name, str):
        raise ValueError(  # noqa: TRY004
            f"a name must be a str, not {type(name).__name__}"
        )
    checked = _check_app_name(name)
    if not isinstance(fast, bool):
        raise ValueError(  # noqa: TRY004
            f"fast must be a bool, not {type(fast).__name__}"
        )
    return Operation(
        method="PUT",
        path=f"{_PATH}/active",
        json_body={"name": checked, "fast": fast},
        parse=parse_ok,
    )


def next_app() -> Operation[None]:
    """Switch the display to the next app of the rotation."""
    return Operation(method="POST", path=f"{_PATH}/next", parse=parse_ok)


def previous_app() -> Operation[None]:
    """Switch the display to the previous app of the rotation."""
    return Operation(method="POST", path=f"{_PATH}/previous", parse=parse_ok)


def set_app_enabled(name: str, enabled: bool) -> Operation[None]:
    """Switch one app on or off, by its name.

    ``ValueError`` is raised for a name that is not text or that ``AppName``
    refuses, and for an ``enabled`` that is not a ``bool``: the clock answers a
    number, a text or ``null`` with an error, so a value that is not a ``bool``
    is a mistake. The name is checked before ``enabled``. The body is the bare
    ``true`` or ``false``.
    """
    segment = _checked(name)
    if not isinstance(enabled, bool):
        raise ValueError(  # noqa: TRY004
            f"enabled must be a bool, not {type(enabled).__name__}"
        )
    return Operation(
        method="PUT",
        path=f"{_PATH}/{segment}/enabled",
        json_body=enabled,
        parse=parse_ok,
    )


def push_apps(name: str, apps: Sequence[PushedApp]) -> Operation[None]:
    """Push a list of apps, which the clock names ``name0``, ``name1`` and so on.

    ``ValueError`` is raised for a name that is not text or that ``AppName``
    refuses, for a name so long that the longest name that the clock makes of
    it has more than 32 characters, for anything but a non-empty sequence of
    ``PushedApp``, and for an app that holds nothing to show. Each app is
    checked again here. Errors name the index of an app and not its content.
    """
    segment = _checked(name)
    if isinstance(apps, str | bytes | PushedApp) or not isinstance(apps, Sequence):
        raise ValueError(  # noqa: TRY004
            f"apps must be a sequence of PushedApp, not {type(apps).__name__}"
        )
    if not apps:
        raise ValueError("apps must hold at least one PushedApp")
    _check_child_names(name, len(apps))
    bodies = []
    for index, app in enumerate(apps):
        try:
            bodies.append(_wire_dump(_check_app(app)))
        except ValueError as error:
            raise ValueError(f"app {index}: {error}") from None
    return Operation(
        method="PUT",
        path=f"{_PATH}/pushed/{segment}",
        json_body=bodies,
        parse=parse_ok,
    )
