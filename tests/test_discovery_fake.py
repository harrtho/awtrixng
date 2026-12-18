"""Tests for the helpers of the fake clock that pick UDP ports.

The helpers only bind sockets and send nothing.
"""

import socket
from collections.abc import Iterator
from typing import Any

import pytest

from tests.discovery_fake import (
    LOOPBACK,
    _bind_other_than,
    free_udp_ports,
    record_sockets,
)


@pytest.fixture
def sockets(monkeypatch: pytest.MonkeyPatch) -> list[socket.socket]:
    """Record the sockets that are made while the test runs."""
    return record_sockets(monkeypatch)


@pytest.fixture
def reply_port() -> Iterator[int]:
    """Hold a UDP port bound, so that the system cannot hand it out."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as held:
        held.bind((LOOPBACK, 0))
        yield int(held.getsockname()[1])


def _report_the_reply_port(
    monkeypatch: pytest.MonkeyPatch, reply_port: int, count: int
) -> list[socket.socket]:
    """Let the first ``count`` sockets that are made report ``reply_port``."""
    made: list[socket.socket] = []

    class Sticky(socket.socket):
        def __init__(self, *arguments: Any, **keywords: Any) -> None:
            super().__init__(*arguments, **keywords)
            self.sticky = len(made) < count
            made.append(self)

        def getsockname(self) -> Any:
            name = super().getsockname()
            return (name[0], reply_port) if self.sticky else name

    monkeypatch.setattr(socket, "socket", Sticky)
    return made


def test_the_free_ports_come_from_sockets_bound_at_once(
    sockets: list[socket.socket],
) -> None:
    ports = free_udp_ports(50)

    assert len(sockets) == 50
    assert all(made.fileno() == -1 for made in sockets)
    assert len(set(ports)) == 50


def test_the_fake_clock_gets_a_port_other_than_a_bound_one(reply_port: int) -> None:
    with _bind_other_than(reply_port) as bound:
        assert bound.getsockname()[1] != reply_port


def test_the_fake_clock_binds_again_when_it_gets_the_reply_port(
    monkeypatch: pytest.MonkeyPatch, reply_port: int
) -> None:
    made = _report_the_reply_port(monkeypatch, reply_port, 1)

    bound = _bind_other_than(reply_port)
    port = bound.getsockname()[1]
    bound.close()

    assert port != reply_port
    assert len(made) == 2
    assert all(each.fileno() == -1 for each in made)


def test_the_fake_clock_fails_after_eleven_times_on_the_reply_port(
    monkeypatch: pytest.MonkeyPatch, reply_port: int
) -> None:
    made = _report_the_reply_port(monkeypatch, reply_port, 11)

    with pytest.raises(AssertionError) as error:
        _bind_other_than(reply_port)

    assert str(error.value) == (
        f"the fake clock got the reply port {reply_port} 11 times"
    )
    assert len(made) == 11
    assert all(each.fileno() == -1 for each in made)
