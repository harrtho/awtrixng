"""Find clocks on the local network by the UDP discovery of the firmware."""

import asyncio
import errno
import ipaddress
import socket
import time
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final

from awtrixng.exceptions import DiscoveryError
from awtrixng.models.discovery import DiscoveredClock

if TYPE_CHECKING:
    from zeroconf import IPVersion, ServiceStateChange
    from zeroconf.asyncio import AsyncServiceBrowser, AsyncServiceInfo, AsyncZeroconf

__all__ = [
    "DiscoveredClock",
    "discover",
    "discover_async",
    "discover_mdns",
    "discover_mdns_async",
]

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
# The service that a clock advertises by mDNS, by the upstream description.
MDNS_SERVICE: Final = "_awtrixng._tcp.local."
# What the ImportError says if the package of the mDNS discovery is missing.
MDNS_EXTRA_HINT: Final = (
    'the mDNS discovery needs the package zeroconf: pip install "awtrixng[mdns]"'
)
_DEFAULT_WEB_PORT: Final = 80
# The longest hostname that a service may carry: a label of a DNS name.
_MAX_MDNS_HOSTNAME: Final = 63
# The longest device id that is kept. A device id is 12 hexadecimal characters.
_MAX_DEVICE_ID: Final = 32
# At most this many resolutions are started in one call, however many events come.
_MAX_RESOLUTIONS: Final = 4 * MAX_RESULTS
_LIMITED_BROADCAST: Final = ipaddress.IPv4Address("255.255.255.255")
_MAX_PORT: Final = 65535
# The Windows error WSAEMSGSIZE: a datagram longer than the buffer of the read.
# Windows raises it instead of cutting the datagram, as other systems do, and
# reports it with this number as errno, not as errno.EMSGSIZE.
_WSAEMSGSIZE: Final = 10040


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


def _txt_text(txt: Mapping[bytes, bytes | None], key: bytes) -> str | None:
    """Return the value of an entry of the text record, or None if it is unusable."""
    value = txt.get(key)
    if not isinstance(value, bytes):
        return None
    try:
        return value.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _without_suffix(text: str, suffix: str) -> str:
    """Return ``text`` without ``suffix``, which is found whatever its case."""
    if text.lower().endswith(suffix):
        return text[: -len(suffix)]
    return text


def _mdns_hostname(
    txt: Mapping[bytes, bytes | None], server: str | None, instance: str
) -> str | None:
    """Pick the hostname of a service, or None if none of the sources will do.

    The sources are, in this order, the ``name`` entry of the text record, the
    target of the service without its final dot and its ``.local``, which is
    found whatever its case, and the instance name without the service type,
    which is all of the instance name and not only its first label. Each is
    stripped of spaces and must be a hostname by ``_is_hostname``, at most 63
    characters, and more than dots, so ``.`` is not a name.
    """
    candidates = [
        _txt_text(txt, b"name"),
        _without_suffix(server.removesuffix("."), ".local") if server else None,
        _without_suffix(instance, "." + MDNS_SERVICE),
    ]
    for candidate in candidates:
        if candidate is None:
            continue
        text = candidate.strip()
        if _is_hostname(text) and len(text) <= _MAX_MDNS_HOSTNAME and text.strip("."):
            return text
    return None


def _device_id(txt: Mapping[bytes, bytes | None]) -> str | None:
    """Return the ``id`` entry if it is a short text of printable ASCII."""
    text = _txt_text(txt, b"id")
    if (
        text is None
        or not text
        or len(text) > _MAX_DEVICE_ID
        or not (text.isascii() and text.isprintable())
    ):
        return None
    return text


def _clock_from_service(
    port: object,
    addresses: Iterable[str],
    txt: Mapping[bytes, bytes | None],
    server: str | None,
    instance: str,
) -> list[DiscoveredClock]:
    """Return one clock for each usable IPv4 address of a resolved service.

    Nothing is returned if the port is not an integer from 1 to 65535 or no
    hostname can be found. An address is dropped if it is not IPv4 text, or is
    unspecified, a multicast address, a loopback address or the limited broadcast
    address 255.255.255.255. Every entry of the
    text record is optional and untrusted: an entry that is missing, not bytes or
    not UTF-8 is ignored, and ``type`` is not read. The keys ``id`` and ``name``
    are matched as lowercase text only, although RFC 6763 compares keys without
    regard to case, which is the conservative reading of what upstream sends.
    """
    if (
        isinstance(port, bool)
        or not isinstance(port, int)
        or not 1 <= port <= _MAX_PORT
    ):
        return []
    hostname = _mdns_hostname(txt, server, instance)
    if hostname is None:
        return []
    device_id = _device_id(txt)
    clocks: list[DiscoveredClock] = []
    for text in addresses:
        if not isinstance(text, str):
            continue
        try:
            address = ipaddress.IPv4Address(text)
        except ValueError:
            continue
        if (
            address.is_unspecified
            or address.is_multicast
            or address.is_loopback
            or address == _LIMITED_BROADCAST
        ):
            continue
        clocks.append(DiscoveredClock(hostname, str(address), port, device_id))
    return clocks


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


