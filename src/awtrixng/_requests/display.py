"""Requests about the display of the clock."""

from typing import Final

from awtrixng._requests.base import Operation, model_parser
from awtrixng.models.display import DisplayState

_PATH: Final = "/api/v1/display"


def get_display() -> Operation[DisplayState]:
    """Read the state of the display."""
    return Operation(method="GET", path=_PATH, parse=model_parser(DisplayState))
