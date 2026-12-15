"""A fake clock for the tests of the UDP discovery, and a guard against the network.

Everything here stays on the loopback address. The fake clock listens on a port
that the system picks, and sends its answers to the port that the test names as
the reply port. Nothing is sent to a broadcast address or to any other computer.
"""

import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest

LOOPBACK = "127.0.0.1"


def free_udp_port() -> int:
    """Return a UDP port of the loopback address that nothing uses now."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind((LOOPBACK, 0))
        return int(probe.getsockname()[1])


def guard_sends(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    """Refuse every datagram to an address that is not on the loopback network.

    The refused destinations are returned in a list, so that a test can fail
    even if the code under test swallowed the error.
    """
    refused: list[object] = []
    real = socket.socket.sendto

    def sendto(self: socket.socket, data: Any, *arguments: Any) -> int:
        destination = arguments[-1]
        if not (
            isinstance(destination, tuple)
            and isinstance(destination[0], str)
            and destination[0].startswith("127.")
        ):
            refused.append(destination)
            raise OSError("the test refuses to send beyond the loopback network")
        return real(self, data, *arguments)

    monkeypatch.setattr(socket.socket, "sendto", sendto)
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
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._socket.bind((LOOPBACK, 0))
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
