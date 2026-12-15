"""Requests about the gamepads of the clock."""

from typing import Final

from awtrixng._requests.base import Operation, Requirement, model_parser
from awtrixng.models.gamepad import GamepadState

_PATH: Final = "/api/v1/gamepad"
# The route exists only where the capability flag gamepad is true, and no
# platform is named, as the flag tells whether the clock has it.
_STATE: Final = Requirement("the gamepad state", flags=frozenset({"gamepad"}))


def get_gamepad() -> Operation[GamepadState]:
    """Read the state of the gamepads of the clock.

    The request is a ``GET`` without a body and without a query. The answer is
    read as a ``GamepadState``, whose errors show no value, as the names and the
    addresses of controllers identify devices of people. The clock must report
    the capability flag ``gamepad``, and no platform is named.
    """
    return Operation(
        method="GET",
        path=_PATH,
        parse=model_parser(GamepadState),
        requires=_STATE,
    )
