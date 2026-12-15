"""Tests for the guard that keeps every test from sending beyond the loopback network.

The guard refuses before anything is sent, so nothing here leaves the computer.
"""

import socket

import pytest


@pytest.mark.parametrize(
    "destination",
    [
        ("255.255.255.255", 4210),
        ("192.0.2.255", 4210),
        ("192.0.2.10", 9),
        ("224.0.0.251", 5353),
    ],
)
def test_a_datagram_beyond_the_loopback_network_is_refused(
    refused_datagrams: list[object], destination: tuple[str, int]
) -> None:
    with (
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender,
        pytest.raises(OSError, match="loopback"),
    ):
        sender.sendto(b"x", destination)

    assert refused_datagrams == [destination]
    refused_datagrams.clear()


def test_a_datagram_to_the_loopback_network_is_sent(
    refused_datagrams: list[object],
) -> None:
    with (
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver,
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender,
    ):
        receiver.bind(("127.0.0.1", 0))
        receiver.settimeout(2)
        sender.sendto(b"x", receiver.getsockname())

        assert receiver.recv(10) == b"x"

    assert refused_datagrams == []
