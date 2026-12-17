"""The controls of a virtual gamepad, and their datagram.

EXPERIMENTAL: the layout of the datagram follows the upstream description, and
may still change.

A phone that plays through the clock sends its controls as UDP datagrams to the
port that ``gamepad.start_remote`` returned. Each datagram is 32 bytes long and
holds the token of the session, a sequence number and the state of the buttons,
the D-pad, two sticks and two triggers. This module describes the controls
(``GamepadControls``) and writes them as a datagram (``encode_controls``); it
does no I/O. Which datagram a clock accepts is the upstream description: the
size must be exactly 32 bytes, byte 0 must be 1, the token must belong to a
session, and the sequence must be higher than the last one of the session (lower
or equal ones are ignored). A first datagram of a session with a high sequence,
and one with 0, was accepted by awtrix-linux; the upstream text names no such
exception.

The token is a secret. It is the only authentication of the datagrams, and by
the upstream description it travels in clear. Nothing here shows it in an error.
"""

import re
import struct
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Final, TypeAlias

from pydantic import SecretStr

# The datagram, in the little-endian order of the upstream description: the
# version (1), the 16 bytes of the token, the sequence, the buttons, the D-pad,
# the four axes of the sticks and the two triggers.
_DATAGRAM: Final = struct.Struct("<B16sIIb4B2B")
_VERSION: Final = 1
_TOKEN_DIGITS: Final = re.compile(r"[0-9a-fA-F]{32}")
_TOKEN_BYTES: Final = 16
_SEQUENCE_LIMIT: Final = 2**32 - 1
_AXIS_LIMIT: Final = 255
_AXIS_CENTRE: Final = 128
_DPAD_RELEASED: Final = -1
_DPAD_LIMIT: Final = 7

assert _DATAGRAM.size == 32


class GamepadButton(IntEnum):
    """A button of the virtual gamepad.

    The value is the number of the bit of the button in the mask of the buttons,
    so that the mask of ``GamepadButton.START`` is ``1 << 11``. By the upstream
    description the bits 2 and 5 name no button. The names are those of the
    upstream description; which button of a phone each one is, was not seen.
    """

    A = 0
    B = 1
    X = 3
    Y = 4
    L1 = 6
    R1 = 7
    L2 = 8
    R2 = 9
    SELECT = 10
    START = 11
    HOME = 12
    L3 = 13
    R3 = 14


_KNOWN_MASK: Final = sum(1 << button for button in GamepadButton)
_BY_NAME: Final = {button.name: button for button in GamepadButton}
# What ``buttons`` takes: buttons or their names, or the mask of known bits.
ButtonsLike: TypeAlias = Iterable[GamepadButton | str] | int


def _check_int(value: object, name: str, low: int, high: int) -> int:
    """Return a whole number of ``low`` to ``high`` that is no ``bool``."""
    if type(value) is not int:
        raise ValueError(f"{name} must be an int, not {type(value).__name__}")
    if not low <= value <= high:
        raise ValueError(f"{name} must be between {low} and {high}")
    return value


def _button(item: object) -> GamepadButton:
    """Return the button that an item of ``buttons`` stands for."""
    if isinstance(item, GamepadButton):
        return item
    if isinstance(item, str):
        # Only ASCII letters name a button: the upper case of a long s is S.
        button = _BY_NAME.get(item.upper()) if item.isascii() else None
        if button is None:
            raise ValueError("buttons holds a name that is no button")
        return button
    raise ValueError(
        f"buttons must hold GamepadButton or names, not {type(item).__name__}"
    )


def _buttons(buttons: object) -> frozenset[GamepadButton]:
    """Return the set of buttons that ``buttons`` stands for."""
    if isinstance(buttons, GamepadButton):
        return frozenset({buttons})
    if isinstance(buttons, int):
        if type(buttons) is not int:
            raise ValueError(
                f"buttons must be a plain int as a mask, not {type(buttons).__name__}"
            )
        if buttons < 0 or buttons & ~_KNOWN_MASK:
            raise ValueError("buttons holds a bit that is no button")
        return frozenset(button for button in GamepadButton if buttons >> button & 1)
    if isinstance(buttons, str | bytes):
        # A text is an iterable of characters, which is never what is meant.
        raise ValueError(  # noqa: TRY004
            "buttons must be buttons, names or a mask, not a text"
        )
    if not isinstance(buttons, Iterable):
        raise ValueError(  # noqa: TRY004
            f"buttons must be buttons, names or a mask, not {type(buttons).__name__}"
        )
    return frozenset(_button(item) for item in buttons)


