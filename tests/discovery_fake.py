"""A fake clock for the tests of the UDP discovery, and a guard against the network.

Everything here sends on the loopback address only; the probes for free ports
bind the wildcard address for a moment and send nothing. The fake clock listens
on a port that the system picks, and sends its answers to the port that the test
names as the reply port. Nothing is sent to a broadcast address or to any other
computer.
"""

import ipaddress
import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest

LOOPBACK = "127.0.0.1"
_LOOPBACK_NETWORK = ipaddress.IPv4Network("127.0.0.0/8")


def free_udp_port() -> int:
    """Return a UDP port that nothing uses now.

    The probe binds the wildcard address, as the discovery binds its reply port
    there, and sends nothing.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("", 0))
        return int(probe.getsockname()[1])


def free_udp_ports(count: int) -> list[int]:
    """Return ``count`` different UDP ports that nothing uses now.

    All probes stay bound until every port is read, so no port comes twice. Like
    ``free_udp_port``, they bind the wildcard address and send nothing. The ports
    are free when they are returned, but another program can still take one of
    them before the test binds it.
    """
    probes: list[socket.socket] = []
    try:
        for _ in range(count):
            probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            probes.append(probe)
            probe.bind(("", 0))
        return [int(probe.getsockname()[1]) for probe in probes]
    finally:
        for probe in probes:
            probe.close()


def _is_loopback(destination: object) -> bool:
    """Tell whether a destination is an address of the IPv4 loopback network.

    Only the numbers of ``127.0.0.0/8`` are allowed. A name such as ``localhost``
    and an IPv6 address are not, as a name could lead anywhere.
    """
    if not (isinstance(destination, tuple) and isinstance(destination[0], str)):
        return False
    try:
        return ipaddress.IPv4Address(destination[0]) in _LOOPBACK_NETWORK
    except ValueError:
        return False


def guard_sends(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    """Refuse every datagram to an address that is not on the loopback network.

    Sending to an address (``sendto`` and ``sendmsg``) is refused, and so is
    connecting a UDP socket to one, and sending on a UDP socket whose peer is not
    on the loopback network. The refused destinations are returned in a list, so
    that a test can fail even if the code under test swallowed the error. The
    sockets of TCP are not touched.

    Windows has no ``sendmsg``, so it is patched only where it exists. The
    datagram transports of the Proactor event loop on Windows send through
    ``_overlapped`` and not through these methods, so they are not covered; no
    code of the library sends that way (the asyncio endpoint of
    ``discover_async`` only listens).
    """
    refused: list[object] = []
    real_sendto = socket.socket.sendto
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex
    real_send = socket.socket.send
    real_sendall = socket.socket.sendall

    def refuse(destination: object) -> OSError:
        refused.append(destination)
        return OSError("the test refuses to send beyond the loopback network")

    def sendto(self: socket.socket, data: Any, *arguments: Any) -> int:
        destination = arguments[-1]
        if not _is_loopback(destination):
            raise refuse(destination)
        return real_sendto(self, data, *arguments)

    def connect(self: socket.socket, address: Any) -> None:
        if self.type == socket.SOCK_DGRAM and not _is_loopback(address):
            raise refuse(address)
        real_connect(self, address)

    def connect_ex(self: socket.socket, address: Any) -> int:
        if self.type == socket.SOCK_DGRAM and not _is_loopback(address):
            raise refuse(address)
        return real_connect_ex(self, address)

    def check_peer(self: socket.socket) -> None:
        if self.type != socket.SOCK_DGRAM:
            return
        try:
            peer = self.getpeername()
        except OSError:
            # Not connected: the call fails by itself.
            return
        if not _is_loopback(peer):
            raise refuse(peer)

    def send(self: socket.socket, data: Any, *arguments: Any) -> int:
        check_peer(self)
        return real_send(self, data, *arguments)

    def sendall(self: socket.socket, data: Any, *arguments: Any) -> None:
        check_peer(self)
        real_sendall(self, data, *arguments)

    monkeypatch.setattr(socket.socket, "sendto", sendto)
    if hasattr(socket.socket, "sendmsg"):
        real_sendmsg = socket.socket.sendmsg

        def sendmsg(self: socket.socket, buffers: Any, *arguments: Any) -> int:
            # sendmsg(buffers, ancdata, flags, address): the address is the
            # fourth argument and may be left out, so that the peer counts.
            if len(arguments) >= 3 and arguments[2] is not None:
                if not _is_loopback(arguments[2]):
                    raise refuse(arguments[2])
            else:
                check_peer(self)
            return real_sendmsg(self, buffers, *arguments)

        monkeypatch.setattr(socket.socket, "sendmsg", sendmsg)
    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket.socket, "send", send)
    monkeypatch.setattr(socket.socket, "sendall", sendall)
    return refused


def record_sockets(monkeypatch: pytest.MonkeyPatch) -> list[socket.socket]:
    """Record the sockets of IPv4 and UDP that are made while the test runs."""
    made: list[socket.socket] = []
    real = socket.socket

    class Recording(real):  # type: ignore[valid-type, misc]
        def __init__(self, *arguments: Any, **keywords: Any) -> None:
            super().__init__(*arguments, **keywords)
            if self.family == socket.AF_INET and self.type == socket.SOCK_DGRAM:
                made.append(self)

    monkeypatch.setattr(socket, "socket", Recording)
    return made


def _bind_other_than(reply_port: int, attempts: int = 10) -> socket.socket:
    """Bind a UDP socket of the loopback address to a port other than ``reply_port``.

    The system can hand out the reply port, which the discovery binds later. The
    socket is bound again while that happens, and the test fails after the first
    bind and ``attempts`` more.
    """
    taken: socket.socket | None = None
    for _ in range(attempts + 1):
        bound = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            bound.bind((LOOPBACK, 0))
        except BaseException:
            bound.close()
            raise
        finally:
            # The old socket stays bound until the new one is, so that the
            # system cannot hand out the same port again.
            if taken is not None:
                taken.close()
        if bound.getsockname()[1] != reply_port:
            return bound
        taken = bound
    if taken is not None:
        taken.close()
    raise AssertionError(
        f"the fake clock got the reply port {reply_port} {attempts + 1} times"
    )


class FakeClock:
    """A clock that listens for the request and answers it.

    ``replies`` are sent to the loopback address and the ``reply_port`` for each
    request that arrives. ``extras`` are pairs of a source address and an answer
    that are sent from that address, and ``extras_sent`` tells which could be.
    ``requests`` holds the datagrams that came in.
    """

    def __init__(
        self,
        replies: list[bytes],
        reply_port: int,
        extras: list[tuple[str, bytes]] | None = None,
    ) -> None:
        self.replies = replies
        self.reply_port = reply_port
        # Answers that come from other addresses of the loopback network.
        self.extras = extras or []
        self.extras_sent: list[bool] = []
        self.requests: list[bytes] = []
        self._socket = _bind_other_than(reply_port)
        self._socket.settimeout(0.05)
        self.port: int = self._socket.getsockname()[1]
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        with sender:
            while not self._stop.is_set():
                try:
                    data, _ = self._socket.recvfrom(1024)
                except TimeoutError:
                    continue
                except OSError:
                    return
                self.requests.append(data)
                for number, reply in enumerate(self.replies):
                    sender.sendto(reply, (LOOPBACK, self.reply_port))
                    if number % 16 == 15:
                        # Give the reader a moment, so that no datagram is lost.
                        time.sleep(0.002)
                for address, reply in self.extras:
                    self.extras_sent.append(send_from(address, reply, self.reply_port))

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=5)
        self._socket.close()


@contextmanager
def fake_clock(
    replies: list[bytes],
    reply_port: int,
    extras: list[tuple[str, bytes]] | None = None,
) -> Iterator[FakeClock]:
    """Run a ``FakeClock`` for the length of the block."""
    clock = FakeClock(replies, reply_port, extras)
    clock.start()
    try:
        yield clock
    finally:
        clock.stop()


def send_from(address: str, data: bytes, port: int) -> bool:
    """Send ``data`` from ``address`` to the loopback address, if it can be bound.

    Return False if the system does not have ``address``, as is the case for
    127.0.0.2 on some systems.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
        try:
            sender.bind((address, 0))
        except OSError:
            return False
        sender.sendto(data, (LOOPBACK, port))
    return True


