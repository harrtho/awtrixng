"""Find clocks on the local network by the UDP discovery of the firmware."""

import ipaddress
from typing import Final

from awtrixng.models.discovery import DiscoveredClock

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


def _check_arguments(
    timeout: object, broadcast: object, request_port: object, reply_port: object
) -> None:
    """Raise ValueError, naming the argument but not its value, if one is wrong."""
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
    if not _is_ipv4(broadcast):
        raise ValueError("broadcast must be an IPv4 address as text")
    _check_port("request_port", request_port)
    _check_port("reply_port", reply_port)
    if request_port == reply_port:
        raise ValueError("request_port and reply_port must differ")


def _parse_reply(data: bytes) -> tuple[str, int] | None:
    """Return the hostname and the web port of an answer, or None if it is not one.

    An answer is ``host`` or ``host:port`` in UTF-8, at most ``MAX_REPLY_BYTES``
    long. The port is made of the digits 0 to 9 only and is from 1 to 65535. The
    hostname is not empty and holds no colon and no character that does not print:
    control and format characters, line and paragraph separators, and spaces other
    than the plain one. It is still text that anybody can send.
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
    if not hostname or ":" in hostname:
        return None
    if not hostname.isprintable():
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
        key = (address, port)
        if key in self._found or len(self._found) >= MAX_RESULTS:
            return
        self._found[key] = DiscoveredClock(hostname, address, port)

    def result(self) -> list[DiscoveredClock]:
        """Return the clocks by address, in the order of the numbers, then port."""
        return sorted(
            self._found.values(),
            key=lambda clock: (ipaddress.IPv4Address(clock.address), clock.port),
        )
