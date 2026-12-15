"""Requests about the gamepads of the clock."""

import json
from collections.abc import Mapping
from typing import Final

from awtrixng._requests.base import Operation, Requirement, model_parser, parse_ok
from awtrixng.models.gamepad import GamepadState

_PATH: Final = "/api/v1/gamepad"
# The route exists only where the capability flag gamepad is true, and no
# platform is named, as the flag tells whether the clock has it.
_STATE: Final = Requirement("the gamepad state", flags=frozenset({"gamepad"}))
_PAIR_PATH: Final = "/api/v1/gamepad/pair"
# Pairing and forgetting need Bluetooth, which the clock reports with the flag ble,
# beside the flag gamepad. Without ble the router answers 404.
_BLUETOOTH: Final = frozenset({"gamepad", "ble"})
_PAIR: Final = Requirement("pairing a gamepad", flags=_BLUETOOTH)
# The clock has two slots for controllers.
_SLOTS: Final = (1, 2)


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


def _parse_pairing(status: int, headers: Mapping[str, str], content: bytes) -> int:
    """Return the slot of an answer ``{"ok": true, "id": 1}``.

    The slot must be a whole number that is 1 or 2, and no ``bool``.
    """
    parse_ok(status, headers, content)
    slot = json.loads(content).get("id")
    if type(slot) is not int or slot not in _SLOTS:
        raise ValueError("expected the id of a slot, 1 or 2")
    return slot


def pair_gamepad() -> Operation[int]:
    """Start the search for a Bluetooth controller and return its slot.

    The request is a ``POST`` without a body, a query or a header of its own. By
    the upstream description the clock searches for a minute, and a second call
    during that time returns the same slot. The answer is read as the number of
    the slot, 1 or 2, and an answer without it, or with another one, raises
    ``InvalidResponseError`` with a message that shows no value. The clock must
    report the capability flags ``gamepad`` and ``ble``, and no platform is
    named. The answer 409 with the code ``gamepadsFull`` (both slots are taken)
    and 503 with the code ``unavailable`` (Bluetooth is not running) are left to
    the usual errors of the clock.
    """
    return Operation(
        method="POST",
        path=_PAIR_PATH,
        parse=_parse_pairing,
        requires=_PAIR,
    )