class DatagramReceiver:
    """A receiver on the loopback address that keeps the datagrams it gets.

    The system picks the port when the receiver is made. ``wait_for``
    returns once the number of datagrams that a test expects has come in, or
    fails after the limit.
    """

    def __init__(self) -> None:
        self.datagrams: list[bytes] = []
        self._changed = threading.Condition()
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._socket.bind((LOOPBACK, 0))
        self.port: int = self._socket.getsockname()[1]
        self._socket.settimeout(0.05)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                data, _ = self._socket.recvfrom(2048)
            except TimeoutError:
                continue
            except OSError:
                return
            with self._changed:
                self.datagrams.append(data)
                self._changed.notify_all()

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=5)
        self._socket.close()

    def wait_for(self, count: int, limit: float = 5.0) -> list[bytes]:
        """Return the datagrams once ``count`` of them came in, or fail."""
        with self._changed:
            if not self._changed.wait_for(
                lambda: len(self.datagrams) >= count, timeout=limit
            ):
                raise AssertionError(
                    f"{len(self.datagrams)} datagram(s) arrived, not {count}"
                )
            return list(self.datagrams)


@contextmanager
def datagram_receiver() -> Iterator[DatagramReceiver]:
    """Run a ``DatagramReceiver`` for the length of the block."""
    receiver = DatagramReceiver()
    receiver.start()
    try:
        yield receiver
    finally:
        receiver.stop()