def _is_oversized(error: OSError) -> bool:
    # getattr, as only Windows gives an OSError the attribute winerror.
    return getattr(error, "winerror", None) == _WSAEMSGSIZE or error.errno in (
        errno.EMSGSIZE,
        _WSAEMSGSIZE,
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
    that is not ``host`` or ``host:port`` of at most 127 bytes is ignored, and a
    datagram too long for an answer is ignored on every system, Windows
    included. Any datagram on port 4211 can be sent by anybody on the network,
    so the clocks are hints and not authenticated: confirm one with
    ``device.version()`` before you send it anything private. The hostname is
    untrusted text. Dropping the doubles and the limit of 256 are no defense
    against spoofing: anybody on the network can answer for any address it can
    send from, and can fill the list with made-up clocks. Nothing is logged, and
    the errors hold no address and no answer.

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
                if _is_oversized(error):
                    # A datagram too long for an answer, which Windows does not
                    # cut. It is ignored like any other malformed answer.
                    continue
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


@dataclass(frozen=True)
class _ZeroconfApi:
    """The names of zeroconf that the mDNS discovery uses, imported on demand."""

    AsyncZeroconf: "type[AsyncZeroconf]"
    AsyncServiceBrowser: "type[AsyncServiceBrowser]"
    AsyncServiceInfo: "type[AsyncServiceInfo]"
    ServiceStateChange: "type[ServiceStateChange]"
    IPVersion: "type[IPVersion]"


def _load_zeroconf() -> _ZeroconfApi:
    """Import zeroconf, which is an optional dependency, and give its names.

    This is the only place that imports it, so that ``awtrixng.discovery`` and the
    UDP discovery work without it, and so that the tests can replace it.
    """
    try:
        from zeroconf import IPVersion, ServiceStateChange
        from zeroconf.asyncio import (
            AsyncServiceBrowser,
            AsyncServiceInfo,
            AsyncZeroconf,
        )
    except ImportError as error:
        raise ImportError(MDNS_EXTRA_HINT) from error
    return _ZeroconfApi(
        AsyncZeroconf=AsyncZeroconf,
        AsyncServiceBrowser=AsyncServiceBrowser,
        AsyncServiceInfo=AsyncServiceInfo,
        ServiceStateChange=ServiceStateChange,
        IPVersion=IPVersion,
    )


def _mdns_error(error: Exception) -> DiscoveryError:
    # Only the class of the cause is named: the text of an OSError can hold an
    # address.
    return DiscoveryError(f"the mDNS discovery cannot start ({type(error).__name__})")


async def _resolve(
    api: _ZeroconfApi,
    zeroconf: Any,
    service_type: str,
    name: str,
    deadline: float,
) -> list[DiscoveredClock]:
    """Resolve one service until ``deadline`` on the clock of the loop."""
    info = api.AsyncServiceInfo(service_type, name)
    if not info.load_from_cache(zeroconf):
        loop = asyncio.get_running_loop()
        left = deadline - loop.time()
        # zeroconf takes the time in milliseconds.
        if left <= 0 or not await info.async_request(zeroconf, left * 1000):
            return []
    return _clock_from_service(
        info.port,
        info.parsed_addresses(api.IPVersion.V4Only),
        info.properties,
        info.server,
        name,
    )


async def _browse(
    api: _ZeroconfApi, azc: "AsyncZeroconf", timeout: float
) -> list[DiscoveredClock]:
    """Browse for the service for ``timeout`` seconds and collect the clocks."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    # The services that are known, the resolutions that are running, and the
    # latest clocks that a resolution gave for each service.
    names: set[str] = set()
    tasks: dict[str, asyncio.Task[list[DiscoveredClock]]] = {}
    found: dict[str, list[DiscoveredClock]] = {}
    started = 0

    def finished(name: str, task: asyncio.Task[list[DiscoveredClock]]) -> None:
        if tasks.get(name) is task:
            del tasks[name]
        # A service that was not resolved in time, or failed, gives nothing, and a
        # clock that an earlier resolution gave stays until a new one succeeds.
        if task.cancelled() or task.exception() is not None:
            return
        if name in names and task.result():
            found[name] = task.result()

    def changed(zeroconf: Any, service_type: str, name: str, state_change: Any) -> None:
        nonlocal started
        if state_change is api.ServiceStateChange.Removed:
            names.discard(name)
            found.pop(name, None)
            removed = tasks.pop(name, None)
            if removed is not None:
                removed.cancel()
            return
        # One resolution at a time for a service, no more than MAX_RESULTS
        # services, and no more than _MAX_RESOLUTIONS resolutions in all, however
        # many events come.
        if name in tasks or started >= _MAX_RESOLUTIONS:
            return
        if name not in names and len(names) >= MAX_RESULTS:
            return
        names.add(name)
        started += 1
        task = loop.create_task(_resolve(api, zeroconf, service_type, name, deadline))
        tasks[name] = task
        task.add_done_callback(lambda done: finished(name, done))

    try:
        browser = api.AsyncServiceBrowser(
            azc.zeroconf, MDNS_SERVICE, handlers=[changed]
        )
    except (OSError, RuntimeError) as error:
        raise _mdns_error(error) from error
    try:
        await asyncio.sleep(timeout)
    finally:
        try:
            await browser.async_cancel()
        finally:
            running = dict(tasks)
            for task in running.values():
                task.cancel()
            await asyncio.gather(*running.values(), return_exceptions=True)
            # A resolution that ended just before the deadline may not have had
            # its callback run yet, so its result is taken here, once.
            for name, task in running.items():
                finished(name, task)
    # By the instance name, so that of two services with the same address and
    # port the same one wins every time, whichever was resolved first.
    replies = _Replies()
    for name in sorted(found):
        for clock in found[name]:
            replies.add_clock(clock)
    return replies.result()


async def discover_mdns_async(timeout: float = 2.0) -> list[DiscoveredClock]:
    """Return the clocks of the local network that advertise themselves by mDNS.

    The package ``zeroconf`` is needed: ``pip install "awtrixng[mdns]"``. Without
    it, ``ImportError`` is raised before zeroconf is started. The service
    ``_awtrixng._tcp.local.`` is browsed, with IPv4 only, for ``timeout`` seconds,
    and the whole time is always waited. The services that are found in that time
    are resolved at the same time, and a service that is not resolved when the
    time is up is dropped. Which interfaces are used, and when and how often the
    multicast queries are sent, is decided by zeroconf. Nothing is sent to a
    clock directly, and no HTTP request is made. A network without a clock that
    advertises is not an error: the result is an empty list.

    The result holds one ``DiscoveredClock`` for each address and port, at most
    ``MAX_RESULTS`` (256), sorted by address and port. If two services have the
    same address and port, the one whose instance name sorts first is kept.
    ``id`` is the device id of the text record if it is a short printable text,
    and ``hostname`` is the ``name`` entry of the text record, the target of the
    service or the instance name, in that order. Every entry of the text record
    is optional and untrusted, and anybody on the network can advertise any
    service: the clocks are hints and not authenticated, so confirm one with
    ``device.version()`` before you send it anything private. The result is not
    merged with that of ``discover``.

    ``ValueError`` is raised before anything is created if ``timeout`` is not a
    number above 0 and at most 60. ``DiscoveryError`` is raised if zeroconf
    cannot start, with the class of the cause only. If the task is cancelled,
    zeroconf is closed and ``CancelledError`` is raised. This package logs
    nothing, and its own errors hold no address and no value of a record. The
    package zeroconf logs through its own logger ``zeroconf``, and a warning of it
    can hold the text of an exception, so set the level of that logger as you
    need. Nothing here was seen on a hardware clock.
    """
    _check_timeout(timeout)
    api = _load_zeroconf()
    try:
        azc = api.AsyncZeroconf(ip_version=api.IPVersion.V4Only)
    except (OSError, RuntimeError) as error:
        raise _mdns_error(error) from error
    try:
        return await _browse(api, azc, timeout)
    finally:
        await azc.async_close()


def discover_mdns(timeout: float = 2.0) -> list[DiscoveredClock]:
    """Return the clocks of the local network that advertise themselves by mDNS.

    The blocking form of ``discover_mdns_async``, with the same argument, the same
    result and the same errors, which ``discover_mdns_async`` describes. It runs
    that coroutine in an event loop of its own, and blocks for ``timeout``
    seconds. Async code uses ``discover_mdns_async``: called in a thread that
    runs an event loop, this raises ``DiscoveryError`` before anything is
    created. Nothing here was seen on a hardware clock.
    """
    _check_timeout(timeout)
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        pass
    else:
        raise DiscoveryError(
            "discover_mdns cannot run inside an event loop, use discover_mdns_async"
        )
    return asyncio.run(discover_mdns_async(timeout))
