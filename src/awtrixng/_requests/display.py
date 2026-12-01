"""Requests about the display of the clock."""

from typing import Annotated, Final

from awtrixng._requests.base import Operation, model_parser, parse_ok
from awtrixng.models.base import _NULLABLE, UNSET, RequestModel, Unset, _wire_dump
from awtrixng.models.display import DisplayState

_PATH: Final = "/api/v1/display"


class _DisplayUpdate(RequestModel):
    power: bool | None = None
    overlay: Annotated[str | None, _NULLABLE] = None


def get_display() -> Operation[DisplayState]:
    """Read the state of the display."""
    return Operation(method="GET", path=_PATH, parse=model_parser(DisplayState))


def update_power(power: bool) -> Operation[None]:
    """Switch the display on or off."""
    update = _DisplayUpdate.model_validate({"power": power})
    return Operation(
        method="PATCH", path=_PATH, json_body=_wire_dump(update), parse=parse_ok
    )


def update_overlay(overlay: str | Unset | None = UNSET) -> Operation[None]:
    """Set or remove the global overlay.

    ``None`` and ``""`` remove it. ``UNSET`` raises ``ValueError``, as there
    would be nothing to send.
    """
    if overlay is UNSET:
        raise ValueError("give an overlay, or None to remove it")
    update = _DisplayUpdate.model_validate({"overlay": overlay})
    return Operation(
        method="PATCH", path=_PATH, json_body=_wire_dump(update), parse=parse_ok
    )