@dataclass(frozen=True)
class GamepadControls:
    """The state of the controls of a virtual gamepad.

    ``buttons`` holds the buttons that are pressed: an iterable of
    ``GamepadButton`` or of their names (``"A"``, ``"start"``, in any case), or
    the mask of the buttons as an ``int`` of known bits only. It is kept as a
    ``frozenset`` of ``GamepadButton``, and ``mask`` gives the mask. ``dpad`` is
    -1 while it is released, and 0 to 7 clockwise from up. ``lx``, ``ly``, ``rx``
    and ``ry`` are the sticks, 0 to 255, with 128 in the centre and 0 for left
    and up. ``lt`` and ``rt`` are the triggers, 0 to 255, 0 for released. No
    value is converted: a ``bool``, a ``float``, a text and a number out of its
    range raise ``ValueError``. The annotation of ``buttons`` is what it accepts;
    the attribute is always a ``frozenset`` of ``GamepadButton``. The names are
    matched in ASCII only.

    By the upstream description a clock reads a D-pad outside of 0 to 7 as
    released, so that this class refuses it instead. Which direction of the
    sticks is which axis of a phone was not seen.
    """

    buttons: ButtonsLike = field(default=frozenset())
    dpad: int = _DPAD_RELEASED
    lx: int = _AXIS_CENTRE
    ly: int = _AXIS_CENTRE
    rx: int = _AXIS_CENTRE
    ry: int = _AXIS_CENTRE
    lt: int = 0
    rt: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(self, "buttons", _buttons(self.buttons))
        _check_int(self.dpad, "dpad", _DPAD_RELEASED, _DPAD_LIMIT)
        for name in ("lx", "ly", "rx", "ry", "lt", "rt"):
            _check_int(getattr(self, name), name, 0, _AXIS_LIMIT)

    @classmethod
    def released(cls) -> "GamepadControls":
        """Return the controls with no button pressed and everything centred."""
        return cls()

    @property
    def pressed(self) -> frozenset[GamepadButton]:
        """The buttons that are pressed."""
        buttons = self.buttons
        assert isinstance(buttons, frozenset)
        return buttons

    @property
    def mask(self) -> int:
        """The mask of the buttons that are pressed, as the datagram holds it."""
        return sum(1 << button for button in self.pressed)


def _token_bytes(token: object) -> bytes:
    """Return the 16 bytes of a token, which is never part of an error."""
    if isinstance(token, SecretStr):
        token = token.get_secret_value()
    if isinstance(token, str):
        if _TOKEN_DIGITS.fullmatch(token) is None:
            raise ValueError("token must be 32 hexadecimal digits or 16 bytes")
        return bytes.fromhex(token)
    if isinstance(token, bytes | bytearray | memoryview):
        raw = bytes(token)
        if len(raw) != _TOKEN_BYTES:
            raise ValueError("token must be 32 hexadecimal digits or 16 bytes")
        return raw
    raise ValueError(
        f"token must be a str, a SecretStr or bytes, not {type(token).__name__}"
    )


def encode_controls(
    token: str | SecretStr | bytes, sequence: int, controls: GamepadControls
) -> bytes:
    """Return the datagram of 32 bytes for the controls of a session.

    ``token`` is the token of the session: 32 hexadecimal digits as a ``str`` or
    a ``SecretStr`` (the form that ``gamepad.start_remote`` returns), or the 16
    bytes themselves. ``sequence`` is a whole number from 0 to 4294967295 and no
    ``bool``; by the upstream description a clock ignores a datagram whose
    sequence is not higher than the one before, so a sender counts up from 1. ``controls`` is a ``GamepadControls``.

    Every wrong argument, of a wrong type or of a wrong value, raises
    ``ValueError``; the message never shows the token.
    """
    if not isinstance(controls, GamepadControls):
        raise ValueError(  # noqa: TRY004
            f"controls must be GamepadControls, not {type(controls).__name__}"
        )
    key = _token_bytes(token)
    _check_int(sequence, "sequence", 0, _SEQUENCE_LIMIT)
    return _DATAGRAM.pack(
        _VERSION,
        key,
        sequence,
        controls.mask,
        controls.dpad,
        controls.lx,
        controls.ly,
        controls.rx,
        controls.ry,
        controls.lt,
        controls.rt,
    )
