"""Find clocks on the local network by the UDP discovery of the firmware."""

import asyncio
import ipaddress
import socket
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, Final

from awtrixng.exceptions import DiscoveryError
from awtrixng.models.discovery import DiscoveredClock

__all__ = ["DiscoveredClock", "discover", "discover_async"]

# The port that a clock listens on for the request, and the port that it sends
# its answer to, by the upstream description.
REQUEST_PORT: Final = 4210
REPLY_PORT: Final = 4211
# The text of the request. A clock matches the start of the datagram.
QUERY: Final = b"FIND_AWTRIXNG"
# The receive buffer of a clock is 128 bytes, so an answer is at most 127.
MAX_REPLY_BYTES: Final = 127
# At most this many different clocks are returned, however many answer.
MAX_RESULTS: Final = 256
# The longest time that a call waits for answers, in seconds.
MAX_TIMEOUT: Final = 60.0
_DEFAULT_WEB_PORT: Final = 80
_MAX_PORT: Final = 65535


def _check_port(name: str, value: object) -> None:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not 1 <= value <= _MAX_PORT
    ):
        raise ValueError(f"{name} must be an integer from 1 to {_MAX_PORT}")


def _is_ipv4(value: object) -> bool:
    """Tell whether ``value`` is the text of an IPv4 address."""
    if not isinstance(value, str):
        return False
    try:
        ipaddress.IPv4Address(value)
    except ValueError:
        return False
    return True


def _check_timeout(timeout: object) -> None:
    """Raise ValueError, naming the argument but not its value, if it is wrong."""
    if (
        isinstance(timeout, bool)
        or not isinstance(timeout, int | float)
        # A comparison with nan is false, so nan and the infinities fall out here,
        # and a huge int needs no conversion to a float.
        or not 0 < timeout <= MAX_TIMEOUT
    ):
        raise ValueError(
            f"timeout must be a number of seconds above 0 and at most {MAX_TIMEOUT:g}"
        )


def _check_arguments(
    timeout: object, broadcast: object, request_port: object, reply_port: object
) -> None:
    """Raise ValueError, naming the argument but not its value, if one is wrong."""
    _check_timeout(timeout)
    if not _is_ipv4(broadcast):
        raise ValueError("broadcast must be an IPv4 address as text")
    _check_port("request_port", request_port)
    _check_port("reply_port", reply_port)
    if request_port == reply_port:
        raise ValueError("request_port and reply_port must differ")


def _is_hostname(text: str) -> bool:
    """Tell whether ``text`` can be taken as the hostname of a clock.

    It is not empty, holds no colon and no character that does not print: control
    and format characters, line and paragraph separators, and spaces other than
    the plain one. It is still text that anybody can send.
    """
    return bool(text) and ":" not in text and text.isprintable()


def _parse_reply(data: bytes) -> tuple[str, int] | None:
    """Return the hostname and the web port of an answer, or None if it is not one.

    An answer is ``host`` or ``host:port`` in UTF-8, at most ``MAX_REPLY_BYTES``
    long. The port is made of the digits 0 to 9 only and is from 1 to 65535. The
    hostname is one that ``_is_hostname`` accepts.
    """
    if len(data) > MAX_REPLY_BYTES:
        return None
    try:
        text = data.decode("utf-8").strip()
    except UnicodeDecodeError:
        return None
    hostname, separator, port_text = text.rpartition(":")
    port = _DEFAULT_WEB_PORT
    if separator:
        if not (port_text.isascii() and port_text.isdigit()):
            return None
        port = int(port_text)
        if not 1 <= port <= _MAX_PORT:
            return None
    else:
        hostname = text
    if not _is_hostname(hostname):
        return None
    return hostname, port


class _Replies:
    """The clocks that answered, without the doubles, up to ``MAX_RESULTS``."""

    def __init__(self) -> None:
        self._found: dict[tuple[str, int], DiscoveredClock] = {}

    def add(self, data: bytes, address: str) -> None:
        """Take an answer that came from ``address``, if it is a new clock."""
        parsed = _parse_reply(data)
        if parsed is None:
            return
        hostname, port = parsed
        self.add_clock(DiscoveredClock(hostname, address, port))

    def add_clock(self, clock: DiscoveredClock) -> None:
        """Take a clock, if its address and port are new and there is room."""
        key = (clock.address, clock.port)
        if key in self._found or len(self._found) >= MAX_RESULTS:
            return
        self._found[key] = clock

    def result(self) -> list[DiscoveredClock]:
        """Return the clocks by address, in the order of the numbers, then port."""
        return sorted(
            self._found.values(),
            key=lambda clock: (ipaddress.IPv4Address(clock.address), clock.port),
        )


def _listen_error(port: int, error: OSError) -> DiscoveryError:
    # Only the port and the class of the cause are named: the text of an OSError
    # can hold an address.
    return DiscoveryError(
        f"the discovery cannot listen on UDP port {port} ({type(error).__name__})"
    )


def _send_error(port: int, error: OSError) -> DiscoveryError:
    return DiscoveryError(
        f"the discovery cannot send its request to UDP port {port} "
        f"({type(error).__name__})"
    )


