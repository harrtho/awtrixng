"""Requests about the display of the clock."""

from typing import Final

from awtrixng._requests.base import Operation, model_parser, parse_ok
from awtrixng.models.base import RequestModel, _wire_dump
from awtrixng.models.display import DisplayState

_PATH: Final = "/api/v1/display"


class _DisplayUpdate(RequestModel):
    power: bool | None = None


def get_display() -> Operation[DisplayState]:
    """Read the state of the display."""
    return Operation(method="GET", path=_PATH, parse=model_parser(DisplayState))


def update_power(power: bool) -> Operation[None]:
    """Switch the display on or off."""
    update = _DisplayUpdate.model_validate({"power": power})
    return Operation(
        method="PATCH", path=_PATH, json_body=_wire_dump(update), parse=parse_ok
    )
