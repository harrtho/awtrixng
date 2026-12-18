"""Tests for the UDP discovery of clocks, on the loopback network only."""

import errno
import logging
import socket
import time
from collections.abc import Callable
from typing import Any

import pytest

from awtrixng import AwtrixError, DiscoveryError
from awtrixng.discovery import MAX_RESULTS, QUERY, DiscoveredClock, discover
from tests.discovery_fake import (
    LOOPBACK,
    fake_clock,
    free_udp_port,
    free_udp_ports,
    record_sockets,
)

_BAD_TIMEOUT = "timeout must be a number of seconds above 0 and at most 60"


@pytest.fixture
def sockets(monkeypatch: pytest.MonkeyPatch) -> list[socket.socket]:
    """Record the sockets that are made while the test runs."""
    return record_sockets(monkeypatch)


def _discover(
    port: int, reply_port: int, timeout: float = 0.4
) -> list[DiscoveredClock]:
    return discover(
        timeout,
        LOOPBACK,
        request_port=port,
        reply_port=reply_port,
    )


def _found(replies: list[bytes], timeout: float = 0.4) -> list[DiscoveredClock]:
    reply_port = free_udp_port()
    with fake_clock(replies, reply_port) as clock:
        return _discover(clock.port, reply_port, timeout)


def test_a_clock_without_a_port_has_the_port_80() -> None:
    assert _found([b"clock-1"]) == [DiscoveredClock("clock-1", LOOPBACK, 80)]


def test_a_clock_with_a_port() -> None:
    assert _found([b"clock-1:8080"]) == [DiscoveredClock("clock-1", LOOPBACK, 8080)]


def test_nothing_is_found_without_an_answer() -> None:
    assert _found([]) == []


def test_the_request_is_sent_once_to_the_request_port() -> None:
    reply_port = free_udp_port()
    with fake_clock([b"clock-1"], reply_port) as clock:
        _discover(clock.port, reply_port)

    assert clock.requests == [b"FIND_AWTRIXNG"]
    assert QUERY == b"FIND_AWTRIXNG"


def test_malformed_answers_are_ignored_and_a_good_one_is_kept() -> None:
    bad = [b"", b":", b"host:", b"host:abc", b"host:0", b"a:1:2", b"\xff", b"x" * 200]

    assert _found([*bad, b"good:81"]) == [DiscoveredClock("good", LOOPBACK, 81)]


def test_the_same_address_and_port_is_found_once_and_the_first_wins() -> None:
    assert _found([b"first", b"second", b"first"]) == [
        DiscoveredClock("first", LOOPBACK, 80)
    ]


def test_clocks_of_one_address_are_sorted_by_port() -> None:
    found = _found([b"c:90", b"a:81", b"b"])

    assert [clock.port for clock in found] == [80, 81, 90]


def test_a_flood_of_clocks_is_cut_at_the_limit() -> None:
    replies = [f"c:{port}".encode() for port in range(1, MAX_RESULTS + 150)]

    found = _found(replies, timeout=1.0)

    assert len(found) == MAX_RESULTS
    assert [clock.port for clock in found] == sorted(clock.port for clock in found)


def test_another_address_is_another_clock() -> None:
    reply_port = free_udp_port()
    extras = [("127.0.0.2", b"other")]
    with fake_clock([b"clock-1"], reply_port, extras) as clock:
        found = _discover(clock.port, reply_port)
    if not all(clock.extras_sent):
        pytest.skip("the system has no 127.0.0.2")

    assert found == [
        DiscoveredClock("clock-1", "127.0.0.1", 80),
        DiscoveredClock("other", "127.0.0.2", 80),
    ]


def test_the_whole_timeout_is_waited_when_a_clock_answered() -> None:
    started = time.monotonic()
    _found([b"clock-1"], timeout=0.5)

    assert time.monotonic() - started >= 0.45


