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
the upstream description it travels in clear. Nothing here shows it in an error,
in ``repr`` or in a pickle. ``GamepadSender`` and ``AsyncGamepadSender`` send the
datagrams to one host over IPv4 and nowhere else.
"""

import asyncio
import ipaddress
import re
import socket
import struct
import threading
import weakref
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass, field
from enum import IntEnum
from types import TracebackType
from typing import Any, Final, NoReturn, Self, TypeAlias

from pydantic import SecretStr

from awtrixng.exceptions import AwtrixError
from awtrixng.models.gamepad import GamepadRemoteSession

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

_PORT_LIMIT: Final = 65535
# The seconds between two datagrams of the keepalive: the clock ends a session a
# second after the last datagram, by the upstream description.
_INTERVAL_DEFAULT: Final = 0.05
_INTERVAL_MIN: Final = 0.005
_INTERVAL_MAX: Final = 0.1
# How long close waits for the thread of the keepalive.
_JOIN_LIMIT: Final = 1.0
_BROADCAST: Final = ipaddress.IPv4Address("255.255.255.255")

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


class GamepadSendError(AwtrixError):
    """A datagram of a virtual gamepad could not be sent, or may not be.

    The message names what went wrong and the class of the exception that caused
    it, if there was one, and never the host, the address, the port or the token.
    The cause is not kept, as the text of an error of the system can name an
    address. A wrong argument is no such error: it raises ``ValueError``.
    """


def _failed(what: str, cause: BaseException | None = None) -> GamepadSendError:
    """Return an error that names what failed, and the class of its cause only."""
    if cause is None:
        return GamepadSendError(what)
    return GamepadSendError(f"{what}: {type(cause).__name__}")


def _check_host(host: object) -> str:
    if type(host) is not str:
        raise ValueError(f"host must be a str, not {type(host).__name__}")
    if not host:
        raise ValueError("host must not be empty")
    return host


def _check_port(port: object) -> int:
    return _check_int(port, "port", 1, _PORT_LIMIT)


def _check_address(address: str) -> str:
    """Return a resolved address, if datagrams may be sent to it.

    Only the address of one host is allowed, so that a datagram never reaches more
    than one: a multicast address, the broadcast address and the unspecified
    address (which stands for this host on some systems) are refused.
    """
    try:
        ip = ipaddress.IPv4Address(address)
    except ValueError:
        ip = None
    # Raised outside of the handler, so that the text of the error is no context.
    if ip is None:
        raise _failed("the destination is no IPv4 address")
    if ip.is_multicast or ip.is_unspecified or ip == _BROADCAST:
        raise _failed("the destination is not the address of one host")
    return address


def _first_address(infos: Sequence[tuple[Any, ...]]) -> str:
    """Return the first IPv4 address of the result of ``getaddrinfo``."""
    for info in infos:
        sockaddr = info[4]
        if isinstance(sockaddr, tuple) and isinstance(sockaddr[0], str):
            return _check_address(sockaddr[0])
    raise _failed("the host has no IPv4 address")


def _check_keepalive(keepalive: object) -> bool:
    if type(keepalive) is not bool:
        raise ValueError(f"keepalive must be a bool, not {type(keepalive).__name__}")
    return keepalive


def _check_interval(interval: object) -> float:
    """Return the seconds between two datagrams of the keepalive."""
    if type(interval) not in (int, float):
        raise ValueError(f"interval must be a number, not {type(interval).__name__}")
    # A comparison with NaN is false, so it is refused here as well.
    if not _INTERVAL_MIN <= interval <= _INTERVAL_MAX:  # type: ignore[operator]
        raise ValueError(
            f"interval must be between {_INTERVAL_MIN} and {_INTERVAL_MAX} seconds"
        )
    return float(interval)  # type: ignore[arg-type]


def _drop(udp: socket.socket, stop: threading.Event) -> None:
    """Stop the keepalive and close the socket of a sender that is gone."""
    stop.set()
    udp.close()


def _keepalive(
    reference: "weakref.ReferenceType[GamepadSender]",
    stop: threading.Event,
    interval: float,
) -> None:
    """Send the last controls again until the sender is closed or gone.

    The thread holds no strong reference to the sender between two datagrams, so
    that a sender that is dropped without ``close`` is collected, and its
    finalizer ends the thread.
    """
    while not stop.wait(interval):
        sender = reference()
        if sender is None or not sender._tick():
            return
        del sender


class GamepadSender:
    """Sends the controls of a virtual gamepad to a clock as UDP datagrams.

    EXPERIMENTAL: the datagram follows the upstream description, and may still
    change.

    ``host`` and ``port`` name where the datagrams go, and ``token`` is the token
    of the session that ``gamepad.start_remote`` returned (32 hexadecimal digits,
    a ``SecretStr`` or 16 bytes). The host is resolved once, when the sender is
    made, and only to an IPv4 address; an IPv6 literal, a host that has none, a
    multicast address, the broadcast address and the unspecified address raise
    ``GamepadSendError`` before a socket is opened. A changed address of the host
    is not followed: a new session needs a new sender.

    One UDP socket that is not connected is opened, and every datagram goes to the
    one address with ``sendto``. UDP gives no feedback: a datagram that is lost, a
    session that ended and a token that is wrong are not reported. By the
    upstream description a clock ends a session a second after the last datagram
    that it accepted, so the controls should be sent whenever they change and at
    least every 100 ms, and ``gamepad.state().remotes`` tells whether the clock
    lists the session. The token travels in clear.

    Nothing is sent in the background unless ``keepalive=True``. Then one daemon
    thread starts with the first ``send`` and sends the last controls again every
    ``interval`` seconds (0.005 to 0.1, 0.05 by default), so that the session
    stays alive between the changes. It also uses sequence numbers: at 0.005
    seconds the 4294967295 of them last about 248 days. While it runs, a program
    that stalls leaves the last controls held on the clock, such as a pressed
    button: call ``release()`` and then ``close`` (or leave the ``with`` block)
    when the controls are no longer needed. ``close`` stops the thread and joins
    it. A sender that is dropped without ``close`` is closed when it is
    collected, as the thread holds no reference to it, but the moment of that is
    up to the interpreter, so ``close`` or a ``with`` block is the way. An
    error of the thread, such as a sequence that is used up, is kept and raised
    by the next ``send`` or ``close``, whichever comes first, and stops the
    thread; it is neither swallowed nor logged. The next ``send`` that
    succeeds starts the thread again.

    ``send`` is safe to call from several threads: the sequence is counted up from
    1 and written under a lock, so that no two datagrams share a number and the
    order of the numbers is the order of sending. The sequence is never reused or
    wrapped, so the sender raises ``GamepadSendError`` after 4294967295
    datagrams. The sender is a context manager that closes the socket, and
    ``close`` can be called again. It shows neither the token nor the address in
    ``repr``, and it cannot be pickled or copied.
    """

    __slots__ = (
        "__weakref__",
        "_address",
        "_error",
        "_finalizer",
        "_interval",
        "_keepalive",
        "_key",
        "_last",
        "_lock",
        "_sequence",
        "_socket",
        "_stop",
        "_thread",
    )

    def __init__(
        self,
        host: str,
        port: int,
        token: str | SecretStr | bytes,
        *,
        keepalive: bool = False,
        interval: float = _INTERVAL_DEFAULT,
    ) -> None:
        host = _check_host(host)
        port = _check_port(port)
        key = _token_bytes(token)
        self._keepalive = _check_keepalive(keepalive)
        self._interval = _check_interval(interval)
        # The errors are raised outside of the handlers, so that the text of an
        # error of the system, which can name an address, is no context.
        failure: GamepadSendError | None = None
        try:
            infos = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_DGRAM)
        except (OSError, ValueError) as error:
            # A host that no codec takes (too long a label, an empty label, a
            # lone surrogate) raises UnicodeError, a ValueError whose text can
            # quote it.
            failure = _failed("the host cannot be resolved", error)
        if failure is not None:
            raise failure
        address = _first_address(infos)
        try:
            udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        except OSError as error:
            failure = _failed("a socket cannot be opened", error)
        if failure is not None:
            raise failure
        self._socket: socket.socket | None = udp
        self._address = (address, port)
        self._key = key
        self._sequence = 0
        self._last: GamepadControls | None = None
        self._error: GamepadSendError | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        # Closes the socket and stops the thread of a sender that is dropped.
        self._finalizer = weakref.finalize(self, _drop, udp, self._stop)

    def _transmit(self, controls: GamepadControls) -> int:
        """Send the controls as the next datagram. The lock must be held."""
        if self._socket is None:
            raise _failed("the sender is closed")
        if self._sequence >= _SEQUENCE_LIMIT:
            raise _failed("the sequence is used up")
        sequence = self._sequence + 1
        datagram = encode_controls(self._key, sequence, controls)
        failure: GamepadSendError | None = None
        try:
            self._socket.sendto(datagram, self._address)
        except OSError as error:
            failure = _failed("the datagram cannot be sent", error)
        if failure is not None:
            raise failure
        self._sequence = sequence
        return sequence

    def _raise_stored(self) -> None:
        """Raise the error of the thread, once. The lock must be held."""
        error, self._error = self._error, None
        if error is not None:
            raise error

    def send(self, controls: GamepadControls) -> int:
        """Send the controls and return the sequence of the datagram.

        ``GamepadSendError`` is raised for a sender that is closed, for a sequence
        that is used up, for a datagram that the system refuses and for an error
        that the thread of ``keepalive`` kept; the datagram of a refusal is not
        counted. A UDP datagram that is lost on its way is not noticed.
        """
        with self._lock:
            self._raise_stored()
            sequence = self._transmit(controls)
            self._last = controls
            if self._keepalive and (
                self._thread is None or not self._thread.is_alive()
            ):
                self._thread = threading.Thread(
                    target=_keepalive,
                    args=(weakref.ref(self), self._stop, self._interval),
                    name="awtrixng-gamepad-keepalive",
                    daemon=True,
                )
                self._thread.start()
            return sequence

    def release(self) -> int:
        """Send the controls with every button released and return the sequence."""
        return self.send(GamepadControls.released())

    def _tick(self) -> bool:
        """Send the last controls again. Return whether the keepalive goes on."""
        with self._lock:
            if self._socket is None:
                return False
            if self._last is None:
                return True
            try:
                self._transmit(self._last)
            except GamepadSendError as error:
                self._error = error
                return False
            return True

    def close(self) -> None:
        """Close the socket and stop the thread. Calling it again does nothing.

        An error that the thread of ``keepalive`` kept is raised, once, after
        everything is closed.
        """
        self._stop.set()
        with self._lock:
            udp, self._socket = self._socket, None
            thread = self._thread
            error, self._error = self._error, None
        self._finalizer.detach()
        if udp is not None:
            udp.close()
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=_JOIN_LIMIT)
        if error is not None:
            raise error

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def __repr__(self) -> str:
        state = "closed" if self._socket is None else "open"
        return f"<GamepadSender {state}>"

    def __reduce__(self) -> NoReturn:
        raise TypeError("a GamepadSender cannot be pickled or copied")


async def _keepalive_task(
    reference: "weakref.ReferenceType[AsyncGamepadSender]",
    sleep: Callable[[float], Awaitable[None]],
    interval: float,
) -> None:
    """Send the last controls again until the sender is closed or gone.

    The task holds no strong reference to the sender while it sleeps, so that a
    sender that is dropped without ``close`` is collected; the task then ends at
    its next wake-up, at most ``interval`` seconds later.
    """
    while True:
        await sleep(interval)
        sender = reference()
        if sender is None or not sender._tick():
            return
        del sender


class AsyncGamepadSender:
    """Sends the controls of a virtual gamepad from asynchronous code.

    EXPERIMENTAL: the datagram follows the upstream description, and may still
    change.

    It does what ``GamepadSender`` does, with the same rules for the host, the
    address, the sequence and the token, but nothing blocks the event loop: the
    host is resolved with ``loop.getaddrinfo`` when the sender is opened, and the
    datagrams go through a non-blocking UDP socket with ``sendto``. ``open()``
    does both, and ``async with`` calls it. The arguments are checked when the
    sender is made, and nothing is resolved or opened before ``open()``.

    Nothing is sent in the background unless ``keepalive=True``. Then one
    ``asyncio.Task`` starts with the first ``send`` and sends the last controls
    again every ``interval`` seconds (0.005 to 0.1, 0.05 by default). It also
    uses sequence numbers: at 0.005 seconds the 4294967295 of them last about 248
    days. While it runs, a program that stalls leaves the last controls held on
    the clock, such as a pressed button: ``await release()`` and then ``close``
    (or leave the ``async with`` block) when the controls are no longer needed.
    ``close`` cancels the task and waits for it. A sender that is dropped without
    ``close`` has its socket closed when it is collected and its task ends at
    its next wake-up, as the task holds no reference to the sender, but the
    moment of that is up to the interpreter, so ``close`` or an ``async with``
    block is the way. An error of the task is kept and raised by the
    next ``send`` or ``close``, whichever comes first, and ends the task; the
    next ``send`` that succeeds starts the task again.

    ``send`` has no point at which it waits, so a task that is cancelled before
    it runs sends nothing and uses no sequence. A datagram that the system cannot
    take at once because its buffer is full (``BlockingIOError``) is dropped like a
    datagram that is lost on the way: the number is used and returned, and no
    error is raised. The sender is meant for one event loop and is not safe to
    share between threads.

    The token travels in clear. ``repr`` shows neither it nor the host, and the
    sender cannot be pickled or copied.
    """

    __slots__ = (
        "__weakref__",
        "_address",
        "_closed",
        "_error",
        "_finalizer",
        "_host",
        "_interval",
        "_keepalive",
        "_key",
        "_last",
        "_port",
        "_sequence",
        "_sleep",
        "_socket",
        "_task",
    )

    def __init__(
        self,
        host: str,
        port: int,
        token: str | SecretStr | bytes,
        *,
        keepalive: bool = False,
        interval: float = _INTERVAL_DEFAULT,
    ) -> None:
        self._host: str | None = _check_host(host)
        self._port = _check_port(port)
        self._key = _token_bytes(token)
        self._keepalive = _check_keepalive(keepalive)
        self._interval = _check_interval(interval)
        self._sequence = 0
        self._socket: socket.socket | None = None
        self._address: tuple[str, int] | None = None
        self._closed = False
        self._last: GamepadControls | None = None
        self._error: GamepadSendError | None = None
        self._task: asyncio.Task[None] | None = None
        self._finalizer: weakref.finalize[..., Any] | None = None
        self._sleep: Callable[[float], Awaitable[None]] = asyncio.sleep

    async def open(self) -> Self:
        """Resolve the host and open the socket. Calling it again does nothing.

        ``GamepadSendError`` is raised if the sender was closed, if the host
        cannot be resolved to the address of one host over IPv4, or if the socket
        cannot be opened; the socket is opened only after the address was
        accepted.
        """
        if self._closed:
            raise _failed("the sender is closed")
        if self._socket is not None:
            return self
        assert self._host is not None
        failure: GamepadSendError | None = None
        try:
            infos = await asyncio.get_running_loop().getaddrinfo(
                self._host, self._port, family=socket.AF_INET, type=socket.SOCK_DGRAM
            )
        except (OSError, ValueError) as error:
            # A host that no codec takes (too long a label, an empty label, a
            # lone surrogate) raises UnicodeError, a ValueError whose text can
            # quote it.
            failure = _failed("the host cannot be resolved", error)
        if failure is not None:
            raise failure
        address = _first_address(infos)
        try:
            udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            udp.setblocking(False)
        except OSError as error:
            failure = _failed("a socket cannot be opened", error)
        if failure is not None:
            raise failure
        if self._closed:
            # Closed while the host was resolved.
            udp.close()
            raise _failed("the sender is closed")
        if self._socket is not None:
            # Opened by another task while the host was resolved.
            udp.close()
            return self
        self._address = (address, self._port)
        self._host = None
        self._socket = udp
        # Closes the socket of a sender that is dropped without close.
        self._finalizer = weakref.finalize(self, udp.close)
        return self

    def _transmit(self, controls: GamepadControls) -> int:
        """Send the controls as the next datagram, and return its sequence."""
        if self._socket is None or self._address is None:
            raise _failed("the sender is closed" if self._closed else "not open")
        if self._sequence >= _SEQUENCE_LIMIT:
            raise _failed("the sequence is used up")
        sequence = self._sequence + 1
        datagram = encode_controls(self._key, sequence, controls)
        failure: GamepadSendError | None = None
        try:
            self._socket.sendto(datagram, self._address)
        except BlockingIOError:
            # The buffer is full: the datagram is dropped, as UDP may drop it.
            pass
        except OSError as error:
            failure = _failed("the datagram cannot be sent", error)
        if failure is not None:
            raise failure
        self._sequence = sequence
        return sequence

    def _raise_stored(self) -> None:
        """Raise the error of the task, once."""
        error, self._error = self._error, None
        if error is not None:
            raise error

    async def send(self, controls: GamepadControls) -> int:
        """Send the controls and return the sequence of the datagram.

        ``GamepadSendError`` is raised for a sender that is not open or is closed,
        for a sequence that is used up, for a datagram that the system refuses and
        for an error that the task of ``keepalive`` kept; the datagram of a refusal
        is not counted. A datagram that is dropped because the buffer is full, or
        that is lost on its way, is not noticed.
        """
        self._raise_stored()
        sequence = self._transmit(controls)
        self._last = controls
        if self._keepalive and (self._task is None or self._task.done()):
            self._task = asyncio.get_running_loop().create_task(
                _keepalive_task(weakref.ref(self), self._sleep, self._interval)
            )
        return sequence

    async def release(self) -> int:
        """Send the controls with every button released and return the sequence."""
        return await self.send(GamepadControls.released())

    def _tick(self) -> bool:
        """Send the last controls again. Return whether the keepalive goes on."""
        if self._socket is None:
            return False
        if self._last is None:
            return True
        try:
            self._transmit(self._last)
        except GamepadSendError as error:
            self._error = error
            return False
        return True

    async def close(self) -> None:
        """Close the socket and stop the task. Calling it again does nothing.

        An error that the task of ``keepalive`` kept is raised, once, after
        everything is closed.
        """
        self._closed = True
        udp, self._socket = self._socket, None
        self._host = None
        task, self._task = self._task, None
        error, self._error = self._error, None
        if self._finalizer is not None:
            self._finalizer.detach()
        if udp is not None:
            udp.close()
        if task is not None and task is not asyncio.current_task():
            task.cancel()
            await asyncio.wait([task])
        if error is not None:
            raise error

    async def __aenter__(self) -> Self:
        return await self.open()

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.close()

    def __repr__(self) -> str:
        if self._closed:
            state = "closed"
        elif self._socket is None:
            state = "not open"
        else:
            state = "open"
        return f"<AsyncGamepadSender {state}>"

    def __reduce__(self) -> NoReturn:
        raise TypeError("an AsyncGamepadSender cannot be pickled or copied")


class GamepadSession:
    """A session of a phone that plays through the clock, and its sender.

    ``gamepad.remote()`` of a client yields it. ``info`` is the answer of the clock
    (the port, the token, the player and the number of the session), and ``send``
    and ``release`` send the controls to the clock with a ``GamepadSender``. It is
    no more than that: it does not keep the session alive by itself, as UDP gives
    no feedback and by the upstream description the clock ends a session a second
    after the last datagram. ``repr`` and a pickle show no token.
    """

    __slots__ = ("_sender", "info")

    def __init__(self, info: GamepadRemoteSession, sender: GamepadSender) -> None:
        self.info = info
        self._sender = sender

    def send(self, controls: GamepadControls) -> int:
        """Send the controls and return the sequence, as ``GamepadSender.send``."""
        return self._sender.send(controls)

    def release(self) -> int:
        """Send the controls with everything released and return the sequence."""
        return self._sender.release()

    def __repr__(self) -> str:
        return f"<GamepadSession player={self.info.player}>"

    def __reduce__(self) -> NoReturn:
        raise TypeError("a GamepadSession cannot be pickled or copied")


class AsyncGamepadSession:
    """A session of a phone, as ``GamepadSession`` is, for asynchronous code.

    ``gamepad.remote()`` of an ``AsyncAwtrixClient`` yields it, and ``send`` and
    ``release`` are coroutines that use an ``AsyncGamepadSender``.
    """

    __slots__ = ("_sender", "info")

    def __init__(self, info: GamepadRemoteSession, sender: AsyncGamepadSender) -> None:
        self.info = info
        self._sender = sender

    async def send(self, controls: GamepadControls) -> int:
        """Send the controls and return the sequence."""
        return await self._sender.send(controls)

    async def release(self) -> int:
        """Send the controls with everything released and return the sequence."""
        return await self._sender.release()

    def __repr__(self) -> str:
        return f"<AsyncGamepadSession player={self.info.player}>"

    def __reduce__(self) -> NoReturn:
        raise TypeError("an AsyncGamepadSession cannot be pickled or copied")
