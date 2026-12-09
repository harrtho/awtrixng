"""Requests about the settings of the clock."""

from typing import Final

from awtrixng._requests.base import (
    Operation,
    model_parser,
    parse_ok,
    require_confirmation,
)
from awtrixng.models.base import _wire_dump
from awtrixng.models.settings import Settings
from awtrixng.models.settings_update import SettingsUpdate

_PATH: Final = "/api/v1/settings"
# The objects of an update, by their key on the wire and their name in Python.
_OBJECTS: Final = {
    "scroll": "scroll",
    "weekdayBar": "weekday_bar",
    "dateWeekdayBar": "date_weekday_bar",
}


def get_settings() -> Operation[Settings]:
    """Read all settings of the clock."""
    return Operation(method="GET", path=_PATH, parse=model_parser(Settings))


def _check_update(update: object) -> SettingsUpdate:
    """Return ``update``, or raise ``ValueError`` if it is no ``SettingsUpdate``."""
    if not isinstance(update, SettingsUpdate):
        raise ValueError(  # noqa: TRY004
            f"update must be a SettingsUpdate, not {type(update).__name__}"
        )
    return update


def update_settings(update: SettingsUpdate) -> Operation[Settings]:
    """Change settings of the clock, and read all settings from the answer.

    The body is built here, so a later change of ``update`` is not seen, and
    the models in it are validated again. ``ValueError`` is raised for an
    ``update`` that is no ``SettingsUpdate``, one that sets nothing, and one
    whose ``scroll`` or weekday bar is an object that sets nothing. The clock
    took such an update as a change of nothing, so it is more likely a mistake.
    The messages name fields and never values.
    """
    body = _wire_dump(_check_update(update))
    if not body:
        raise ValueError("update sets nothing: set at least one field")
    for key, name in _OBJECTS.items():
        if body.get(key) == {}:
            raise ValueError(f"{name} sets nothing: set a member or leave it out")
    return Operation(
        method="PATCH", path=_PATH, json_body=body, parse=model_parser(Settings)
    )


def reset_settings(*, confirm: bool = False) -> Operation[None]:
    """Reset all settings of the clock to their defaults, and restart it.

    ``ConfirmationRequiredError`` is raised unless ``confirm`` is ``True``
    itself. The request has no body and no query. The clock answers before it
    restarts, so the cached capabilities are dropped once the request has been
    sent, whether it succeeds or not.
    """
    require_confirmation(confirm, "Resetting the settings")
    return Operation(
        method="POST",
        path=f"{_PATH}/reset",
        parse=parse_ok,
        drops_capabilities=True,
    )