def test_without_an_answer_the_call_ends_at_the_timeout() -> None:
    started = time.monotonic()
    _found([], timeout=0.3)

    assert 0.25 <= time.monotonic() - started < 3


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({"timeout": 0}, _BAD_TIMEOUT),
        ({"timeout": -1}, _BAD_TIMEOUT),
        ({"timeout": float("nan")}, _BAD_TIMEOUT),
        ({"timeout": float("inf")}, _BAD_TIMEOUT),
        ({"timeout": True}, _BAD_TIMEOUT),
        ({"timeout": "2"}, _BAD_TIMEOUT),
        ({"timeout": 61}, _BAD_TIMEOUT),
        ({"broadcast": ""}, "broadcast must be an IPv4 address as text"),
        ({"broadcast": "clock.example"}, "broadcast must be an IPv4 address as text"),
        ({"broadcast": "::1"}, "broadcast must be an IPv4 address as text"),
        ({"broadcast": 1}, "broadcast must be an IPv4 address as text"),
        ({"request_port": 0}, "request_port must be an integer from 1 to 65535"),
        ({"request_port": True}, "request_port must be an integer from 1 to 65535"),
        ({"reply_port": 65536}, "reply_port must be an integer from 1 to 65535"),
        (
            {"request_port": 5000, "reply_port": 5000},
            "request_port and reply_port must differ",
        ),
    ],
)
def test_a_wrong_argument_opens_no_socket_and_sends_nothing(
    sockets: list[socket.socket], arguments: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValueError) as error:
        discover(**arguments)

    assert str(error.value) == message
    assert sockets == []


def test_a_taken_reply_port_raises_before_the_request_is_sent(
    sockets: list[socket.socket],
) -> None:
    reply_port = free_udp_port()
    with (
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as taken,
        fake_clock([b"clock-1"], reply_port) as clock,
    ):
        taken.bind(("", reply_port))
        with pytest.raises(DiscoveryError) as error:
            _discover(clock.port, reply_port)

    assert str(error.value) == (
        f"the discovery cannot listen on UDP port {reply_port} (OSError)"
    )
    assert isinstance(error.value.__cause__, OSError)
    assert clock.requests == []
    assert all(made.fileno() == -1 for made in sockets)


def test_a_failing_send_raises_and_closes_the_socket(
    monkeypatch: pytest.MonkeyPatch, sockets: list[socket.socket]
) -> None:
    def sendto(self: socket.socket, *arguments: object) -> int:
        raise OSError(101, "Network is unreachable")

    monkeypatch.setattr(socket.socket, "sendto", sendto)
    request_port, reply_port = free_udp_ports(2)

    with pytest.raises(DiscoveryError) as error:
        discover(0.2, LOOPBACK, request_port=request_port, reply_port=reply_port)

    assert "UDP port" in str(error.value)
    assert str(error.value).endswith("(OSError)")
    assert isinstance(error.value.__cause__, OSError)
    assert sockets
    assert all(made.fileno() == -1 for made in sockets)


def test_a_socket_that_cannot_be_made_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*arguments: object) -> socket.socket:
        raise PermissionError(1, "Operation not permitted")

    monkeypatch.setattr(socket, "socket", refuse)

    with pytest.raises(DiscoveryError) as error:
        discover(0.2, LOOPBACK)

    assert (
        str(error.value) == "the discovery cannot open a UDP socket (PermissionError)"
    )
    assert isinstance(error.value.__cause__, PermissionError)


def test_a_failing_read_raises_and_closes_the_socket(
    monkeypatch: pytest.MonkeyPatch, sockets: list[socket.socket]
) -> None:
    def recvfrom(self: socket.socket, *arguments: object) -> tuple[bytes, Any]:
        raise OSError(9, "Bad file descriptor")

    monkeypatch.setattr(socket.socket, "recvfrom", recvfrom)
    request_port, reply_port = free_udp_ports(2)

    with pytest.raises(DiscoveryError) as error:
        discover(0.2, LOOPBACK, request_port=request_port, reply_port=reply_port)

    assert str(error.value) == (
        f"the discovery cannot listen on UDP port {reply_port} (OSError)"
    )
    assert sockets
    assert all(made.fileno() == -1 for made in sockets)


