"""A decoder of the datagrams of a virtual gamepad, as the clock reads them.

It is written for the tests from the upstream description and reuses no code
of the encoder of the package, so that the two can disagree. Both follow the
same layout, so a mistake of the description itself would be in both. It follows
the rules of the receiver of the clock: a datagram counts only if it is exactly
32 bytes long, its first byte is 1, its token is one of a session, and its
sequence is higher than the last one of the session, the first datagram of a
session excepted. A datagram that does not count is ignored without a word.
"""

import struct
from dataclasses import dataclass


@dataclass(frozen=True)
class Decoded:
    """What a datagram holds."""

    sequence: int
    buttons: int
    dpad: int
    lx: int
    ly: int
    rx: int
    ry: int
    lt: int
    rt: int


def decode(data: bytes) -> tuple[bytes, Decoded] | None:
    """Return the token and the controls of a datagram, or None if it is no one."""
    if len(data) != 32 or data[0] != 1:
        return None
    (
        _,
        token,
        sequence,
        buttons,
        dpad,
        lx,
        ly,
        rx,
        ry,
        lt,
        rt,
    ) = struct.unpack("<B16sIIb4B2B", data)
    # The clock reads a D-pad outside of 0 to 7 as released.
    if not 0 <= dpad <= 7:
        dpad = -1
    return token, Decoded(sequence, buttons, dpad, lx, ly, rx, ry, lt, rt)


class Receiver:
    """The state of the sessions of a clock that read datagrams."""

    def __init__(self, *tokens: str) -> None:
        self.last: dict[bytes, int | None] = {
            bytes.fromhex(token): None for token in tokens
        }
        self.accepted: list[Decoded] = []

    def receive(self, data: bytes) -> bool:
        """Read a datagram, and tell whether the clock would have used it."""
        decoded = decode(data)
        if decoded is None:
            return False
        token, controls = decoded
        if token not in self.last:
            return False
        last = self.last[token]
        if last is not None and controls.sequence <= last:
            return False
        self.last[token] = controls.sequence
        self.accepted.append(controls)
        return True
