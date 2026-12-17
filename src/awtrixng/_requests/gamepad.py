"""Requests about the gamepads of the clock."""

import json
from collections.abc import Mapping
from typing import Final

from awtrixng._requests.base import (
    Operation,
    Requirement,
    model_parser,
    parse_ok,
    quote_segment,
)
from awtrixng.models.base import UNSET
from awtrixng.models.gamepad import GamepadRemoteSession, GamepadState

_PATH: Final = "/api/v1/gamepad"
# The route exists only where the capability flag gamepad is true, and no
# platform is named, as the flag tells whether the clock has it.
_STATE: Final = Requirement("the gamepad state", flags=frozenset({"gamepad"}))
_PAIR_PATH: Final = "/api/v1/gamepad/pair"
# Pairing and forgetting need Bluetooth, which the clock reports with the flag ble,
# beside the flag gamepad. Without ble the router answers 404.
_BLUETOOTH: Final = frozenset({"gamepad", "ble"})
_PAIR: Final = Requirement("pairing a gamepad", flags=_BLUETOOTH)
_FORGET: Final = Requirement("forgetting a gamepad", flags=_BLUETOOTH)
# The clock has two slots for controllers.
_SLOTS: Final = (1, 2)
_REMOTE_PATH: Final = "/api/v1/gamepad/remote"
# A phone needs neither Bluetooth nor a platform: the flag gamepadRemote is the
# only requirement, and it is not tied to the flag gamepad by the library.
_REMOTE: Final = Requirement("the virtual gamepad", flags=frozenset({"gamepadRemote"}))
# The clock takes a name of at most 32 characters, counted as code points, and the
# players 1 and 2.
_NAME_LIMIT: Final = 32
_PLAYERS: Final = (1, 2)
# A session is a number of at most 32 bits, which starts at 1.
_SESSION_LIMIT: Final = 2**32 - 1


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


def forget_gamepad(slot: int) -> Operation[None]:
    """Forget the controller in a slot, 1 or 2.

    The request is a ``DELETE`` without a body. By the upstream description it
    answers with success also for a slot that holds no controller, so nothing is
    checked beforehand. ``ValueError`` is raised for a ``slot`` that is no ``int``
    (a ``bool`` is none), or that is not 1 or 2; the message names the argument
    and the type and never shows the value. The clock must report the capability
    flags ``gamepad`` and ``ble``, and no platform is named.
    """
    if type(slot) is not int:
        raise ValueError(f"slot must be an int, not {type(slot).__name__}")
    if slot not in _SLOTS:
        raise ValueError("slot must be 1 or 2")
    return Operation(
        method="DELETE",
        path=f"{_PATH}/{quote_segment(str(slot))}",
        parse=parse_ok,
        requires=_FORGET,
    )


def _check_name(name: object) -> str | None:
    """Return the name of a phone, after it has been checked.

    The message names the argument and the rule, and never the name.
    """
    if name is None:
        return None
    if type(name) is not str:
        raise ValueError(f"name must be a str or None, not {type(name).__name__}")
    if len(name) > _NAME_LIMIT:
        raise ValueError(f"name must be at most {_NAME_LIMIT} characters")
    try:
        name.encode()
    except UnicodeEncodeError:
        # The error holds the name, so it is not the cause of the new one.
        error = ValueError("name must not hold a lone surrogate")
    else:
        return name
    raise error


def start_remote_gamepad(
    name: str | None = None, player: int | None = None
) -> Operation[GamepadRemoteSession]:
    """Open a session for a phone that plays through the clock.

    The request is a ``POST``. It has no body without arguments, and a JSON
    object with the given keys, in the order ``name`` and ``player``, with them.
    The answer is read as a ``GamepadRemoteSession``, whose token is a secret
    and never part of an error, of ``repr`` or of a log record. The clock must
    report the capability flag ``gamepadRemote``, and no platform is named.

    ``name`` is ``None`` or a ``str`` of at most 32 characters, counted as code
    points, without a lone surrogate; an empty one is sent, and by the upstream
    description the clock calls the phone ``Phone`` then. ``player`` is ``None``
    or the ``int`` 1 or 2, and no ``bool``; without it the clock picks a free
    player, and a phone that asks for a player that another phone plays takes it
    over. ``ValueError`` is raised for any other value, before anything is sent;
    the message names the argument and the type or the rule and never the value.
    """
    checked = _check_name(name)
    if player is not None:
        if type(player) is not int:
            raise ValueError(
                f"player must be an int or None, not {type(player).__name__}"
            )
        if player not in _PLAYERS:
            raise ValueError("player must be 1 or 2")
    body: dict[str, object] = {}
    if checked is not None:
        body["name"] = checked
    if player is not None:
        body["player"] = player
    return Operation(
        method="POST",
        path=_REMOTE_PATH,
        parse=model_parser(GamepadRemoteSession),
        json_body=body or UNSET,
        requires=_REMOTE,
    )


def stop_remote_gamepad(session: int) -> Operation[None]:
    """End the session of a phone.

    The request is a ``DELETE`` without a body. The answer must be
    ``{"ok": true}``, and nothing is returned. ``ValueError`` is raised for a
    ``session`` that is no ``int`` (a ``bool`` is none) or that is not between 1
    and 4294967295; the message names the argument and the type or the rule and
    never the value. A session that is unknown or has ended is answered with 404
    (``NotFoundError``): a session ends by itself about a second after the last
    datagram. The clock must report the capability flag ``gamepadRemote``, and no
    platform is named.
    """
    if type(session) is not int:
        raise ValueError(f"session must be an int, not {type(session).__name__}")
    if not 1 <= session <= _SESSION_LIMIT:
        raise ValueError(f"session must be between 1 and {_SESSION_LIMIT}")
    return Operation(
        method="DELETE",
        path=f"{_REMOTE_PATH}/{quote_segment(str(session))}",
        parse=parse_ok,
        requires=_REMOTE,
    )