def test_a_reset_of_the_connection_does_not_end_the_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real = socket.socket.recvfrom
    reply_port = free_udp_port()
    raised: list[bool] = []

    def recvfrom(self: socket.socket, size: int) -> tuple[bytes, Any]:
        # Only the reads of the discovery fail, not those of the fake clock.
        if self.getsockname()[1] == reply_port and not raised:
            raised.append(True)
            raise ConnectionResetError
        return real(self, size)

    monkeypatch.setattr(socket.socket, "recvfrom", recvfrom)

    with fake_clock([b"clock-1"], reply_port) as clock:
        found = _discover(clock.port, reply_port)

    assert raised
    assert found == [DiscoveredClock("clock-1", LOOPBACK, 80)]


class _WindowsMessageTooLong(OSError):
    """The error of Windows for a datagram longer than the buffer of the read."""

    winerror = 10040


@pytest.mark.parametrize(
    "make_error",
    [
        lambda: OSError(errno.EMSGSIZE, "Message too long"),
        lambda: OSError(10040, "Message too long"),
        lambda: _WindowsMessageTooLong(errno.EIO, "Message too long"),
    ],
    ids=["emsgsize", "wsaemsgsize-errno-only", "winerror-only"],
)
def test_an_oversized_datagram_does_not_end_the_call(
    monkeypatch: pytest.MonkeyPatch, make_error: Callable[[], OSError]
) -> None:
    real = socket.socket.recvfrom
    reply_port = free_udp_port()
    # What each read of the discovery gave, None for the error that was raised.
    reads: list[bytes | None] = []

    def recvfrom(self: socket.socket, size: int) -> tuple[bytes, Any]:
        # Only the second read of the discovery fails, not those of the fake clock.
        if self.getsockname()[1] != reply_port:
            return real(self, size)
        if len(reads) == 1:
            reads.append(None)
            raise make_error()
        data, source = real(self, size)
        reads.append(data)
        return data, source

    monkeypatch.setattr(socket.socket, "recvfrom", recvfrom)

    with fake_clock([b"first", b"second:81"], reply_port) as clock:
        found = _discover(clock.port, reply_port)

    assert reads == [b"first", None, b"second:81"]
    assert found == [
        DiscoveredClock("first", LOOPBACK, 80),
        DiscoveredClock("second", LOOPBACK, 81),
    ]


def test_a_datagram_longer_than_an_answer_between_two_answers_is_ignored() -> None:
    assert _found([b"first", b"x" * 4096, b"second:81"]) == [
        DiscoveredClock("first", LOOPBACK, 80),
        DiscoveredClock("second", LOOPBACK, 81),
    ]


def test_the_errors_are_library_errors() -> None:
    assert issubclass(DiscoveryError, AwtrixError)


def test_nothing_of_an_answer_is_logged_or_put_in_an_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    marker = "marker-host-7c1"
    caplog.set_level(logging.DEBUG)

    found = _found([marker.encode()])

    assert found[0].hostname == marker
    assert marker not in caplog.text
    assert LOOPBACK not in caplog.text
    assert caplog.records == []


def test_an_error_holds_no_address_and_no_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def sendto(self: socket.socket, *arguments: object) -> int:
        raise OSError(101, "Network is unreachable")

    monkeypatch.setattr(socket.socket, "sendto", sendto)

    with pytest.raises(DiscoveryError) as error:
        discover(0.2, "192.0.2.255", request_port=4210, reply_port=free_udp_port())

    texts = [str(error.value), repr(error.value), str(error.value.__cause__)]
    assert not any("192.0.2" in text or "0.0.0.0" in text for text in texts)
