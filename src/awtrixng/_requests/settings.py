"""Requests about the settings of the clock."""

from awtrixng._requests.base import Operation, model_parser
from awtrixng.models.settings import Settings


def get_settings() -> Operation[Settings]:
    """Read all settings of the clock."""
    return Operation(
        method="GET", path="/api/v1/settings", parse=model_parser(Settings)
    )