@contextmanager
def _open_and_ask(
    broadcast: str, request_port: int, reply_port: int
) -> Iterator[socket.socket]:
    """Bind the reply port, send the request once and give the socket.

    The socket is closed when the block ends, and also if one of the steps fails.
    """
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    except OSError as error:
        raise DiscoveryError(
            f"the discovery cannot open a UDP socket ({type(error).__name__})"
        ) from error
    with sock:
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.bind(("", reply_port))
        except OSError as error:
            raise _listen_error(reply_port, error) from error
        try:
            sock.sendto(QUERY, (broadcast, request_port))
        except OSError as error:
            raise _send_error(request_port, error) from error
        yield sock


def discover(
    timeout: float = 2.0,
    broadcast: str = "255.255.255.255",
    *,
    request_port: int = REQUEST_PORT,
    reply_port: int = REPLY_PORT,
) -> list[DiscoveredClock]:
    """Return the clocks of the local network that answer a broadcast.

    One datagram, ``FIND_AWTRIXNG``, is sent once to ``broadcast`` on UDP port
    4210, and the call listens on UDP port 4211 on all IPv4 interfaces for
    ``timeout`` seconds. By the upstream description, a clock that is connected
    to a network answers with its hostname, and with ``:port`` if its web port
    is not 80, to the sender on port 4211. The whole time is always waited, the
    request is not repeated, and no HTTP request is made. Call it again if
    nothing came. A clock that does not answer is not an error: the result is an
    empty list.

    The result holds each address and web port once, the first answer winning,
    at most ``MAX_RESULTS`` (256) clocks, sorted by address and port. An answer
    that is not ``host`` or ``host:port`` of at most 127 bytes is ignored. Any
    datagram on port 4211 can be sent by anybody on the network, so the clocks
    are hints and not authenticated: confirm one with ``device.version()`` before
    you send it anything private. The hostname is untrusted text. Dropping the
    doubles and the limit of 256 are no defense against spoofing: anybody on the
    network can answer for any address it can send from, and can fill the list
    with made-up clocks. Nothing is logged, and the errors hold no address and no
    answer.

    ``broadcast`` is the IPv4 address as text that the request goes to. Use the
    broadcast address of the subnet, such as ``192.0.2.255``, if a router or a
    firewall drops ``255.255.255.255``. Only IPv4 is used, and no interface is
    picked: a computer with several networks sends one request on the route of
    the operating system, so call this once per subnet address. Clocks in setup
    mode do not answer, and a network with client isolation or a guest network
    can block broadcasts. Something else that listens on UDP port 4211, such as
    the script host of the firmware, can keep this call from starting.

    ``request_port`` and ``reply_port`` are for tests and unusual setups, and
    must differ.

    This call blocks for ``timeout`` seconds. Async code uses
    ``discover_async``. ``ValueError`` is raised before anything is opened if
    ``timeout`` is not a number above 0 and at most 60, ``broadcast`` is not
    the text of an IPv4 address or a port is not an integer from 1 to 65535.
    ``DiscoveryError`` is raised if the socket cannot be bound to the reply port
    or the request cannot be sent. Nothing here was seen on a hardware clock.
    """
    _check_arguments(timeout, broadcast, request_port, reply_port)
    replies = _Replies()
    with _open_and_ask(broadcast, request_port, reply_port) as sock:
        deadline = time.monotonic() + timeout
        while (left := deadline - time.monotonic()) > 0:
            sock.settimeout(left)
            try:
                data, source = sock.recvfrom(MAX_REPLY_BYTES + 1)
            except TimeoutError:
                break
            except ConnectionError:
                # Some systems report an unreachable sender on the next read.
                continue
            except OSError as error:
                raise _listen_error(reply_port, error) from error
            replies.add(data, source[0])
    return replies.result()


class _Listener(asyncio.DatagramProtocol):
    """Hand the answers that arrive to the collector, and ignore all errors."""

    def __init__(self, replies: _Replies) -> None:
        self._replies = replies

    def datagram_received(self, data: bytes, addr: Any) -> None:
        self._replies.add(data, addr[0])

    def error_received(self, exc: Exception) -> None:
        # An unreachable sender or a full buffer does not end the discovery.
        return None


async def discover_async(
    timeout: float = 2.0,
    broadcast: str = "255.255.255.255",
    *,
    request_port: int = REQUEST_PORT,
    reply_port: int = REPLY_PORT,
) -> list[DiscoveredClock]:
    """Return the clocks of the local network that answer a broadcast.

    The asynchronous form of ``discover``, with the same arguments, the same
    result and the same errors, which ``discover`` describes. It listens with an
    ``asyncio`` datagram endpoint and waits with ``asyncio.sleep``, so the event
    loop is not blocked. The whole ``timeout`` is always waited. If the task is
    cancelled, the endpoint is closed and ``CancelledError`` is raised. A second
    call while one is running raises ``DiscoveryError``, as the reply port is
    taken. Nothing here was seen on a hardware clock.
    """
    _check_arguments(timeout, broadcast, request_port, reply_port)
    replies = _Replies()
    with _open_and_ask(broadcast, request_port, reply_port) as sock:
        # The request was sent while the socket still blocked. That is intended:
        # a single small datagram does not wait, and a failure to send is raised
        # here as DiscoveryError, which the transport of asyncio would not do.
        sock.setblocking(False)
        loop = asyncio.get_running_loop()
        transport, _ = await loop.create_datagram_endpoint(
            lambda: _Listener(replies), sock=sock
        )
        try:
            await asyncio.sleep(timeout)
        finally:
            transport.close()
    return replies.result()
