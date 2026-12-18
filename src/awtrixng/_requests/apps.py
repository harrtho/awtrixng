"""Requests about the apps that are pushed to the clock."""

from collections.abc import Mapping, Sequence
from typing import Final

from awtrixng._requests.base import (
    Operation,
    list_parser,
    model_parser,
    parse_ok,
    quote_segment,
)
from awtrixng._requests.requirements import duration_requirements, layout_requirement
from awtrixng.models.apps import AppInfo, BuiltinAppConfig, ConfigWriteResult
from awtrixng.models.base import _wire_dump
from awtrixng.models.colors import MAX_PACKED_COLOR, Color, Hsv, _color_to_wire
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
    place or by an assignment that failed. An app with a layout needs a clock
    of the platform tc002 or linux, see ``LAYOUTS``. An app with a
    ``duration_ms`` or a ``lifetime_ms`` above 2147483647 ms needs one of the
    platform linux, see ``LONG_DURATIONS``. Both rules are checked, the one of
    layouts first.
    """
    segment = _checked(name)
    body = _wire_dump(_check_app(app))
    return Operation(
        method="PUT",
        path=f"{_PATH}/pushed/{segment}",
        json_body=body,
        parse=parse_ok,
        requires=layout_requirement(app),
        also_requires=duration_requirements(body),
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


def _check_names(argument: str, names: object) -> list[str]:
    """Return a list of app names, after it has been checked.

    Only a list or a tuple is taken: a text would be read as a sequence of
    letters, and a set or a generator has no order that could be relied on.
    Errors name the argument and the index of an element, and never the element.
    """
    if not isinstance(names, list | tuple):
        raise ValueError(  # noqa: TRY004
            f"{argument} must be a list or a tuple of names, not {type(names).__name__}"
        )
    checked = []
    for index, name in enumerate(names):
        if not isinstance(name, str):
            raise ValueError(  # noqa: TRY004
                f"{argument}[{index}] must be a str, not {type(name).__name__}"
            )
        try:
            checked.append(_check_app_name(name))
        except ValueError:
            # The reason is not given, as it can hold the name.
            raise ValueError(
                f"{argument}[{index}] must be an app name of 1 to 32 letters, "
                "digits, - or _, and not active, next, previous or order"
            ) from None
    return checked


def set_app_order(
    disabled: Sequence[str], order: Sequence[str] | None = None
) -> Operation[None]:
    """Set the apps that are switched off, and the order of the apps.

    ``disabled`` is the complete list of the apps that are switched off: the
    clock switches on every app that it does not name. ``order`` is the list of
    the apps that come first, in that order. Without it, the key is left out and
    the clock keeps the order that it has, while an empty list clears it.

    ``ValueError`` is raised for a ``disabled`` or an ``order`` that is not a
    list or a tuple (a text, a set and a generator are refused, ``None`` is
    refused for ``disabled``), for an element that is not text, and for an
    element that ``AppName`` refuses. Names are not made unique, as the clock
    gives each name of ``order`` a slot of its own. ``disabled`` is checked
    first, and then ``order``.
    """
    body: dict[str, object] = {"disabled": _check_names("disabled", disabled)}
    if order is not None:
        body["order"] = _check_names("order", order)
    return Operation(
        method="PUT", path=f"{_PATH}/order", json_body=body, parse=parse_ok
    )


def get_builtin_config(name: str) -> Operation[BuiltinAppConfig]:
    """Read the settings of a built-in app, by its name.

    ``ValueError`` is raised for a name that is not text or that ``AppName``
    refuses. Nothing else is checked here: which built-in apps there are, is
    for the clock to say.
    """
    return Operation(
        method="GET",
        path=f"{_PATH}/builtin/{_checked(name)}/config",
        parse=model_parser(BuiltinAppConfig),
    )


_BOTH: Final = "is both a value and the start of the path of other settings"


def _dotted(path: tuple[str, ...]) -> str:
    return ".".join(path)


def _check_leaf(value: object, path: tuple[str, ...]) -> object:
    """Return the value of one setting as it is sent, or raise ``ValueError``.

    The message names the setting and never shows the value.
    """
    where = _dotted(path)
    if value is None or isinstance(value, bool | str):
        return value
    if isinstance(value, int):
        if not 0 <= value <= MAX_PACKED_COLOR:
            raise ValueError(
                f"{where}: a number must be from 0 to {MAX_PACKED_COLOR}: the clock "
                "changed such numbers silently for color settings, and the limit "
                "holds for every setting as its type is not known here"
            )
        return value
    if isinstance(value, Color | Hsv):
        return _color_to_wire(value)
    if isinstance(value, list | tuple):
        if all(isinstance(item, str) for item in value):
            return list(value)
        if len(value) in (3, 4) and not any(isinstance(i, list | dict) for i in value):
            raise ValueError(
                f"{where}: not a list of day names, and a color needs Color or Hsv"
            )
        raise ValueError(f"{where}: a list must hold only str, such as day names")
    if isinstance(value, float):
        raise ValueError(  # noqa: TRY004
            f"{where}: a float is not accepted by any setting"
        )
    raise ValueError(f"{where}: a {type(value).__name__} cannot be sent")


def _merge_changes(
    target: dict[str, object],
    changes: Mapping[str, object],
    prefix: tuple[str, ...],
) -> None:
    """Put each of the changes at its path in ``target``, see ``_expand_changes``."""
    if not changes:
        raise ValueError(
            f"{_dotted(prefix)}: a nested mapping must hold at least one setting"
            if prefix
            else "changes must hold at least one setting"
        )
    for key, value in changes.items():
        if not isinstance(key, str) or not key:
            raise ValueError(
                f"{_dotted(prefix) or 'changes'}: a key must be a non-empty str"
            )
        path = (*prefix, *key.split("."))
        if "" in path[len(prefix) :]:
            raise ValueError(f"{_dotted(path)}: a key must not have an empty part")
        node = target
        for index in range(len(prefix), len(path) - 1):
            part = path[index]
            child = node.setdefault(part, {})
            if not isinstance(child, dict):
                raise ValueError(  # noqa: TRY004
                    f"{_dotted(path[: index + 1])}: {_BOTH}"
                )
            node = child
        last = path[-1]
        if isinstance(value, Mapping):
            child = node.setdefault(last, {})
            if not isinstance(child, dict):
                raise ValueError(f"{_dotted(path)}: {_BOTH}")  # noqa: TRY004
            _merge_changes(child, value, path)
        elif last in node:
            raise ValueError(
                f"{_dotted(path)}: "
                + (_BOTH if isinstance(node[last], dict) else "given twice")
            )
        else:
            node[last] = _check_leaf(value, path)


def _expand_changes(changes: Mapping[str, object]) -> dict[str, object]:
    """Return the body of a change of settings, nested as the clock reads it.

    A dotted key such as ``"weekdayBar.show"`` becomes the nested objects that
    the clock reads, as it took no dotted key at the top. The same is done in
    nested mappings, and mappings that reach the same object are merged.
    ``ValueError`` is raised for anything but a mapping, for an empty one at any
    level, for a key that is not a non-empty ``str`` or has an empty part, for
    a path that is given twice or both as a value and as a prefix, and for a
    value that is not ``None``, a ``bool``, a ``str``, a ``Color``, an ``Hsv``,
    a list or tuple of ``str`` or a mapping, or a whole number from 0 to
    16777215. The clock changed a number beyond that range silently for a color
    setting, and the type of a setting is not known here, so the range holds
    for every setting. A number that needs a wider range cannot be sent.
    The messages name the key path and never the value. The input is not
    changed. Keys are not checked against the settings of any app.
    """
    if not isinstance(changes, Mapping):
        raise ValueError(  # noqa: TRY004
            f"changes must be a mapping, not {type(changes).__name__}"
        )
    body: dict[str, object] = {}
    try:
        _merge_changes(body, changes, ())
    except RecursionError:
        raise ValueError("changes are nested too deeply or hold themselves") from None
    return body


def update_builtin_config(
    name: str, changes: Mapping[str, object]
) -> Operation[ConfigWriteResult]:
    """Change settings of a built-in app, by its name and a mapping of changes.

    ``ValueError`` is raised for a name that is not text or that ``AppName``
    refuses, and then for changes that ``_expand_changes`` refuses. The name is
    checked first. The body is built here, so a later change of ``changes`` is
    not seen.
    """
    segment = _checked(name)
    return Operation(
        method="PATCH",
        path=f"{_PATH}/builtin/{segment}/config",
        json_body=_expand_changes(changes),
        parse=model_parser(ConfigWriteResult),
    )


def push_apps(name: str, apps: Sequence[PushedApp]) -> Operation[None]:
    """Push a list of apps, which the clock names ``name0``, ``name1`` and so on.

    ``ValueError`` is raised for a name that is not text or that ``AppName``
    refuses, for a name so long that the longest name that the clock makes of
    it has more than 32 characters, for anything but a non-empty sequence of
    ``PushedApp``, and for an app that holds nothing to show. Each app is
    checked again here. Errors name the index of an app and not its content.
    The platform rules of ``push_app`` apply to the whole list.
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
        requires=layout_requirement(*apps),
        also_requires=duration_requirements(*bodies),
    )
